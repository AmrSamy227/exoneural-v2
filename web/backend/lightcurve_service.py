"""
Asynchronous Raw Light-Curve Detection & Phase 5.2 Vetting Service.
Integrates experiments/raw_lightcurve/src/ into the Flask backend using
SQLite job persistence and a bounded ThreadPoolExecutor.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import glob
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from typing import Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from astropy.io import fits

logger = logging.getLogger(__name__)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))

from raw_lightcurve_src.mast_download import download_kepler_fits, format_kic_target
from raw_lightcurve_src.fits_loader import load_kepler_fits_list
from raw_lightcurve_src.preprocessing import preprocess_light_curve
from raw_lightcurve_src.transit_search import run_bls_search
from raw_lightcurve_src.feature_extraction import extract_transit_features
from raw_lightcurve_src.visualization import plot_target_diagnostics
from raw_lightcurve_src.vetting.odd_even_v2 import analyze_odd_even_event_level
from raw_lightcurve_src.vetting.secondary_eclipse import search_secondary_eclipse
from raw_lightcurve_src.vetting.transit_shape import analyze_transit_shape
from raw_lightcurve_src.vetting.pixel_centroid import analyze_pixel_centroids
from raw_lightcurve_src.vetting.signal_consistency import analyze_signal_consistency
from raw_lightcurve_src.vetting.tpf_analysis_v2 import analyze_tpf_with_bootstrap
from raw_lightcurve_src.vetting.taxonomy_vetting import run_taxonomy_vetting
from raw_lightcurve_src.vetting.visualization import plot_vetting_diagnostics
from services.exoplanet_archive import ExoplanetArchiveService
from services.signal_matching import match_signals_batch


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_peak_rss_mb() -> Optional[float]:
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports KB; macOS reports bytes
        return round(rss / (1024.0 * 1024.0) if sys.platform == "darwin" else rss / 1024.0, 2)
    except Exception:
        try:
            import psutil
            return round(psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0), 2)
        except Exception:
            return None


def _log_perf(job_id: str, kepid: Optional[int], stage: str, duration_ms: float, **fields) -> None:
    extras = " ".join(f"{k}={v}" for k, v in fields.items() if v is not None)
    logger.info(
        "[PERF] job_id=%s kepid=%s stage=%s duration_ms=%.2f%s",
        job_id,
        kepid,
        stage,
        duration_ms,
        f" {extras}" if extras else "",
    )


def _downsample_xy(x: np.ndarray, y: np.ndarray, max_points: int = 500):
    if len(x) <= max_points:
        return x, y
    idx = np.linspace(0, len(x) - 1, max_points, dtype=int)
    return x[idx], y[idx]


def _plot_tpf_diff_v2(label: str, kepid: int, tpf_path: str, period: float, t0: float, dur_h: float, tpf_res: dict, out_path: str) -> None:
    """Render 3-panel 2D TPF difference image for a completed job."""
    with fits.open(tpf_path, memmap=False) as hdul:
        data = hdul[1].data
        t_arr = np.asarray(data["TIME"], dtype=np.float64)
        qcol = "QUALITY" if "QUALITY" in data.columns.names else "SAP_QUALITY"
        qual = np.asarray(data[qcol], dtype=np.int64)
        cube = np.asarray(data["FLUX"], dtype=np.float64)
    m = (qual == 0) & np.isfinite(t_arr)
    t_arr, cube = t_arr[m], cube[m]
    ph = ((t_arr - t0 + 0.5 * period) % period) - 0.5 * period
    in_tr = np.abs(ph) <= 0.5 * (dur_h / 24.0)
    oot = np.abs(ph) > 1.0 * (dur_h / 24.0)
    oot_img = np.nanmedian(cube[oot], axis=0)
    in_img = np.nanmedian(cube[in_tr], axis=0)
    diff_img = oot_img - in_img

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), constrained_layout=True)
    fig.suptitle(
        f"{label} (KIC {kepid}) — 2D TPF Difference Image (shift={tpf_res['tpf_shift_px']:.3f} px, {tpf_res.get('tpf_shift_sigma')} sigma)",
        fontsize=11.5,
        fontweight="bold",
    )
    oot_cx, oot_cy = tpf_res["oot_centroid"]
    dif_cx, dif_cy = tpf_res["diff_centroid"]
    for ax, title, img, cmap in zip(
        axes,
        ["1. Median Out-of-Transit", "2. Median In-Transit", "3. Difference (OOT - InTransit)"],
        [oot_img, in_img, diff_img],
        ["viridis", "viridis", "inferno"],
    ):
        im = ax.imshow(img, origin="lower", cmap=cmap)
        ax.scatter([oot_cx], [oot_cy], marker="+", s=90, color="#38BDF8", linewidths=1.8, label="OOT Centroid")
        ax.scatter([dif_cx], [dif_cy], marker="x", s=70, color="#EF4444", linewidths=1.8, label="Diff Centroid")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Pixel X")
        ax.set_ylabel("Pixel Y")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    axes[2].legend(fontsize=8, loc="upper right")
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


class LightCurveJobManager:
    """Manages async light-curve detection & vetting jobs with SQLite persistence."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        raw_data_dir: Optional[str] = None,
        jobs_output_dir: Optional[str] = None,
        max_workers: Optional[int] = None,
    ):
        storage_dir = os.getenv("STORAGE_DIR") or os.getenv("EXONEURAL_STORAGE_DIR")
        _legacy_raw_dir = os.path.abspath(os.path.join(BACKEND_DIR, "..", "..", "experiments", "raw_lightcurve", "data", "raw"))
        _legacy_meta_dir = os.path.abspath(os.path.join(BACKEND_DIR, "..", "..", "experiments", "raw_lightcurve", "data", "metadata"))
        default_raw_dir = _legacy_raw_dir if os.path.isdir(_legacy_raw_dir) else os.path.join(BACKEND_DIR, "raw_data")
        default_meta_dir = _legacy_meta_dir if os.path.isdir(_legacy_meta_dir) else os.path.join(BACKEND_DIR, "metadata")

        self.db_path = db_path or os.getenv(
            "JOBS_DB_PATH",
            os.path.join(storage_dir, "exoneural_jobs.db") if storage_dir else os.path.join(BACKEND_DIR, "exoneural_jobs.db"),
        )
        self.raw_data_dir = raw_data_dir or os.getenv(
            "RAW_LC_DATA_DIR",
            os.path.join(storage_dir, "raw") if storage_dir else default_raw_dir,
        )
        self.metadata_dir = os.getenv(
            "RAW_LC_METADATA_DIR",
            os.path.join(storage_dir, "metadata") if storage_dir else default_meta_dir,
        )
        self.jobs_output_dir = jobs_output_dir or os.getenv(
            "JOB_OUTPUTS_DIR",
            os.path.join(storage_dir, "job_outputs") if storage_dir else os.path.join(BACKEND_DIR, "job_outputs"),
        )
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        os.makedirs(self.raw_data_dir, exist_ok=True)
        os.makedirs(self.metadata_dir, exist_ok=True)
        os.makedirs(self.jobs_output_dir, exist_ok=True)

        workers = max_workers if max_workers is not None else int(os.getenv("LC_MAX_WORKERS", "2"))
        self._lock = threading.Lock()
        self._active_jobs = 0
        self._last_perf: Dict[str, Dict] = {}
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lc-worker")
        self.archive_service = ExoplanetArchiveService()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_jobs (
                    job_id TEXT PRIMARY KEY,
                    target_key TEXT NOT NULL,
                    kepid INTEGER,
                    input_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    error TEXT,
                    result_json TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_target ON analysis_jobs(target_key, status)")
            # Recover any jobs orphaned in RUNNING/PENDING after a process restart
            conn.execute(
                "UPDATE analysis_jobs SET status='FAILED', stage='Interrupted', error='Server restarted before completion', updated_at=? WHERE status IN ('PENDING', 'RUNNING')",
                (_utc_now(),),
            )

    def _update_job(self, job_id: str, **fields) -> None:
        fields["updated_at"] = _utc_now()
        cols = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [job_id]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE analysis_jobs SET {cols} WHERE job_id=?", vals)

    def get_job(self, job_id: str) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM analysis_jobs WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            return None
        out = {
            "job_id": row["job_id"],
            "target_key": row["target_key"],
            "kepid": row["kepid"],
            "input_type": row["input_type"],
            "status": row["status"],
            "stage": row["stage"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
            "error": row["error"],
        }
        if row["result_json"]:
            out["result"] = json.loads(row["result_json"])
        return out

    def list_jobs(self, limit: int = 25) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT job_id, target_key, kepid, input_type, status, stage, created_at, completed_at, error, result_json "
                "FROM analysis_jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            item = {
                "job_id": r["job_id"],
                "target_key": r["target_key"],
                "kepid": r["kepid"],
                "input_type": r["input_type"],
                "status": r["status"],
                "stage": r["stage"],
                "created_at": r["created_at"],
                "completed_at": r["completed_at"],
                "error": r["error"],
                "hostname": None,
                "n_signals": 0,
                "assessment": None,
                "has_catalog_match": False,
                "matched_object_id": None,
                "match_outcome": None,
                "detected_period_days": None,
                "measured_depth_ppm": None,
                "bls_snr": None,
                "confirmed_planet_names": [],
                "koi_count": 0,
            }
            if r["result_json"]:
                try:
                    res = json.loads(r["result_json"])
                    item["hostname"] = res.get("hostname")
                    det = res.get("detection") or {}
                    sigs = res.get("detected_signals") or ([] if not det else [det])
                    item["n_signals"] = len(sigs)
                    item["detected_period_days"] = det.get("detected_period_days")
                    item["measured_depth_ppm"] = det.get("measured_depth_ppm")
                    item["bls_snr"] = det.get("bls_snr")
                    item["assessment"] = (res.get("vetting") or {}).get("assessment")
                    matches = res.get("signal_matches") or []
                    if matches:
                        item["match_outcome"] = matches[0].get("outcome")
                    matched = [m for m in matches if m.get("outcome") not in (None, "NO_KNOWN_MATCH", "INSUFFICIENT_DATA")]
                    item["has_catalog_match"] = len(matched) > 0
                    if matched:
                        item["matched_object_id"] = matched[0].get("matched_object_id")
                    arch = res.get("archive") or {}
                    item["confirmed_planet_names"] = [
                        p.get("pl_name") for p in (arch.get("confirmed_planets") or []) if p.get("pl_name")
                    ]
                    item["koi_count"] = len(arch.get("koi_objects") or [])
                except Exception:
                    pass
            out.append(item)
        return out

    def delete_job(self, job_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM analysis_jobs WHERE job_id=?", (job_id,))
            deleted = cur.rowcount > 0
        if deleted:
            import shutil
            plot_dir = os.path.join(self.jobs_output_dir, job_id)
            if os.path.isdir(plot_dir):
                shutil.rmtree(plot_dir, ignore_errors=True)
        return deleted

    def submit_kic_job(self, kepid: int, force_refresh: bool = False) -> Dict:
        target_key = format_kic_target(kepid)
        with self._lock, self._connect() as conn:
            if not force_refresh:
                existing = conn.execute(
                    "SELECT * FROM analysis_jobs WHERE target_key=? AND status IN ('PENDING', 'RUNNING', 'COMPLETED') ORDER BY created_at DESC LIMIT 1",
                    (target_key,),
                ).fetchone()
                if existing:
                    return {
                        "job_id": existing["job_id"],
                        "target_key": target_key,
                        "kepid": kepid,
                        "status": existing["status"],
                        "stage": existing["stage"],
                        "reused": True,
                    }

            job_id = str(uuid.uuid4())
            now = _utc_now()
            conn.execute(
                "INSERT INTO analysis_jobs (job_id, target_key, kepid, input_type, status, stage, created_at, updated_at) VALUES (?, ?, ?, 'kic', 'PENDING', 'Queued for MAST/cache lookup', ?, ?)",
                (job_id, target_key, int(kepid), now, now),
            )

        self._executor.submit(self._run_kic_pipeline, job_id, int(kepid))
        return {
            "job_id": job_id,
            "target_key": target_key,
            "kepid": int(kepid),
            "status": "PENDING",
            "stage": "Queued for MAST/cache lookup",
            "reused": False,
        }

    def submit_fits_upload_job(self, fits_paths: List[str], label: str) -> Dict:
        job_id = str(uuid.uuid4())
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO analysis_jobs (job_id, target_key, kepid, input_type, status, stage, created_at, updated_at) VALUES (?, ?, NULL, 'fits_upload', 'PENDING', 'Queued for uploaded FITS processing', ?, ?)",
                (job_id, label, now, now),
            )
        self._executor.submit(self._run_fits_pipeline, job_id, fits_paths, None, label, None)
        return {
            "job_id": job_id,
            "target_key": label,
            "status": "PENDING",
            "stage": "Queued for uploaded FITS processing",
            "reused": False,
        }

    def _run_kic_pipeline(self, job_id: str, kepid: int) -> None:
        t0 = time.perf_counter()
        cpu0 = time.process_time()
        kic_str = format_kic_target(kepid)
        mast_perf: Dict = {}
        with self._lock:
            self._active_jobs += 1
            concurrent_jobs = self._active_jobs
        try:
            self._update_job(job_id, status="RUNNING", stage="Acquiring Kepler FITS light curves")
            kic_raw_dir = os.path.join(self.raw_data_dir, kic_str)
            cached_llc = sorted(glob.glob(os.path.join(kic_raw_dir, "*_llc.fits")))
            if cached_llc:
                fits_paths = cached_llc[:2]
                data_source = "Cached NASA MAST Kepler FITS"
                mast_perf = {
                    "cache_hit": True,
                    "mast_query_ms": 0.0,
                    "product_list_ms": 0.0,
                    "fits_download_ms": 0.0,
                    "downloaded_bytes": 0,
                    "n_fits_files": len(fits_paths),
                }
                _log_perf(job_id, kepid, "mast_acquisition", 0.0, status="ok", cache_hit=True, n_fits=len(fits_paths))
            else:
                cache_path = os.path.join(self.metadata_dir, "mast_cache.json")
                fits_paths = download_kepler_fits(
                    kepid,
                    raw_dir=self.raw_data_dir,
                    cache_path=cache_path,
                    max_quarters=2,
                    perf_stats=mast_perf,
                )
                mast_perf["cache_hit"] = False
                data_source = "NASA MAST Kepler Archive (Downloaded)"
                _log_perf(
                    job_id,
                    kepid,
                    "mast_observation_query",
                    mast_perf.get("mast_query_ms", 0.0),
                    status="ok",
                    cache_hit=mast_perf.get("metadata_cache_hit", False),
                    retries=mast_perf.get("mast_query_retries", 0),
                    n_observations=mast_perf.get("n_observations"),
                )
                _log_perf(
                    job_id,
                    kepid,
                    "mast_product_list",
                    mast_perf.get("product_list_ms", 0.0),
                    status="ok",
                    retries=mast_perf.get("product_list_retries", 0),
                )
                _log_perf(
                    job_id,
                    kepid,
                    "fits_download",
                    mast_perf.get("fits_download_ms", 0.0),
                    status="ok",
                    bytes=mast_perf.get("downloaded_bytes", 0),
                    retries=mast_perf.get("fits_download_retries", 0),
                    quarters_cached=mast_perf.get("quarters_cached", 0),
                    quarters_downloaded=mast_perf.get("quarters_downloaded", 0),
                )

            tpf_paths = sorted(glob.glob(os.path.join(kic_raw_dir, "tpf", "*_lpd-targ.fits*")))
            self._run_fits_pipeline(
                job_id,
                fits_paths,
                tpf_paths[0] if tpf_paths else None,
                f"KIC {kepid}",
                kepid,
                data_source,
                t0,
                cpu0=cpu0,
                mast_perf=mast_perf,
                concurrent_jobs=concurrent_jobs,
            )
        except Exception as exc:
            stage = getattr(exc, "stage", "acquire_mast_data")
            http_status = getattr(exc, "http_status", None)
            _log_perf(job_id, kepid, stage, (time.perf_counter() - t0) * 1000.0, status="failed", http_status=http_status)
            logger.exception(
                "Job %s (KIC %d, target=%s) failed at stage=%s http_status=%s: %s",
                job_id,
                kepid,
                kic_str,
                stage,
                http_status,
                exc,
            )
            self._update_job(job_id, status="FAILED", stage="Failed", error=str(exc))
        finally:
            with self._lock:
                self._active_jobs = max(0, self._active_jobs - 1)

    def _run_fits_pipeline(
        self,
        job_id: str,
        fits_paths: List[str],
        tpf_path: Optional[str],
        label: str,
        kepid: Optional[int],
        data_source: str = "Uploaded Kepler FITS",
        t0: Optional[float] = None,
        cpu0: Optional[float] = None,
        mast_perf: Optional[Dict] = None,
        concurrent_jobs: int = 1,
    ) -> None:
        t0 = t0 or time.perf_counter()
        cpu0 = cpu0 if cpu0 is not None else time.process_time()
        stage_timings: Dict[str, float] = {}
        try:
            self._update_job(job_id, status="RUNNING", stage="Loading FITS & preprocessing flux")
            t_s = time.perf_counter()
            raw_df, fits_metas = load_kepler_fits_list(fits_paths)
            raw_kepid = fits_metas[0].get("kepid") if fits_metas else -1
            inferred_kepid = kepid if (kepid and kepid > 0) else (int(raw_kepid) if raw_kepid and int(raw_kepid) > 0 else None)

            kepmag = fits_metas[0].get("kepmag") if fits_metas else None
            stage_timings["fits_loading_ms"] = round((time.perf_counter() - t_s) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "fits_loading", stage_timings["fits_loading_ms"], status="ok", n_fits=len(fits_paths), n_cadences=len(raw_df))

            t_s = time.perf_counter()
            clean_df, prep_stats = preprocess_light_curve(raw_df, flux_col="pdcsap_flux")
            stage_timings["preprocessing_ms"] = round((time.perf_counter() - t_s) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "preprocessing", stage_timings["preprocessing_ms"], status="ok", clean_cadences=len(clean_df))

            self._update_job(job_id, stage="Running Box Least Squares (BLS) transit search")
            t_s = time.perf_counter()
            t_arr = clean_df["time"].values
            f_arr = clean_df["detrended_flux"].values
            bls_res = run_bls_search(t_arr, f_arr)
            stage_timings["bls_ms"] = round((time.perf_counter() - t_s) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "bls", stage_timings["bls_ms"], status="ok")

            t_s = time.perf_counter()
            features = extract_transit_features(t_arr, f_arr, bls_res)
            stage_timings["feature_extraction_ms"] = round((time.perf_counter() - t_s) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "feature_extraction", stage_timings["feature_extraction_ms"], status="ok")

            period = features["detected_period_days"]
            t0_bkjd = features["detected_epoch_bkjd"]
            dur_h = features["detected_duration_hours"]
            primary_depth_ppm = features["measured_depth_ppm"]
            sde = features["sde"]
            bls_snr = features["bls_snr"]

            self._update_job(job_id, stage="Running Phase 5.2 transit vetting diagnostics")
            t_vet0 = time.perf_counter()
            odd_even = analyze_odd_even_event_level(t_arr, f_arr, period, t0_bkjd, dur_h)
            secondary = search_secondary_eclipse(t_arr, f_arr, period, t0_bkjd, dur_h, primary_depth_ppm)
            shape = analyze_transit_shape(t_arr, f_arr, period, t0_bkjd, dur_h)
            centroid_1d = analyze_pixel_centroids(fits_paths, period, t0_bkjd, dur_h, preloaded_df=raw_df)
            consistency = analyze_signal_consistency(t_arr, f_arr, period, t0_bkjd, dur_h, sde, bls_snr)

            tpf_2d = (
                analyze_tpf_with_bootstrap(tpf_path, period, t0_bkjd, dur_h, n_boot=150, seed=42)
                if tpf_path
                else {"available": False, "reason": "No cached 2D Target Pixel File available for this target"}
            )

            vetting = run_taxonomy_vetting(
                sde=sde,
                bls_snr=bls_snr,
                primary_depth_ppm=primary_depth_ppm,
                duration_hours=dur_h,
                kepmag=kepmag,
                odd_even=odd_even,
                secondary=secondary,
                shape=shape,
                centroid_1d=centroid_1d,
                tpf_2d=tpf_2d,
                consistency=consistency,
            )
            stage_timings["vetting_ms"] = round((time.perf_counter() - t_vet0) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "vetting", stage_timings["vetting_ms"], status="ok", tpf_available=bool(tpf_2d.get("available")))

            self._update_job(job_id, stage="Generating diagnostic plots")
            t_s = time.perf_counter()
            job_plot_dir = os.path.join(self.jobs_output_dir, job_id)
            os.makedirs(job_plot_dir, exist_ok=True)
            bls_plot = os.path.join(job_plot_dir, "bls_diagnostics.png")
            vet_plot = os.path.join(job_plot_dir, "vetting_diagnostics.png")
            plot_target_diagnostics(label, inferred_kepid, raw_df, clean_df, bls_res, 0.0, bls_plot)
            plot_vetting_diagnostics(
                label, inferred_kepid, t_arr, f_arr, period, t0_bkjd, dur_h,
                odd_even, secondary, shape, centroid_1d, consistency, vetting, vet_plot,
            )

            plots = {
                "bls_diagnostics": f"/api/lightcurve/plots/{job_id}/bls_diagnostics.png",
                "vetting_diagnostics": f"/api/lightcurve/plots/{job_id}/vetting_diagnostics.png",
            }
            if tpf_2d.get("available") and tpf_path:
                tpf_plot = os.path.join(job_plot_dir, "tpf_difference.png")
                _plot_tpf_diff_v2(label, inferred_kepid, tpf_path, period, t0_bkjd, dur_h, tpf_2d, tpf_plot)
                plots["tpf_difference"] = f"/api/lightcurve/plots/{job_id}/tpf_difference.png"
            stage_timings["plot_generation_ms"] = round((time.perf_counter() - t_s) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "plot_generation", stage_timings["plot_generation_ms"], status="ok", n_plots=len(plots))

            # Downsampled interactive series for frontend charts
            raw_valid = np.isfinite(raw_df["time"].values) & np.isfinite(raw_df["pdcsap_flux"].values)
            rt, rf = _downsample_xy(raw_df["time"].values[raw_valid], raw_df["pdcsap_flux"].values[raw_valid], 450)
            dt, df_flux = _downsample_xy(t_arr, f_arr, 500)

            phase_days = ((t_arr - t0_bkjd + 0.5 * period) % period) - 0.5 * period
            phase_norm = phase_days / period
            order = np.argsort(phase_norm)
            fp, ff = _downsample_xy(phase_norm[order], f_arr[order], 450)
            _, fm = _downsample_xy(phase_norm[order], bls_res["model_flux"][order], 450)

            bp, bpow = _downsample_xy(bls_res["periods_grid"], bls_res["power_grid"], 350)

            c1d_clean = {k: v for k, v in centroid_1d.items() if k not in ("cx_resid", "cy_resid", "in_tr_mask")}
            cons_clean = {k: v for k, v in consistency.items() if k != "per_transit_depths_ppm"}

            # Retrieve NASA Exoplanet Archive records & match detected signal(s)
            self._update_job(job_id, stage="Comparing detected signals against NASA Planet Database")
            t_arch0 = time.perf_counter()
            detected_signals = [{"signal_id": "BLS-1", **features}]
            archive_data = None
            signal_matches = []
            if inferred_kepid and inferred_kepid > 0:
                archive_data = self.archive_service.get_target_archive(inferred_kepid)
                if archive_data.get("archive_status") == "unavailable":
                    signal_matches = [{
                        "signal_id": "BLS-1",
                        "outcome": "INSUFFICIENT_DATA",
                        "user_summary": "NASA Planet Database was temporarily unavailable for comparison.",
                        "matched_object_id": None,
                        "matched_kepler_name": None,
                        "catalog_disposition": None,
                        "disposition_label": None,
                        "harmonic_ratio": None,
                        "period_diff_days": None,
                        "period_rel_diff": None,
                        "epoch_diff_days": None,
                        "supporting_measurements": {},
                        "explanation": "Archive comparison skipped because the NASA Exoplanet Archive TAP service could not be reached.",
                        "limitations": archive_data.get("warnings", []),
                        "candidate_matches": [],
                    }]
                else:
                    signal_matches = match_signals_batch(
                        detected_signals,
                        archive_data.get("koi_objects", []),
                        baseline_days=prep_stats.get("baseline_days"),
                    )
            else:
                archive_data = {
                    "target_id": None,
                    "source": "NASA Exoplanet Archive (skipped)",
                    "retrieved_at": None,
                    "confirmed_planets": [],
                    "koi_objects": [],
                    "hostname": None,
                    "kepmag": kepmag,
                    "archive_status": "skipped_no_kepid",
                    "cached": False,
                    "warnings": ["No valid Kepler KIC identifier was found in the uploaded FITS header; NASA Archive comparison was skipped."],
                }

            stage_timings["archive_matching_ms"] = round((time.perf_counter() - t_arch0) * 1000.0, 2)
            _log_perf(
                job_id,
                inferred_kepid,
                "archive_matching",
                stage_timings["archive_matching_ms"],
                status="ok",
                archive_cached=archive_data.get("cached", False) if archive_data else False,
            )

            t_persist0 = time.perf_counter()
            result_payload = {
                "target_label": label,
                "kepid": inferred_kepid,
                "kepmag": kepmag,
                "hostname": archive_data.get("hostname") if archive_data else None,
                "detection": features,
                "detected_signals": detected_signals,
                "vetting": vetting,
                "archive": archive_data,
                "signal_matches": signal_matches,
                "diagnostics": {
                    "preprocessing": prep_stats,
                    "odd_even": odd_even,
                    "secondary_eclipse": secondary,
                    "transit_shape": shape,
                    "pixel_centroid_1d": c1d_clean,
                    "tpf_2d": tpf_2d,
                    "signal_consistency": cons_clean,
                },
                "series": {
                    "raw_light_curve": [{"time": round(float(x), 4), "flux": round(float(y), 2)} for x, y in zip(rt, rf)],
                    "detrended_light_curve": [
                        {
                            "time": round(float(x), 4),
                            "flux": round(float(y), 6),
                            "in_transit": bool(abs(((x - t0_bkjd + 0.5 * period) % period) - 0.5 * period) <= 0.5 * (dur_h / 24.0)),
                        }
                        for x, y in zip(dt, df_flux)
                    ],
                    "folded_light_curve": [
                        {"phase": round(float(p), 5), "flux": round(float(y), 6), "model": round(float(m), 6)}
                        for p, y, m in zip(fp, ff, fm)
                    ],
                    "bls_periodogram": [{"period": round(float(p), 4), "power": round(float(pw), 6)} for p, pw in zip(bp, bpow)],
                },
                "plots": plots,
                "provenance": {
                    "data_source": data_source,
                    "fits_files": [{"file": m["file"], "quarter": m["quarter"], "cadences": m["n_cadences"]} for m in fits_metas],
                    "limitations": [
                        "A PLANETARY_TRANSIT_LIKE assessment indicates a transit-like signal, NOT a confirmed exoplanet.",
                        "2-quarter long-cadence baseline restricts BLS search to periods <= 30 days.",
                        "2D TPF difference imaging is only available when a Target Pixel File is cached/present.",
                    ],
                },
                "runtime_s": round(time.perf_counter() - t0, 2),
            }

            result_json_str = json.dumps(result_payload)
            self._update_job(
                job_id,
                status="COMPLETED",
                stage="Completed",
                completed_at=_utc_now(),
                result_json=result_json_str,
            )
            stage_timings["result_persistence_ms"] = round((time.perf_counter() - t_persist0) * 1000.0, 2)
            _log_perf(job_id, inferred_kepid, "result_persistence", stage_timings["result_persistence_ms"], status="ok", payload_bytes=len(result_json_str))

            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            cpu_ms = round((time.process_time() - cpu0) * 1000.0, 2)
            peak_rss_mb = _get_peak_rss_mb()
            ext_wait_ms = round(
                (mast_perf or {}).get("mast_query_ms", 0.0)
                + (mast_perf or {}).get("product_list_ms", 0.0)
                + (mast_perf or {}).get("fits_download_ms", 0.0)
                + stage_timings.get("archive_matching_ms", 0.0),
                2,
            )
            _log_perf(
                job_id,
                inferred_kepid,
                "total",
                total_ms,
                status="ok",
                cpu_ms=cpu_ms,
                external_wait_ms=ext_wait_ms,
                peak_rss_mb=peak_rss_mb,
                concurrent_jobs=concurrent_jobs,
            )
            with self._lock:
                self._last_perf[job_id] = {
                    "job_id": job_id,
                    "kepid": inferred_kepid,
                    "mast": dict(mast_perf or {}),
                    "stages": dict(stage_timings),
                    "total_ms": total_ms,
                    "cpu_ms": cpu_ms,
                    "external_wait_ms": ext_wait_ms,
                    "peak_rss_mb": peak_rss_mb,
                    "concurrent_jobs": concurrent_jobs,
                }
                if len(self._last_perf) > 50:
                    oldest = next(iter(self._last_perf))
                    del self._last_perf[oldest]
            logger.info("Job %s completed in %.2fs (%s -> %s)", job_id, result_payload["runtime_s"], label, vetting["assessment"])
        except Exception as exc:
            logger.exception("Job %s pipeline error [label=%s kepid=%s]: %s", job_id, label, kepid, exc)
            self._update_job(job_id, status="FAILED", stage="Failed", error=str(exc))
