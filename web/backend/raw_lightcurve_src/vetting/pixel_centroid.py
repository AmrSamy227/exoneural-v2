"""Flux-weighted centroid shift diagnostics from Kepler FITS MOM_CENTR1/MOM_CENTR2."""

from typing import Dict, List, Optional
from astropy.io import fits
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter


def analyze_pixel_centroids(
    fits_paths: List[str],
    period: float,
    t0: float,
    duration_hours: float,
    gap_threshold_days: float = 0.5,
    preloaded_df: Optional[pd.DataFrame] = None,
) -> Dict:
    """
    Extract MOM_CENTR1 & MOM_CENTR2 (flux-weighted pixel centroids) from Kepler _llc.fits
    and test whether the centroid shifts during transit (indicative of a background blend).
    Note: Full 2D difference-image centroiding requires Target Pixel Files (_lpd-targ.fits).
    """
    if preloaded_df is not None and {"time", "quality", "cx", "cy"}.issubset(preloaded_df.columns):
        if preloaded_df["cx"].notna().any() and preloaded_df["cy"].notna().any():
            df = preloaded_df[["time", "quality", "cx", "cy"]].copy()
        else:
            return {
                "available": False,
                "reason": "MOM_CENTR1/MOM_CENTR2 columns absent in FITS file(s)",
                "centroid_shift_px": None,
                "centroid_shift_sigma": None,
            }
    else:
        frames = []
        for path in fits_paths:
            with fits.open(path, memmap=False) as hdul:
                data = hdul[1].data
                cols = set(data.columns.names)
                if not {"TIME", "SAP_QUALITY", "MOM_CENTR1", "MOM_CENTR2"}.issubset(cols):
                    return {
                        "available": False,
                        "reason": "MOM_CENTR1/MOM_CENTR2 columns absent in FITS file(s)",
                        "centroid_shift_px": None,
                        "centroid_shift_sigma": None,
                    }
                frames.append(
                    pd.DataFrame(
                        {
                            "time": np.asarray(data["TIME"], dtype=np.float64),
                            "quality": np.asarray(data["SAP_QUALITY"], dtype=np.int64),
                            "cx": np.asarray(data["MOM_CENTR1"], dtype=np.float64),
                            "cy": np.asarray(data["MOM_CENTR2"], dtype=np.float64),
                        }
                    )
                )
        df = pd.concat(frames, ignore_index=True)
    valid = (df["quality"] == 0) & np.isfinite(df["time"]) & np.isfinite(df["cx"]) & np.isfinite(df["cy"])
    df = df.loc[valid].sort_values("time").reset_index(drop=True)
    if len(df) < 50:
        return {
            "available": False,
            "reason": f"Insufficient valid centroid cadences ({len(df)})",
            "centroid_shift_px": None,
            "centroid_shift_sigma": None,
        }

    # Segment and detrend slow pointing/velocity-aberration drift
    dt = np.diff(df["time"].values, prepend=df["time"].values[0])
    df["seg"] = np.cumsum(dt > gap_threshold_days)

    for col in ("cx", "cy"):
        resid = np.zeros(len(df), dtype=np.float64)
        for _, idx in df.groupby("seg").groups.items():
            s_idx = np.asarray(list(idx))
            vals = df.loc[s_idx, col].values
            win = min(97, len(vals) if len(vals) % 2 == 1 else len(vals) - 1)
            if win >= 11:
                trend = savgol_filter(vals, window_length=win, polyorder=2, mode="interp")
                resid[s_idx] = vals - trend
            else:
                resid[s_idx] = vals - np.median(vals)
        df[col + "_resid"] = resid

    duration_days = duration_hours / 24.0
    phase = ((df["time"].values - t0 + 0.5 * period) % period) - 0.5 * period
    in_tr = np.abs(phase) <= 0.5 * duration_days
    oot = np.abs(phase) > 1.0 * duration_days

    if in_tr.sum() < 5 or oot.sum() < 20:
        return {
            "available": False,
            "reason": "Insufficient in-transit or out-of-transit centroid samples",
            "centroid_shift_px": None,
            "centroid_shift_sigma": None,
        }

    dx = float(np.median(df.loc[in_tr, "cx_resid"]) - np.median(df.loc[oot, "cx_resid"]))
    dy = float(np.median(df.loc[in_tr, "cy_resid"]) - np.median(df.loc[oot, "cy_resid"]))
    shift_px = float(np.hypot(dx, dy))

    sx = float(np.std(df.loc[oot, "cx_resid"]))
    sy = float(np.std(df.loc[oot, "cy_resid"]))
    se_x = sx / np.sqrt(in_tr.sum()) if sx > 0 else 1e-6
    se_y = sy / np.sqrt(in_tr.sum()) if sy > 0 else 1e-6
    shift_sigma = float(np.hypot(dx / max(se_x, 1e-9), dy / max(se_y, 1e-9)))

    return {
        "available": True,
        "source": "Kepler _llc.fits MOM_CENTR1/MOM_CENTR2 (1D flux-weighted centroid)",
        "dx_px": round(dx, 6),
        "dy_px": round(dy, 6),
        "centroid_shift_px": round(shift_px, 6),
        "centroid_shift_sigma": round(shift_sigma, 2),
        "in_transit_samples": int(in_tr.sum()),
        "oot_samples": int(oot.sum()),
        "cx_resid": df["cx_resid"].values,
        "cy_resid": df["cy_resid"].values,
        "in_tr_mask": in_tr,
    }
