"""Astropy FITS loader for Kepler long-cadence light curves."""

import os
from typing import Dict, List, Tuple
from astropy.io import fits
import numpy as np
import pandas as pd


def load_single_kepler_fits(fits_path: str) -> Tuple[pd.DataFrame, Dict]:
    """Load TIME, PDCSAP_FLUX, SAP_FLUX, and QUALITY from a Kepler _llc.fits file."""
    if not os.path.exists(fits_path):
        raise FileNotFoundError(f"FITS file not found: {fits_path}")

    with fits.open(fits_path, memmap=False) as hdul:
        if len(hdul) < 2:
            raise ValueError(f"Invalid Kepler FITS structure (expected >=2 HDUs): {fits_path}")

        primary_hdr = hdul[0].header
        lc_hdr = hdul[1].header
        data = hdul[1].data

        required_cols = {"TIME", "PDCSAP_FLUX", "SAP_FLUX", "SAP_QUALITY"}
        available_cols = set(data.columns.names)
        missing = required_cols - available_cols
        if missing:
            raise ValueError(f"Missing expected Kepler FITS columns {missing} in {fits_path}")

        df = pd.DataFrame(
            {
                "time": np.asarray(data["TIME"], dtype=np.float64),
                "pdcsap_flux": np.asarray(data["PDCSAP_FLUX"], dtype=np.float64),
                "pdcsap_flux_err": np.asarray(data["PDCSAP_FLUX_ERR"], dtype=np.float64)
                if "PDCSAP_FLUX_ERR" in available_cols
                else np.nan,
                "sap_flux": np.asarray(data["SAP_FLUX"], dtype=np.float64),
                "quality": np.asarray(data["SAP_QUALITY"], dtype=np.int64),
                "cx": np.asarray(data["MOM_CENTR1"], dtype=np.float64)
                if "MOM_CENTR1" in available_cols
                else np.nan,
                "cy": np.asarray(data["MOM_CENTR2"], dtype=np.float64)
                if "MOM_CENTR2" in available_cols
                else np.nan,
                "quarter": int(primary_hdr.get("QUARTER", -1)),
                "source_file": os.path.basename(fits_path),
            }
        )

        raw_kepmag = primary_hdr.get("KEPMAG")
        meta = {
            "file": os.path.basename(fits_path),
            "kepid": int(primary_hdr.get("KEPLERID", -1)),
            "object": str(primary_hdr.get("OBJECT", "")),
            "mission": str(primary_hdr.get("TELESCOP", "Kepler")),
            "quarter": int(primary_hdr.get("QUARTER", -1)),
            "obs_mode": str(primary_hdr.get("OBSMODE", "")),
            "bjdrefi": float(lc_hdr.get("BJDREFI", 2454833.0)),
            "kepmag": float(raw_kepmag) if raw_kepmag is not None else None,
            "has_centroids": {"MOM_CENTR1", "MOM_CENTR2"}.issubset(available_cols),
            "n_cadences": int(len(df)),
        }

    return df, meta


def load_kepler_fits_list(fits_paths: List[str]) -> Tuple[pd.DataFrame, List[Dict]]:
    """Load and concatenate multiple quarter FITS files sorted by time."""
    frames = []
    metas = []
    for path in fits_paths:
        df, meta = load_single_kepler_fits(path)
        frames.append(df)
        metas.append(meta)

    if not frames:
        raise ValueError("No FITS files provided to load_kepler_fits_list")

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values("time", kind="mergesort").reset_index(drop=True)
    return combined, metas
