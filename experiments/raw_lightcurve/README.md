# ExoNeural Phase 4 — Raw Light-Curve Transit Detection

Isolated experimental pipeline that downloads real Kepler long-cadence FITS light curves from NASA MAST, cleans and detrends `PDCSAP_FLUX`, runs `astropy.timeseries.BoxLeastSquares` (BLS), extracts transit features, and validates period recovery against independent reference periods.

## Reproduction

```powershell
cd experiments\raw_lightcurve
.\.venv\Scripts\python.exe run_experiment.py
.\.venv\Scripts\python.exe -m pytest tests/
```
