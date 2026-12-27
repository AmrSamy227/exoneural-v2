"""NASA MAST Kepler long-cadence FITS light-curve downloader with local caching."""

import json
import logging
import os
import time
from typing import Dict, List, Optional
import requests

logger = logging.getLogger(__name__)

MAST_DOWNLOAD_URL = "https://mast.stsci.edu/api/v0.1/Download/file"


def _sanitize_tls_env() -> None:
    """Clear broken CA bundle env vars on Windows if the referenced file does not exist."""
    for key in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE"):
        val = os.environ.get(key)
        if val and not os.path.exists(val):
            logger.debug("Removing non-existent TLS env var %s=%s", key, val)
            del os.environ[key]


def format_kic_target(kepid: int) -> str:
    return f"kplr{int(kepid):09d}"


def _load_cache(cache_path: str) -> Dict[str, dict]:
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_cache(cache_path: str, cache: Dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


def query_kepler_llc_products(
    kepid: int,
    cache_path: Optional[str] = None,
    max_quarters: int = 2,
) -> List[dict]:
    """Query NASA MAST for Kepler long-cadence (_llc.fits) light-curve products."""
    target_name = format_kic_target(kepid)
    cache = _load_cache(cache_path) if cache_path else {}
    if target_name in cache and cache[target_name].get("products"):
        return cache[target_name]["products"][:max_quarters]

    _sanitize_tls_env()
    from astroquery.mast import Observations

    obs = Observations.query_criteria(
        obs_collection="Kepler",
        target_name=target_name,
        dataproduct_type="timeseries",
    )
    if len(obs) == 0:
        return []

    products = Observations.get_product_list(obs)
    llc_rows = []
    seen_files = set()
    for row in products:
        fname = str(row["productFilename"])
        if fname.endswith("_llc.fits") and fname not in seen_files:
            seen_files.add(fname)
            llc_rows.append(
                {
                    "filename": fname,
                    "dataURI": str(row["dataURI"]),
                    "size": int(row["size"]) if row["size"] is not None else 0,
                    "obs_id": str(row["obs_id"]),
                }
            )

    llc_rows.sort(key=lambda r: r["filename"])
    if cache_path:
        cache[target_name] = {
            "kepid": int(kepid),
            "target_name": target_name,
            "total_llc_available": len(llc_rows),
            "products": llc_rows,
            "queried_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        _save_cache(cache_path, cache)

    return llc_rows[:max_quarters]


def download_kepler_fits(
    kepid: int,
    raw_dir: str,
    cache_path: Optional[str] = None,
    max_quarters: int = 2,
    timeout: int = 60,
    retries: int = 3,
) -> List[str]:
    """Download up to `max_quarters` Kepler _llc.fits files for `kepid`, using disk cache."""
    _sanitize_tls_env()
    target_dir = os.path.join(raw_dir, format_kic_target(kepid))
    os.makedirs(target_dir, exist_ok=True)

    products = query_kepler_llc_products(kepid, cache_path=cache_path, max_quarters=max_quarters)
    if not products:
        raise RuntimeError(f"No Kepler _llc.fits products found on MAST for KIC {kepid}")

    local_paths: List[str] = []
    for prod in products:
        dest = os.path.join(target_dir, prod["filename"])
        if os.path.exists(dest) and os.path.getsize(dest) > 10_000:
            logger.info("Using cached FITS: %s", dest)
            local_paths.append(dest)
            continue

        last_err = None
        for attempt in range(1, retries + 1):
            try:
                logger.info("Downloading %s (attempt %d/%d)...", prod["filename"], attempt, retries)
                resp = requests.get(
                    MAST_DOWNLOAD_URL,
                    params={"uri": prod["dataURI"]},
                    timeout=timeout,
                    stream=True,
                )
                resp.raise_for_status()
                tmp_dest = dest + ".part"
                with open(tmp_dest, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                os.replace(tmp_dest, dest)
                local_paths.append(dest)
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                logger.warning("Download failed for %s: %s", prod["filename"], exc)
                time.sleep(1.5 * attempt)

        if last_err is not None:
            raise RuntimeError(f"Failed to download {prod['filename']}: {last_err}") from last_err

    return local_paths
