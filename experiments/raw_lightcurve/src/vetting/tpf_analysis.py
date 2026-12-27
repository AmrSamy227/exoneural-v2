"""2D Kepler Target Pixel File (TPF) difference-image centroid analysis."""

import logging
import os
import time
from typing import Dict, List, Optional
from astropy.io import fits
import numpy as np
import requests

from src.mast_download import _sanitize_tls_env, format_kic_target

logger = logging.getLogger(__name__)
MAST_DOWNLOAD_URL = "https://mast.stsci.edu/api/v0.1/Download/file"


def download_kepler_tpf(
    kepid: int,
    raw_dir: str,
    max_files: int = 1,
    timeout: int = 90,
) -> List[str]:
    """Query MAST for Kepler _lpd-targ.fits.gz TPF products and cache locally."""
    _sanitize_tls_env()
    kic_str = format_kic_target(kepid)
    tpf_dir = os.path.join(raw_dir, kic_str, "tpf")
    os.makedirs(tpf_dir, exist_ok=True)

    existing = sorted(
        os.path.join(tpf_dir, f)
        for f in os.listdir(tpf_dir)
        if f.endswith("_lpd-targ.fits.gz") or f.endswith("_lpd-targ.fits")
    )
    if existing:
        logger.info("Using cached TPF for KIC %d: %s", kepid, existing[0])
        return existing[:max_files]

    from astroquery.mast import Observations

    obs = Observations.query_criteria(
        obs_collection="Kepler",
        target_name=kic_str,
        dataproduct_type="timeseries",
    )
    if len(obs) == 0:
        return []

    products = Observations.get_product_list(obs[:1])
    tpf_prods = [
        p for p in products
        if str(p["productFilename"]).endswith("_lpd-targ.fits.gz")
        or str(p["productFilename"]).endswith("_lpd-targ.fits")
    ]
    tpf_prods.sort(key=lambda r: str(r["productFilename"]))
    if not tpf_prods:
        return []

    local_paths: List[str] = []
    for prod in tpf_prods[:max_files]:
        fname = str(prod["productFilename"])
        dest = os.path.join(tpf_dir, fname)
        logger.info("Downloading TPF %s...", fname)
        resp = requests.get(
            MAST_DOWNLOAD_URL,
            params={"uri": str(prod["dataURI"])},
            timeout=timeout,
            stream=True,
        )
        resp.raise_for_status()
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        os.replace(tmp, dest)
        local_paths.append(dest)
    return local_paths


def analyze_tpf_difference_image(
    tpf_path: str,
    period: float,
    t0: float,
    duration_hours: float,
) -> Dict:
    """
    Compute 2D out-of-transit (OOT), in-transit, and difference (OOT - InTransit)
    images from a Kepler Target Pixel File, and measure the 2D centroid shift.
    """
    if not os.path.exists(tpf_path):
        return {"available": False, "reason": f"TPF not found: {tpf_path}"}

    with fits.open(tpf_path, memmap=False) as hdul:
        hdr0 = hdul[0].header
        data = hdul[1].data
        aperture = np.asarray(hdul[2].data, dtype=int) if len(hdul) > 2 else None

        time_arr = np.asarray(data["TIME"], dtype=np.float64)
        qual_col = "QUALITY" if "QUALITY" in data.columns.names else "SAP_QUALITY"
        qual = np.asarray(data[qual_col], dtype=np.int64)
        flux_cube = np.asarray(data["FLUX"], dtype=np.float64)  # shape (N, ny, nx)

    valid_t = (qual == 0) & np.isfinite(time_arr)
    time_arr = time_arr[valid_t]
    flux_cube = flux_cube[valid_t]

    if len(time_arr) < 50:
        return {"available": False, "reason": "Insufficient valid TPF cadences"}

    duration_days = duration_hours / 24.0
    phase = ((time_arr - t0 + 0.5 * period) % period) - 0.5 * period
    in_tr = np.abs(phase) <= 0.5 * duration_days
    oot = np.abs(phase) > 1.0 * duration_days

    if in_tr.sum() < 5 or oot.sum() < 20:
        return {"available": False, "reason": "Insufficient in-transit or OOT TPF frames"}

    oot_img = np.nanmedian(flux_cube[oot], axis=0)
    in_img = np.nanmedian(flux_cube[in_tr], axis=0)
    diff_img = oot_img - in_img  # Positive where star dimmed during transit

    ny, nx = oot_img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]

    # Use pixels with positive flux in OOT (and within aperture if available)
    mask = np.isfinite(oot_img) & np.isfinite(diff_img) & (oot_img > 0)
    if aperture is not None and aperture.shape == oot_img.shape:
        ap_mask = mask & (aperture > 0)
        if ap_mask.sum() >= 3:
            mask = ap_mask

    oot_weights = np.clip(oot_img[mask], 0, None)
    diff_weights = np.clip(diff_img[mask], 0, None)

    if oot_weights.sum() <= 0 or diff_weights.sum() <= 0:
        return {"available": False, "reason": "Non-positive OOT or difference-image flux"}

    oot_cx = float(np.sum(xx[mask] * oot_weights) / np.sum(oot_weights))
    oot_cy = float(np.sum(yy[mask] * oot_weights) / np.sum(oot_weights))
    diff_cx = float(np.sum(xx[mask] * diff_weights) / np.sum(diff_weights))
    diff_cy = float(np.sum(yy[mask] * diff_weights) / np.sum(diff_weights))

    dx = diff_cx - oot_cx
    dy = diff_cy - oot_cy
    shift_px = float(np.hypot(dx, dy))

    # Estimate centroid uncertainty via bootstrap over in-transit frames (or pixel noise)
    oot_std_img = np.nanstd(flux_cube[oot], axis=0)
    diff_snr = float(np.nanmax(diff_img[mask]) / max(float(np.nanmedian(oot_std_img[mask])) / np.sqrt(in_tr.sum()), 1e-9))

    # Approximate 1-sigma centroid uncertainty of difference image ~ 0.5 / diff_snr (pixels)
    sigma_pos = max(0.01, 0.5 / max(diff_snr, 1.0))
    shift_sigma = float(shift_px / sigma_pos)

    return {
        "available": True,
        "tpf_file": os.path.basename(tpf_path),
        "kepmag": hdr0.get("KEPMAG"),
        "quarter": hdr0.get("QUARTER"),
        "n_in_transit_frames": int(in_tr.sum()),
        "n_oot_frames": int(oot.sum()),
        "oot_centroid": [round(oot_cx, 4), round(oot_cy, 4)],
        "diff_centroid": [round(diff_cx, 4), round(diff_cy, 4)],
        "tpf_shift_px": round(shift_px, 4),
        "tpf_shift_sigma": round(shift_sigma, 2),
        "diff_peak_snr": round(diff_snr, 2),
        "oot_img": oot_img,
        "in_img": in_img,
        "diff_img": diff_img,
    }
