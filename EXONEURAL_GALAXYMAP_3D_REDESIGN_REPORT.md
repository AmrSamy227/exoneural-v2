# ExoNeural — GalaxyMap 3D Redesign Report

## 1. Overview
`GalaxyMap.tsx` has been redesigned from a card-based directory back into an interactive **3D Stellar Systems Explorer** built with **Three.js**, **React Three Fiber**, **@react-three/drei**, and **GSAP**.

Each analyzed Kepler target (`StellarTargetGroup`) is rendered as an independent stellar system in 3D space (**STAR → ITS PLANETS**), rather than placing planets from different host stars around a single shared star.

---

## 2. Architecture & Files Changed
- **[GalaxyScene3D.tsx](file:///d:/amr/ExoNeural-main/ExoNeural-main/web/exoneural/src/components/GalaxyScene3D.tsx)**
  - Renders the full-viewport `<Canvas>` with deep-space starfield (`<Stars />`), ambient lighting, and `OrbitControls` (pan, zoom, rotate with damping).
  - **`StarSystem`**: Places each unique stellar target in 3D space with a glowing central star mesh, subtle corona halo, schematic orbital rings (`<Line />`), and floating `<Html>` labels.
  - **`PlanetNode`**: Renders each confirmed planet or detected transit signal as an actual 3D sphere orbiting its own host star with cached procedural equirectangular `CanvasTexture` color + bump maps, hover highlight, and click selection.
  - **`CameraRig`**: Uses **GSAP** (`gsap.to` on `camera.position` and `controlsRef.current.target`) for smooth focus transitions when clicking a star, clicking a planet, selecting from the sidebar/search, or clicking **Return to Overview**.
  - **WebGL Fallback**: Checks `hasWebGLSupport()` and falls back cleanly to selectable system buttons when WebGL is unavailable (such as headless/jsdom test environments).
- **[GalaxyMap.tsx](file:///d:/amr/ExoNeural-main/ExoNeural-main/web/exoneural/src/components/GalaxyMap.tsx)**
  - Houses `<GalaxyScene3D>` as the dominant full-viewport canvas (`h-[calc(100vh-4rem)] min-h-[640px]`).
  - **Collapsible Left Sidebar**: Provides search (KIC ID, host star, planet name), status/vetting/archive filters, unique-target stats, and a compact clickable target list.
  - **Top-Right HUD**: Includes **Return to Overview** and an explicit schematic-scale/procedural-surface disclosure pill.
  - **Floating Selected-Object Panel**: Displays Star or Planet/Signal details with GSAP entrance animation, clickable system body pills to focus the camera on the star or any associated planet/signal, NASA Science `Artist's Concept` preview + `Explore in NASA 3D` link (when available from `/api/catalog/media/<planet_name>`), latest BLS/vetting metrics, and `Saved Analysis Runs (N)` with **Open Run in Analysis Explorer**.
- **[GalaxyMapAndPlanetAnalysis.test.tsx](file:///d:/amr/ExoNeural-main/ExoNeural-main/web/exoneural/src/components/__tests__/GalaxyMapAndPlanetAnalysis.test.tsx)**
  - Updated `GalaxyMap` tests to verify unique KIC grouping, opening a saved run, switching focus to a confirmed planet (`● TrES-2 b`), and returning to overview.

---

## 3. Scientific & Provenance Guardrails
- **Illustrative 3D Surfaces vs. NASA Media**: Procedural `CanvasTexture` planet maps are treated strictly as illustrative representations; 2D NASA `Artist's Concept` images are never stretched into spherical textures and are shown in the floating info panel with explicit attribution.
- **Taxonomy Separation**: Confirmed catalog planets (`Confirmed Exoplanet`) are visually and textually separated from ExoNeural BLS transit signals (`Detected Transit Signal` — explicitly noted as *not* an official exoplanet confirmation).
- **Preserved Systems**: `App.tsx`, `PlanetAnalysis.tsx`, `RawLightCurveAnalyzer.tsx`, backend APIs, SQLite persistence, BLS detection, Phase 5.2 vetting, and NASA Archive matching remain untouched.

---

## 4. Verification Results
- `npx.cmd tsc --noEmit` — **Passed** (0 errors)
- `npx.cmd vitest run src/` — **Passed** (4 test files, **14/14 tests passed**)
- `npm.cmd run build` — **Passed** (`vite build` succeeded in 7.11s)
- Flask backend daemon (`task-697`) running on port `5000`.
