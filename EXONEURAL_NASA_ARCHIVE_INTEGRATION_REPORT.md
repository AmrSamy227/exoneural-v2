# EXONEURAL — NASA EXOPLANET ARCHIVE INTEGRATION & SIGNAL MATCHING REPORT

**Date:** 2026-12-26  
**Services Created:** `web/backend/services/exoplanet_archive.py`, `web/backend/services/signal_matching.py`  
**Endpoint Added:** `GET /archive/target/<kepid>` in `web/backend/app.py`

---

## 1. NASA Archive Tables & Query Strategy

Queries are executed against the official NASA Exoplanet Archive TAP API (`https://exoplanetarchive.ipac.caltech.edu/TAP/sync`) with `(8s connect, 15s read)` timeouts and in-memory per-KIC caching (`TTL = 3600s`):

1. **`cumulative` (Kepler Objects of Interest):** Queried by exact numeric `kepid` to retrieve `kepoi_name`, `kepler_name`, `koi_disposition` (`CONFIRMED`, `CANDIDATE`, `FALSE POSITIVE`, `NOT DISPOSITIONED`), `koi_period`, `koi_time0bk`, `koi_duration`, `koi_depth`, `koi_prad`, `koi_teq`, `koi_model_snr`, `koi_score`, `koi_vet_stat`, `koi_vet_date`, `ra`, `dec`, and `koi_kepmag`.
2. **`pscomppars` (Planetary Systems Composite Parameters):** Queried for confirmed planets (`pl_name`, `hostname`, `pl_letter`, `pl_rade`, `pl_bmasse`, `pl_orbper`, `pl_trandep`, `pl_trandur`, `pl_eqt`, `sy_dist`, `discoverymethod`, `disc_year`).
   - **Alias Handling Discovery:** `pscomppars` does not contain `kepid` or `kepler_name`, and pre-Kepler discoveries such as `Kepler-1 b` (`TrES-2 b`) and `Kepler-2 b` (`HAT-P-7 b`) are stored under their primary discovery names. When `pl_name in (<kepler_names>)` returns empty for a confirmed KOI, `ExoplanetArchiveService` falls back to a tight `±0.002°` (~7.2 arcsec) `ra`/`dec` coordinate query on `pscomppars` and records a transparency warning.

---

## 2. Signal Matching Methodology & Epoch Normalization

Implemented in `web/backend/services/signal_matching.py`:
- **Epoch Normalization (`normalize_epoch_to_bkjd`):** Converts `BJD` epochs (`> 2,000,000`) to Kepler `BKJD` (`BJD - 2454833.0`) before computing wrapped phase offsets (`epoch_diff_days`).
- **Period Tolerance:** Adaptive relative tolerance in `[0.5%, 2.0%]` based on baseline (`< 60 d`) and `SDE` (`< 12`).
- **Harmonics:** Checks `1:1`, `1:2` (`0.5 * P_cat`), and `2:1` (`2.0 * P_cat`), explicitly tagging harmonic matches as `POSSIBLE_HARMONIC_MATCH` rather than exact matches.
- **Matching Outcomes:** `EXACT_OR_STRONG_MATCH`, `POSSIBLE_HARMONIC_MATCH`, `POSSIBLE_MATCH`, `NO_KNOWN_MATCH`, `INSUFFICIENT_DATA`.

---

## 3. Live Verification Results on Real Kepler Targets

| KIC ID | `archive_status` | Confirmed Planets (`pscomppars`) | KOIs (`cumulative`) | Signal Matching Outcome | Period Rel. Diff | Epoch Diff (d) |
| --- | --- | --- | --- | --- | ---: | ---: |
| `11446443` | `ok` | `TrES-2 b` | `K00001.01` (`Confirmed Planet`) | `EXACT_OR_STRONG_MATCH` (`K00001.01`) | `9.9e-5` | `0.0008` |
| `10666592` | `ok` | `HAT-P-7 b` | `K00002.01` (`Confirmed Planet`) | `EXACT_OR_STRONG_MATCH` (`K00002.01`) | `3.1e-5` | `0.0003` |
| `6922244` | `ok` | `Kepler-8 b` | `K00010.01` (`Confirmed Planet`) | `EXACT_OR_STRONG_MATCH` (`K00010.01`) | `2.2e-5` | `0.0020` |
| `10419211` | `ok` | None | `K00742.01` (`False Positive`) | `EXACT_OR_STRONG_MATCH` (`K00742.01`) | `6.0e-6` | `0.0014` |
| `3554600` | `ok` | None | `K00803.01` (`False Positive`) | `EXACT_OR_STRONG_MATCH` (`K00803.01`) | `1.3e-5` | `0.0059` |

---

## 4. Test Results & Limitations

- **Backend Tests (`web/backend/.venv/Scripts/python.exe -m pytest -v`):** **23/23 passed** (`18.37s`), including [test_archive_and_matching.py](file:///d:/amr/ExoNeural-main/ExoNeural-main/web/backend/tests/test_archive_and_matching.py).
- **Limitations:** Archive cache is in-memory per backend worker process; `pscomppars` coordinate fallback assumes `±0.002°` matching around the KOI sky position.
