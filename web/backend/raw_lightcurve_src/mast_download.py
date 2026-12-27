"""NASA MAST Kepler long-cadence FITS light-curve downloader with local caching."""

from contextlib import contextmanager
import json
import logging
import os
import threading
import time
from typing import Callable, Dict, Iterator, List, Optional, TypeVar
import uuid
import requests

logger = logging.getLogger(__name__)

MAST_DOWNLOAD_URL = "https://mast.stsci.edu/api/v0.1/Download/file"
_T = TypeVar("_T")
_CACHE_LOCK = threading.Lock()
_PORTAL_TIMEOUT_LOCK = threading.Lock()


@contextmanager
def _scoped_portal_timeout(observations_cls: object, timeout: int) -> Iterator[None]:
    """Temporarily set Astroquery portal timeout without leaking to other operations."""
    portal_conn = getattr(observations_cls, "_portal_api_connection", None)
    if portal_conn is None or not hasattr(portal_conn, "TIMEOUT"):
        yield
        return
    with _PORTAL_TIMEOUT_LOCK:
        prev_timeout = portal_conn.TIMEOUT
        portal_conn.TIMEOUT = timeout
        try:
            yield
        finally:
            portal_conn.TIMEOUT = prev_timeout


class MastRetrievalError(RuntimeError):
    """Structured MAST retrieval error preserving stage and user-safe message."""

    def __init__(self, message: str, *, stage: str, kepid: int, http_status: Optional[int] = None):
        super().__init__(message)
        self.stage = stage
        self.kepid = kepid
        self.http_status = http_status


def _sanitize_tls_env() -> None:
    """Clear broken CA bundle env vars on Windows if the referenced file does not exist."""
    for key in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "SSL_CERT_FILE"):
        val = os.environ.get(key)
        if val and not os.path.exists(val):
            logger.debug("Removing non-existent TLS env var %s=%s", key, val)
            del os.environ[key]


def format_kic_target(kepid: int) -> str:
    return f"kplr{int(kepid):09d}"


def _extract_http_details(exc: Exception) -> tuple[Optional[int], Optional[str]]:
    resp = getattr(exc, "response", None)
    if resp is None:
        return None, None
    status = getattr(resp, "status_code", None)
    snippet = None
    try:
        text = getattr(resp, "text", None)
        if isinstance(text, str) and text.strip():
            snippet = text.strip()[:300]
    except Exception:
        pass
    return status, snippet


def _is_permanent_error(exc: Exception) -> bool:
    status, _ = _extract_http_details(exc)
    if status is not None and 400 <= status < 500 and status != 429:
        return True
    if exc.__class__.__name__ in ("InvalidQueryError", "ValueError"):
        return True
    return False


def _run_with_retry(
    fn: Callable[[], _T],
    *,
    stage: str,
    kepid: int,
    target_name: str,
    retries: int = 3,
    base_delay: float = 1.5,
    retry_counter: Optional[List[int]] = None,
) -> _T:
    last_exc: Optional[Exception] = None
    for attempt in range(1, max(1, retries) + 1):
        try:
            return fn()
        except Exception as exc:
            if retry_counter is not None and attempt > 1:
                retry_counter[0] += 1
            last_exc = exc
            status, snippet = _extract_http_details(exc)
            permanent = _is_permanent_error(exc)
            logger.exception(
                "MAST operation failed [stage=%s kepid=%s target=%s attempt=%d/%d http_status=%s permanent=%s response=%s]",
                stage,
                kepid,
                target_name,
                attempt,
                retries,
                status,
                permanent,
                snippet,
            )
            if permanent or attempt >= retries:
                break
            if retry_counter is not None:
                retry_counter[0] += 1
            delay = min(base_delay * (2 ** (attempt - 1)), 10.0)
            time.sleep(delay)

    assert last_exc is not None
    status, _ = _extract_http_details(last_exc)
    if isinstance(last_exc, requests.exceptions.Timeout):
        user_msg = f"NASA MAST timed out during {stage} for KIC {kepid}. Please retry shortly."
    elif status is not None and status >= 500:
        user_msg = f"NASA MAST service returned HTTP {status} during {stage} for KIC {kepid}. Please retry shortly."
    elif status is not None and 400 <= status < 500:
        user_msg = f"NASA MAST rejected the request (HTTP {status}) during {stage} for KIC {kepid}."
    elif last_exc.__class__.__name__ == "RemoteServiceError":
        user_msg = f"NASA MAST {stage} failed for KIC {kepid}: {last_exc}"
    else:
        user_msg = f"NASA MAST {stage} failed for KIC {kepid} due to a connection or service error. Please retry shortly."
    raise MastRetrievalError(user_msg, stage=stage, kepid=kepid, http_status=status) from last_exc


def _load_cache(cache_path: str) -> Dict[str, dict]:
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_cache(cache_path: str, cache: Dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
    tmp_cache = f"{cache_path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_cache, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)
    os.replace(tmp_cache, cache_path)


def query_kepler_llc_products(
    kepid: int,
    cache_path: Optional[str] = None,
    max_quarters: int = 2,
    timeout: int = 30,
    retries: int = 3,
    perf_stats: Optional[Dict] = None,
) -> List[dict]:
    """Query NASA MAST for Kepler long-cadence (_llc.fits) light-curve products."""
    target_name = format_kic_target(kepid)
    if cache_path:
        with _CACHE_LOCK:
            cache = _load_cache(cache_path)
            if target_name in cache and cache[target_name].get("products"):
                if perf_stats is not None:
                    perf_stats["metadata_cache_hit"] = True
                    perf_stats["mast_query_ms"] = 0.0
                    perf_stats["product_list_ms"] = 0.0
                return cache[target_name]["products"][:max_quarters]

    if perf_stats is not None:
        perf_stats["metadata_cache_hit"] = False

    _sanitize_tls_env()
    from astroquery.mast import Observations

    with _scoped_portal_timeout(Observations, timeout):
        q_retries = [0]
        t_q0 = time.perf_counter()
        obs = _run_with_retry(
            lambda: Observations.query_criteria(
                obs_collection="Kepler",
                target_name=target_name,
                dataproduct_type="timeseries",
            ),
            stage="query_observations",
            kepid=int(kepid),
            target_name=target_name,
            retries=retries,
            retry_counter=q_retries,
        )
        if perf_stats is not None:
            perf_stats["mast_query_ms"] = round((time.perf_counter() - t_q0) * 1000.0, 2)
            perf_stats["mast_query_retries"] = q_retries[0]
            perf_stats["n_observations"] = len(obs)

        if len(obs) == 0:
            logger.info("MAST query returned 0 observations [kepid=%s target=%s]", kepid, target_name)
            return []

        p_retries = [0]
        t_p0 = time.perf_counter()
        products = _run_with_retry(
            lambda: Observations.get_product_list(obs),
            stage="get_product_list",
            kepid=int(kepid),
            target_name=target_name,
            retries=retries,
            retry_counter=p_retries,
        )
        if perf_stats is not None:
            perf_stats["product_list_ms"] = round((time.perf_counter() - t_p0) * 1000.0, 2)
            perf_stats["product_list_retries"] = p_retries[0]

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
        with _CACHE_LOCK:
            cache = _load_cache(cache_path)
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
    perf_stats: Optional[Dict] = None,
) -> List[str]:
    """Download up to `max_quarters` Kepler _llc.fits files for `kepid`, using disk cache."""
    _sanitize_tls_env()
    target_name = format_kic_target(kepid)
    target_dir = os.path.join(raw_dir, target_name)
    os.makedirs(target_dir, exist_ok=True)

    products = query_kepler_llc_products(
        kepid,
        cache_path=cache_path,
        max_quarters=max_quarters,
        timeout=min(timeout, 30),
        retries=retries,
        perf_stats=perf_stats,
    )
    if not products:
        raise MastRetrievalError(
            f"No Kepler _llc.fits products found on MAST for KIC {kepid}",
            stage="empty_results",
            kepid=int(kepid),
        )

    local_paths: List[str] = []
    downloaded_bytes = 0
    dl_retries_total = 0
    quarters_cached = 0
    quarters_downloaded = 0
    t_dl_all0 = time.perf_counter()
    with requests.Session() as session:
        for prod in products:
            dest = os.path.join(target_dir, prod["filename"])
            if os.path.exists(dest) and os.path.getsize(dest) > 10_000:
                logger.info("Using cached FITS: %s", dest)
                local_paths.append(dest)
                quarters_cached += 1
                continue

            def _download_one() -> str:
                tmp_dest = f"{dest}.{uuid.uuid4().hex}.part"
                try:
                    logger.info("Downloading %s for KIC %s...", prod["filename"], kepid)
                    resp = session.get(
                        MAST_DOWNLOAD_URL,
                        params={"uri": prod["dataURI"]},
                        timeout=timeout,
                        stream=True,
                    )
                    resp.raise_for_status()
                    with open(tmp_dest, "wb") as f:
                        for chunk in resp.iter_content(chunk_size=65536):
                            if chunk:
                                f.write(chunk)
                    os.replace(tmp_dest, dest)
                    return dest
                except Exception:
                    if os.path.exists(tmp_dest):
                        try:
                            os.remove(tmp_dest)
                        except OSError:
                            pass
                    raise

            q_dl_retries = [0]
            saved_path = _run_with_retry(
                _download_one,
                stage="fits_download",
                kepid=int(kepid),
                target_name=f"{target_name}/{prod['filename']}",
                retries=retries,
                retry_counter=q_dl_retries,
            )
            dl_retries_total += q_dl_retries[0]
            quarters_downloaded += 1
            if os.path.exists(saved_path):
                downloaded_bytes += os.path.getsize(saved_path)
            local_paths.append(saved_path)

    if perf_stats is not None:
        perf_stats["fits_download_ms"] = round((time.perf_counter() - t_dl_all0) * 1000.0, 2)
        perf_stats["fits_download_retries"] = dl_retries_total
        perf_stats["downloaded_bytes"] = downloaded_bytes
        perf_stats["quarters_cached"] = quarters_cached
        perf_stats["quarters_downloaded"] = quarters_downloaded
        perf_stats["n_fits_files"] = len(local_paths)

    return local_paths
