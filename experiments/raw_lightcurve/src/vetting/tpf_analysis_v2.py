"""2D Kepler TPF difference-image centroiding with bootstrap uncertainty & saturation checks."""

import os
from typing import Dict
from astropy.io import fits
import numpy as np


def analyze_tpf_with_bootstrap(
    tpf_path: str,
    period: float,
    t0: float,
    duration_hours: float,
    n_boot: int = 200,
    seed: int = 42,
) -> Dict:
    """
    Compute 2D difference-image centroid displacement with frame-level bootstrap
    uncertainties (sx, sy) and explicit saturation/background diagnostics.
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
        flux_cube = np.asarray(data["FLUX"], dtype=np.float64)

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

    # Background subtraction using median of non-aperture finite pixels if available
    bg_subtracted = False
    if aperture is not None and aperture.shape == oot_img.shape and (aperture == 0).sum() >= 3:
        bg_mask = (aperture == 0) & np.isfinite(oot_img) & np.isfinite(in_img)
        if bg_mask.sum() >= 3:
            oot_bg = float(np.nanmedian(oot_img[bg_mask]))
            in_bg = float(np.nanmedian(in_img[bg_mask]))
            oot_img = oot_img - oot_bg
            in_img = in_img - in_bg
            bg_subtracted = True

    diff_img = oot_img - in_img
    ny, nx = oot_img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]

    mask = np.isfinite(oot_img) & np.isfinite(diff_img) & (oot_img > 0)
    if aperture is not None and aperture.shape == oot_img.shape:
        ap_mask = mask & (aperture > 0)
        if ap_mask.sum() >= 3:
            mask = ap_mask

    def _centroid(img: np.ndarray):
        w = np.clip(img[mask], 0.0, None)
        s = float(np.sum(w))
        if s <= 0:
            return np.nan, np.nan
        return float(np.sum(xx[mask] * w) / s), float(np.sum(yy[mask] * w) / s)

    oot_cx, oot_cy = _centroid(oot_img)
    diff_cx, diff_cy = _centroid(diff_img)
    if not (np.isfinite(oot_cx) and np.isfinite(diff_cx)):
        return {"available": False, "reason": "Non-positive OOT or difference-image flux"}

    dx = diff_cx - oot_cx
    dy = diff_cy - oot_cy
    shift_px = float(np.hypot(dx, dy))

    # Saturation check: Kepler CCD saturation ~ 1.5e5 e-/s per pixel or KEPMAG <= 11.3
    max_pixel_flux = float(np.nanmax(oot_img[mask]))
    kepmag = hdr0.get("KEPMAG")
    saturated_pixels = bool(max_pixel_flux > 1.5e5 or (kepmag is not None and float(kepmag) <= 11.3))

    # Bootstrap over in-transit and out-of-transit frames
    rng = np.random.default_rng(seed)
    in_idx = np.where(in_tr)[0]
    oot_idx = np.where(oot)[0]
    dxs, dys = [], []
    for _ in range(n_boot):
        bi = rng.choice(in_idx, size=len(in_idx), replace=True)
        bo = rng.choice(oot_idx, size=len(oot_idx), replace=True)
        b_oot = np.nanmedian(flux_cube[bo], axis=0)
        b_in = np.nanmedian(flux_cube[bi], axis=0)
        if bg_subtracted:
            b_oot = b_oot - float(np.nanmedian(b_oot[bg_mask]))
            b_in = b_in - float(np.nanmedian(b_in[bg_mask]))
        bx, by = _centroid(b_oot - b_in)
        if np.isfinite(bx) and np.isfinite(by):
            dxs.append(bx - oot_cx)
            dys.append(by - oot_cy)

    sx = float(np.std(dxs, ddof=1)) if len(dxs) > 5 else np.nan
    sy = float(np.std(dys, ddof=1)) if len(dys) > 5 else np.nan
    unc_px = float(np.hypot(sx, sy)) if (np.isfinite(sx) and np.isfinite(sy)) else np.nan
    shift_sigma = float(np.hypot(dx / max(sx, 1e-6), dy / max(sy, 1e-6))) if np.isfinite(unc_px) else np.nan

    return {
        "available": True,
        "tpf_file": os.path.basename(tpf_path),
        "kepmag": float(kepmag) if kepmag is not None else None,
        "quarter": hdr0.get("QUARTER"),
        "bg_subtracted": bg_subtracted,
        "saturated_pixels": saturated_pixels,
        "max_pixel_flux": round(max_pixel_flux, 1),
        "oot_centroid": [round(oot_cx, 4), round(oot_cy, 4)],
        "diff_centroid": [round(diff_cx, 4), round(diff_cy, 4)],
        "tpf_shift_px": round(shift_px, 4),
        "tpf_uncertainty_px": round(unc_px, 4) if np.isfinite(unc_px) else None,
        "tpf_shift_sigma": round(shift_sigma, 2) if np.isfinite(shift_sigma) else None,
    }
