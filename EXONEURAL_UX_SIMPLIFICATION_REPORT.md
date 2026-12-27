# EXONEURAL — UX SIMPLIFICATION REPORT

**Date:** 2026-12-26  
**Modified Files:** `web/exoneural/src/App.tsx`, `web/exoneural/src/components/RawLightCurveAnalyzer.tsx`, `web/exoneural/src/components/__tests__/RawLightCurveAnalyzer.test.tsx`

---

## 1. Product Language & Workflow Simplification

- **Tool Switcher (`App.tsx`):**
  - Primary tab: **Search for Planets**
  - Secondary tab: **Classify Known Candidates**
- **Main Analysis Screen (`RawLightCurveAnalyzer.tsx`):**
  - Heading: **`Discover Exoplanets`** (`"Explore distant stars and search for signs of planets orbiting them."`)
  - Input & Actions: **`Enter a Star ID`**, **`Analyze Star`**, **`Upload Kepler Data`**
  - 3-step guide: `1. Collect star observations`, `2. Search for possible planet signals`, `3. Check and analyze the results`
- **Simplified Loading Stages:** Maps backend job stages to `Finding star observations...`, `Preparing brightness data...`, `Searching for repeating signals...`, `Checking the detected signals...`, and `Preparing your results...` without fabricating percentages.

---

## 2. Results Hierarchy & Scientific Safeguards

- **Star Overview:** Star ID (`KIC ...`), star name (`hostname` if available), Kepler mission, data source, and magnitude.
- **What Did We Find?:** Plain-language assessment (`Possible Planet Signal`, `Possible Binary Star`, `Likely Background Star`, `Nearby Contaminating Star`, `Possible Instrumental Issue`, `Not Enough Evidence`) with an explicit notice that it is a scientific assessment, not a confirmed discovery.
- **Signals Detected in This Analysis:** `Time Between Transits`, `Drop in Star Brightness`, `Signal Strength`, `Observed Transits`.
- **Comparison With Known Discoveries & NASA Planet Database:** Separates **Known Planets** (`pscomppars`), **Previously Reported Signals** (`cumulative` KOIs), and **Comparison With Known Discoveries** (`New Transit Signal Candidate` when unmatched).
- **Collapsible Advanced Details (`View Detailed Analysis`):** Collapsed by default; reveals raw technical taxonomy (`PLANETARY_TRANSIT_LIKE`, etc.), BLS SDE/SNR, event-level odd/even, secondary eclipse, 2D TPF centroid, interactive charts (`Repeating Signal Pattern`, `Signal Search Results`, `Cleaned Star Brightness`, `Raw PDCSAP_FLUX`), and `Analysis Diagnostics` PNGs.

---

## 3. Verification

- **Frontend Unit Tests (`npx.cmd vitest run src/`):** **3 files / 10 tests passed** (`2.23s`).
- **Frontend Production Build (`npm.cmd run build`):** **Passed** (`4.74s`).
