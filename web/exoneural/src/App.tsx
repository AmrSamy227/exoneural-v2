import React, { useState, useEffect, useRef, Suspense, lazy } from "react";
import axios from "axios";
import { motion, AnimatePresence } from "framer-motion";
import { Users, Home, Map, Globe, BookOpen } from "lucide-react";

import SpaceBackground from "./components/SpaceBackground";
import HeroSection from "./components/HeroSection";
import type {
  HeroInputMode,
  HeroModelOption,
  HeroPresetOption,
} from "./components/HeroSection";
import Header from "./components/Header";
import PredictionForm from "./components/PredictionForm";
import type { ExternalFormConfig } from "./components/PredictionForm";
import ResultsCard from "./components/ResultsCard";
import LightCurveChart from "./components/LightCurveChart";
import type { LightCurvePresetKey, LightCurveOverrides } from "./components/LightCurveChart";
import FeaturedTargets from "./components/FeaturedTargets";
import RawLightCurveAnalyzer from "./components/RawLightCurveAnalyzer";
import Footer from "./components/Footer";
import MissionBriefing from "./components/MissionBriefing";
import CaptainMessage from "./components/CaptainMessage";
import IntroSequence from "./components/IntroSequence";
import LoadingSpinner from "./components/LoadingSpinner";
import TeamPage from "./components/TeamPage";
import PlanetAnalysis from "./components/PlanetAnalysis";
import MissionLogbook from "./components/MissionLogbook";
import type { AnalysisJobSummary } from "./types/analysis";
import { API_BASE_URL, API_TIMEOUT } from "./config/api";

// Lazy load heavy 3D GalaxyMap (Three.js) and prefetch in background when idle
const loadGalaxyMap = () => import("./components/GalaxyMap");
const GalaxyMap = lazy(loadGalaxyMap);

interface PredictionResult {
  prediction: string;
  confidence: number;
  status?: string;
  error?: string;
  probabilities?: {
    'False Positive': number;
    'Candidate Exoplanet': number;
    'Confirmed Exoplanet': number;
  };
}

export interface Planet {
  id: string;
  name: string;
  mass: number;
  radius: number;
  orbitalPeriod: number;
  distance: number;
  equilibriumTemp: number;
  stellarTemp: number;
  stellarRadius: number;
  detectionConfidence: number;
  classification: 'confirmed' | 'candidate' | 'false-positive';
  discoveryDate: string;
  notes?: string;
  inputData?: any;
  rawPrediction?: string;
  probabilities?: any;
}

type PageId = "intro" | "briefing" | "home" | "map" | "analysis" | "logbook" | "team";

const VALID_PAGES: PageId[] = ["intro", "briefing", "home", "map", "analysis", "logbook", "team"];

function getInitialPage(): PageId {
  try {
    const hash = window.location.hash.replace("#", "") as PageId;
    if (VALID_PAGES.includes(hash)) return hash;
    const saved = sessionStorage.getItem("exoneural_current_page") as PageId | null;
    if (saved && VALID_PAGES.includes(saved)) return saved;
  } catch {
    // Ignore storage errors
  }
  return "intro";
}

function getInitialPlanets(): Planet[] {
  try {
    const saved = sessionStorage.getItem("exoneural_planets");
    if (saved) return JSON.parse(saved);
  } catch {
    // Ignore storage errors
  }
  return [];
}

function App() {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [audioPlaying, setAudioPlaying] = useState(false);

  const [result, setResult] = useState<PredictionResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showMessage, setShowMessage] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const [externalFormConfig, setExternalFormConfig] = useState<ExternalFormConfig | null>(null);
  const [analysisTool, setAnalysisTool] = useState<'raw' | 'koi'>('raw');

  useEffect(() => {
    const onScroll = () => {
      setIsScrolled(window.scrollY > 36);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const [currentPage, setCurrentPage] = useState<PageId>(getInitialPage);

  const [discoveredPlanets, setDiscoveredPlanets] = useState<Planet[]>(getInitialPlanets);
  const [selectedPlanet, setSelectedPlanet] = useState<Planet | null>(null);
  const [savedJobs, setSavedJobs] = useState<AnalysisJobSummary[]>([]);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const fetchSavedJobs = async () => {
    setJobsLoading(true);
    try {
      const res = await axios.get(`${API_BASE_URL}/api/lightcurve/jobs`, { timeout: 20000 });
      if (Array.isArray(res.data?.jobs)) {
        setSavedJobs(res.data.jobs);
      }
    } catch {
      // Non-fatal if backend is unreachable
    } finally {
      setJobsLoading(false);
    }
  };

  useEffect(() => {
    fetchSavedJobs();

    // Warm critical UI images & 3D GalaxyMap chunk in background after initial mount
    const criticalImages = [
      "/images/hero-bg.jpg",
      "/images/space-body-bg.jpg",
      "/images/logbook-bg.jpg",
      "/images/planet-kepler-452b.jpg",
      "/images/planet-kepler-22b.jpg",
      "/images/planet-kepler-186f.jpg",
    ];
    criticalImages.forEach((src) => {
      const img = new Image();
      img.decoding = "async";
      img.src = src;
    });

    const idleTimer = window.setTimeout(() => {
      loadGalaxyMap().catch(() => {});
    }, 1200);
    return () => window.clearTimeout(idleTimer);
  }, []);

  useEffect(() => {
    try {
      sessionStorage.setItem("exoneural_current_page", currentPage);
      if (window.location.hash !== `#${currentPage}`) {
        window.history.replaceState(null, "", `#${currentPage}`);
      }
    } catch {
      // Ignore storage errors
    }
  }, [currentPage]);

  useEffect(() => {
    try {
      sessionStorage.setItem("exoneural_planets", JSON.stringify(discoveredPlanets));
    } catch {
      // Ignore storage errors
    }
  }, [discoveredPlanets]);

  useEffect(() => {
    const onHashChange = () => {
      const hash = window.location.hash.replace("#", "") as PageId;
      if (VALID_PAGES.includes(hash)) {
        setCurrentPage(hash);
      }
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const handleUserInteraction = () => {
    if (audioRef.current && !audioPlaying) {
      audioRef.current.volume = 0.4;
      audioRef.current
        .play()
        .then(() => {
          setAudioPlaying(true);
        })
        .catch(() => {
          // Autoplay blocked until user interacts
        });
    }
    document.removeEventListener("click", handleUserInteraction);
  };

  useEffect(() => {
    document.addEventListener("click", handleUserInteraction);
    return () => {
      document.removeEventListener("click", handleUserInteraction);
    };
  }, []);

  useEffect(() => {
    if (result && !result.error && result.confidence > 0) {
      setShowMessage(true);
    }
  }, [result]);

  const generatePlanetName = (index: number) => {
    const prefixes = ["Kepler", "TRAPPIST", "Proxima", "TOI", "HD", "WASP", "HAT-P", "K2", "EPIC"];
    const prefix = prefixes[Math.floor(Math.random() * prefixes.length)];
    const number = 1000 + index + Math.floor(Math.random() * 9000);
    const suffix = String.fromCharCode(98 + Math.floor(Math.random() * 8));
    return `${prefix}-${number}${suffix}`;
  };

  const classifyPlanet = (prediction: string): 'confirmed' | 'candidate' | 'false-positive' => {
    const pred = prediction.toLowerCase();
    if (pred.includes("confirmed")) return "confirmed";
    if (pred.includes("candidate")) return "candidate";
    return "false-positive";
  };

  const handlePredict = async (data: any) => {
    setLoading(true);
    setError(null);
    setShowMessage(false);

    try {
      if (data?.batch === true && Array.isArray(data.data)) {
        const response = await axios.post(
          `${API_BASE_URL}/batch_predict`,
          { data: data.data },
          { timeout: API_TIMEOUT }
        );
        const batchResults = response.data?.results || [];
        if (batchResults.length === 0) {
          throw new Error("Batch prediction returned no results.");
        }

        const newPlanets: Planet[] = [];
        batchResults.forEach((itemRes: any, idx: number) => {
          if (itemRes && itemRes.confidence !== undefined && !itemRes.error) {
            const rowInput = data.data[itemRes.row_index ?? idx] || {};
            const classification = classifyPlanet(itemRes.prediction);
            newPlanets.push({
              id: `planet-${Date.now()}-${idx}`,
              name: generatePlanetName(discoveredPlanets.length + idx),
              mass: parseFloat(rowInput.koi_prad) || 1.0,
              radius: parseFloat(rowInput.koi_prad) || 1.0,
              orbitalPeriod: parseFloat(rowInput.koi_period) || 365,
              distance: parseFloat(rowInput.koi_sma) || 1.0,
              equilibriumTemp: parseFloat(rowInput.koi_teq) || 288,
              stellarTemp: parseFloat(rowInput.koi_steff) || 5778,
              stellarRadius: parseFloat(rowInput.koi_srad) || 1.0,
              detectionConfidence: itemRes.confidence,
              classification,
              discoveryDate: new Date().toISOString(),
              notes: `Batch row ${(itemRes.row_index ?? idx) + 1}`,
              inputData: rowInput,
              rawPrediction: itemRes.prediction,
              probabilities: itemRes.probabilities,
            });
          }
        });

        if (newPlanets.length > 0) {
          setDiscoveredPlanets((prev) => [...prev, ...newPlanets]);
          setSelectedPlanet(newPlanets[0]);
        }

        const primary = batchResults.find((r: any) => !r.error) || batchResults[0];
        setResult(primary);
        return;
      }

      const response = await axios.post(`${API_BASE_URL}/predict`, data, {
        timeout: API_TIMEOUT,
      });
      const predictionData = response.data;

      setResult(predictionData);
      if (predictionData && predictionData.confidence !== undefined && !predictionData.error) {
        const classification = classifyPlanet(predictionData.prediction);

        const newPlanet: Planet = {
          id: `planet-${Date.now()}`,
          name: generatePlanetName(discoveredPlanets.length),
          mass: parseFloat(data.koi_prad) || 1.0,
          radius: parseFloat(data.koi_prad) || 1.0,
          orbitalPeriod: parseFloat(data.koi_period) || 365,
          distance: parseFloat(data.koi_sma) || 1.0,
          equilibriumTemp: parseFloat(data.koi_teq) || 288,
          stellarTemp: parseFloat(data.koi_steff) || 5778,
          stellarRadius: parseFloat(data.koi_srad) || 1.0,
          detectionConfidence: predictionData.confidence,
          classification,
          discoveryDate: new Date().toISOString(),
          notes: "",
          inputData: data,
          rawPrediction: predictionData.prediction,
          probabilities: predictionData.probabilities,
        };

        setDiscoveredPlanets((prev) => [...prev, newPlanet]);
        setSelectedPlanet(newPlanet);
      }
    } catch (err: any) {
      console.error("Prediction error:", err);

      let errorMessage = "Unexpected error occurred";
      if (err.response?.data?.error) {
        errorMessage = err.response.data.error;
      } else if (err.code === "ECONNABORTED") {
        errorMessage = "Detection request timed out. Please try again.";
      } else if (err.code === "ECONNREFUSED" || err.message?.includes("Network Error")) {
        errorMessage = "Cannot connect to backend. Ensure the prediction service is reachable.";
      } else if (err.message) {
        errorMessage = err.message;
      }
      setError(errorMessage);
      setResult({
        prediction: "Error",
        confidence: 0,
        error: errorMessage,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleHeroLaunch = ({
    model,
    preset,
    inputMode,
  }: {
    model: HeroModelOption;
    preset: HeroPresetOption;
    inputMode: HeroInputMode;
  }) => {
    setAnalysisTool('koi');
    setExternalFormConfig({
      model,
      preset,
      inputMode,
      step: 3,
      nonce: Date.now(),
    });
  };

  const handleFeaturedTargetSelect = (preset: 'confirmed' | 'candidate' | 'hot_jupiter') => {
    setAnalysisTool('koi');
    setExternalFormConfig({
      model: "LightGBM",
      preset,
      inputMode: "manual",
      step: 3,
      nonce: Date.now(),
    });
  };

  const handleApplyLightCurveToClassifier = (
    preset: LightCurvePresetKey,
    overrides: LightCurveOverrides
  ) => {
    setAnalysisTool('koi');
    setExternalFormConfig({
      model: externalFormConfig?.model || "LightGBM",
      preset,
      inputMode: "manual",
      step: 3,
      overrides,
      nonce: Date.now(),
    });
    const workbench = document.getElementById("workbench");
    if (workbench) {
      workbench.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };
  const handleCompleteIntro = () => {
    setCurrentPage("briefing");
  };

  const handleCompleteBriefing = () => {
    setCurrentPage("home");
  };

  const handleViewInMap = () => {
    setCurrentPage("logbook");
    setShowMessage(false);
  };

  const handleCloseMessage = () => {
    setShowMessage(false);
  };

  const handleSelectPlanet = (planet: Planet) => {
    setSelectedPlanet(planet);
    setCurrentPage("analysis");
  };

  const handleUpdatePlanetNotes = (planetId: string, notes: string) => {
    setDiscoveredPlanets((prev) =>
      prev.map((p) => (p.id === planetId ? { ...p, notes } : p))
    );
  };

  const navigateTo = (page: PageId) => {
    setCurrentPage(page);
    if (page === "map" || page === "analysis") {
      fetchSavedJobs();
    }
  };

  const handleOpenAnalysisRun = (jobId: string) => {
    setSelectedJobId(jobId);
    setCurrentPage("analysis");
  };

  const stats = {
    total: discoveredPlanets.length,
    confirmed: discoveredPlanets.filter((p) => p.classification === "confirmed").length,
    candidate: discoveredPlanets.filter((p) => p.classification === "candidate").length,
    falsePositive: discoveredPlanets.filter((p) => p.classification === "false-positive").length,
    avgConfidence:
      discoveredPlanets.length > 0
        ? (
            (discoveredPlanets.reduce((s, p) => s + p.detectionConfidence, 0) /
              discoveredPlanets.length) *
            100
          ).toFixed(1)
        : "0.0",
  };

  const navItems: {
    id: PageId;
    label: string;
    icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
    disabled?: boolean;
    badge?: number;
  }[] = [
    { id: "home", label: "Detection", icon: Home },
    {
      id: "map",
      label: "Galaxy Map",
      icon: Map,
      badge: savedJobs.length > 0 ? savedJobs.length : undefined,
    },
    {
      id: "analysis",
      label: "Analysis",
      icon: Globe,
    },
    {
      id: "logbook",
      label: "Logbook",
      icon: BookOpen,
      badge: discoveredPlanets.length > 0 ? discoveredPlanets.length : undefined,
    },
    { id: "team", label: "Team", icon: Users },
  ];

  const showNav = currentPage !== "briefing" && currentPage !== "intro";

  return (
    <div className="min-h-screen relative overflow-x-clip bg-[var(--bg-deep)] text-[var(--text-primary)]">
      <audio ref={audioRef} src="/sounds/interstellar-theme.mp3" loop preload="none" />

      <SpaceBackground />

      {showNav && (() => {
        const showHudDock = currentPage !== "home" || isScrolled;
        return (
          <header className="fixed top-0 inset-x-0 z-30 pointer-events-none transition-all duration-300">
            <div className="max-w-4xl mx-auto px-2 sm:px-4 pointer-events-auto relative">
              {/* Chamfered Aerospace HUD Dock Backdrop (visible when scrolled or on inner pages) */}
              {showHudDock && (
                <div
                  aria-hidden="true"
                  className="hidden md:block absolute inset-x-2 top-0 h-[60px] pointer-events-none drop-shadow-[0_10px_28px_rgba(2,10,24,0.65)]"
                >
                  <svg
                    viewBox="0 0 1000 60"
                    preserveAspectRatio="none"
                    className="w-full h-full block"
                  >
                    <defs>
                      <linearGradient id="hud-nav-fill" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="rgba(8, 19, 38, 0.88)" />
                        <stop offset="50%" stopColor="rgba(18, 43, 78, 0.86)" />
                        <stop offset="100%" stopColor="rgba(8, 19, 38, 0.88)" />
                      </linearGradient>
                      <linearGradient id="hud-nav-stroke" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="rgba(125, 211, 252, 0.25)" />
                        <stop offset="50%" stopColor="rgba(186, 230, 253, 0.55)" />
                        <stop offset="100%" stopColor="rgba(125, 211, 252, 0.25)" />
                      </linearGradient>
                    </defs>
                    <path
                      d="M 0 0 L 1000 0 L 972 44 Q 969 48 962 48 L 598 48 L 580 58 L 420 58 L 402 48 L 38 48 Q 31 48 28 44 Z"
                      fill="url(#hud-nav-fill)"
                      stroke="url(#hud-nav-stroke)"
                      strokeWidth="1.25"
                    />
                  </svg>
                </div>
              )}

              {/* Desktop Navbar (md+): symmetric [Detection, Galaxy Map] EXONEURAL [Analysis, Logbook, Team] */}
              <div
                className={`hidden md:flex relative z-10 items-center justify-center gap-7 lg:gap-9 transition-all duration-300 ${
                  showHudDock ? "h-[54px] px-10" : "h-16 px-4"
                }`}
              >
                <nav aria-label="Primary navigation left" className="flex items-center gap-6 lg:gap-7">
                  {navItems.slice(0, 2).map((item) => {
                    const isActive = currentPage === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => navigateTo(item.id)}
                        disabled={item.disabled}
                        className={`relative font-display uppercase tracking-[0.14em] text-xs lg:text-[13px] py-1 transition-colors ${
                          isActive
                            ? "text-[#38BDF8]"
                            : item.disabled
                            ? "text-white/30 cursor-not-allowed"
                            : "text-white/80 hover:text-white"
                        }`}
                      >
                        {item.label}
                        {item.badge !== undefined && (
                          <span className="ml-1.5 text-[10px] font-mono text-[var(--accent-hover)]">
                            ({item.badge})
                          </span>
                        )}
                        {isActive && showHudDock && (
                          <span
                            aria-hidden="true"
                            className="absolute left-1/2 -translate-x-1/2 -bottom-2.5 w-8 h-[2px] rounded-full bg-[#38BDF8] shadow-[0_0_10px_#38BDF8]"
                          />
                        )}
                      </button>
                    );
                  })}
                </nav>

                <button
                  type="button"
                  onClick={() => navigateTo("home")}
                  className="font-nasa text-base sm:text-lg tracking-[0.26em] text-white hover:text-[var(--accent-hover)] transition-colors shrink-0 px-2"
                >
                  EXONEURAL
                </button>

                <nav aria-label="Primary navigation right" className="flex items-center gap-6 lg:gap-7">
                  {navItems.slice(2).map((item) => {
                    const isActive = currentPage === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => navigateTo(item.id)}
                        disabled={item.disabled}
                        className={`relative font-display uppercase tracking-[0.14em] text-xs lg:text-[13px] py-1 transition-colors ${
                          isActive
                            ? "text-[#38BDF8]"
                            : item.disabled
                            ? "text-white/30 cursor-not-allowed"
                            : "text-white/80 hover:text-white"
                        }`}
                      >
                        {item.label}
                        {isActive && showHudDock && (
                          <span
                            aria-hidden="true"
                            className="absolute left-1/2 -translate-x-1/2 -bottom-2.5 w-8 h-[2px] rounded-full bg-[#38BDF8] shadow-[0_0_10px_#38BDF8]"
                          />
                        )}
                      </button>
                    );
                  })}
                </nav>
              </div>

              {/* Mobile Navbar (< md): Desktop-style centered EXONEURAL + inline links */}
              <div
                className={`md:hidden px-3 py-2.5 flex flex-col items-center gap-2 transition-all duration-300 ${
                  showHudDock
                    ? "mx-1 rounded-b-2xl bg-gradient-to-r from-[#081326]/95 via-[#122B4E]/95 to-[#081326]/95 backdrop-blur-md border-x border-b border-sky-300/30 shadow-[0_8px_24px_rgba(2,10,24,0.65)]"
                    : ""
                }`}
              >
                <button
                  type="button"
                  onClick={() => navigateTo("home")}
                  className="font-nasa text-sm tracking-[0.26em] text-white"
                >
                  EXONEURAL
                </button>
                <nav
                  aria-label="Mobile navigation"
                  className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1"
                >
                  {navItems.map((item) => {
                    const isActive = currentPage === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => navigateTo(item.id)}
                        disabled={item.disabled}
                        className={`font-display uppercase tracking-[0.12em] text-[11px] transition-colors ${
                          isActive
                            ? "text-[#38BDF8]"
                            : item.disabled
                            ? "text-white/30 cursor-not-allowed"
                            : "text-white/80 hover:text-white"
                        }`}
                      >
                        {item.label}
                        {item.badge !== undefined && (
                          <span className="ml-1 text-[10px] font-mono text-[var(--accent-hover)]">
                            ({item.badge})
                          </span>
                        )}
                      </button>
                    );
                  })}
                </nav>
              </div>
            </div>
          </header>
        );
      })()}

      {/* Main Pages (no z-index on main so fixed mobile sheets/drawers layer cleanly above header) */}
      <main className={`relative min-h-screen ${showNav && currentPage !== "home" ? "pt-[76px] md:pt-[60px]" : ""}`}>
        {currentPage === "intro" && (
          <IntroSequence onComplete={handleCompleteIntro} />
        )}

        {currentPage === "briefing" && (
          <MissionBriefing onComplete={handleCompleteBriefing} />
        )}

        {currentPage === "home" && (
          <>
            <HeroSection onLaunch={handleHeroLaunch} />

            <div className="max-w-6xl mx-auto px-4 sm:px-6 pb-8">
              <Header />

              {/* Discovery Stats Banner */}
              {discoveredPlanets.length > 0 && (
                <motion.section
                  aria-label="Session detection summary"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
                  className="mb-8 surface-panel p-5"
                >
                  <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                    <div>
                      <h2 className="text-sm font-medium text-[var(--text-primary)]">
                        Session Detection Telemetry
                      </h2>
                      <p className="text-xs font-mono tabular-nums text-[var(--text-secondary)] mt-0.5">
                        {stats.total} target{stats.total !== 1 ? "s" : ""} logged · Mean confidence {stats.avgConfidence}%
                      </p>
                    </div>

                    <div className="grid grid-cols-3 gap-3 sm:gap-4">
                      <div className="px-3.5 py-2 bg-[var(--bg-deep)] border border-[var(--border-hairline)] rounded-lg">
                        <span className="block text-[11px] text-[var(--text-muted)]">Confirmed</span>
                        <span className="text-lg font-mono font-medium tabular-nums text-[var(--status-confirmed)]">
                          {stats.confirmed}
                        </span>
                      </div>
                      <div className="px-3.5 py-2 bg-[var(--bg-deep)] border border-[var(--border-hairline)] rounded-lg">
                        <span className="block text-[11px] text-[var(--text-muted)]">Candidate</span>
                        <span className="text-lg font-mono font-medium tabular-nums text-[var(--status-candidate)]">
                          {stats.candidate}
                        </span>
                      </div>
                      <div className="px-3.5 py-2 bg-[var(--bg-deep)] border border-[var(--border-hairline)] rounded-lg">
                        <span className="block text-[11px] text-[var(--text-muted)]">False positive</span>
                        <span className="text-lg font-mono font-medium tabular-nums text-[var(--status-false-positive)]">
                          {stats.falsePositive}
                        </span>
                      </div>
                    </div>
                  </div>
                </motion.section>
              )}

              {/* Exoplanet Analysis Tool Switcher */}
              <div className="mb-6">
                <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 mb-4">
                  <div>
                    <h2 className="text-xl sm:text-2xl font-medium text-[var(--text-primary)]">
                      Exoplanet Analysis
                    </h2>
                    <p className="text-xs sm:text-sm text-[var(--text-secondary)] mt-0.5">
                      Choose between real NASA MAST light-curve transit detection or Kepler KOI catalog classification.
                    </p>
                  </div>
                </div>

                <div
                  role="tablist"
                  aria-label="Exoplanet analysis tools"
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={analysisTool === 'raw'}
                    onClick={() => setAnalysisTool('raw')}
                    className={`text-left p-4 rounded-xl border transition-colors ${
                      analysisTool === 'raw'
                        ? 'bg-[var(--accent-muted)] border-[rgba(14,165,233,0.5)]'
                        : 'bg-[var(--bg-surface)] border-[var(--border-hairline)] hover:border-white/20'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[var(--text-primary)]">
                        Search for Planets
                      </span>
                      <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-[rgba(14,165,233,0.2)] text-[var(--accent-hover)]">
                        Primary
                      </span>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] mt-1">
                      Explore distant stars using real NASA brightness observations, search for repeating signals, and compare with known planets.
                    </p>
                  </button>

                  <button
                    type="button"
                    role="tab"
                    aria-selected={analysisTool === 'koi'}
                    onClick={() => setAnalysisTool('koi')}
                    className={`text-left p-4 rounded-xl border transition-colors ${
                      analysisTool === 'koi'
                        ? 'bg-[var(--accent-muted)] border-[rgba(14,165,233,0.5)]'
                        : 'bg-[var(--bg-surface)] border-[var(--border-hairline)] hover:border-white/20'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[var(--text-primary)]">
                        Classify Known Candidates
                      </span>
                      <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-white/10 text-[var(--text-secondary)]">
                        Secondary
                      </span>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] mt-1">
                      Classify existing Kepler Objects of Interest using the trained 31-feature LightGBM model.
                    </p>
                  </button>
                </div>
              </div>

              {analysisTool === 'raw' ? (
                <div role="tabpanel" aria-label="Raw Light Curve Analysis" className="mb-8">
                  <RawLightCurveAnalyzer apiBaseUrl={API_BASE_URL} onJobsChanged={fetchSavedJobs} />
                </div>
              ) : (
                <div role="tabpanel" aria-label="KOI Classification" className="space-y-6 mb-8">
                  {error && (
                    <div
                      role="alert"
                      className="p-4 bg-[rgba(239,68,68,0.1)] border border-[rgba(239,68,68,0.3)] rounded-xl text-sm text-[var(--status-false-positive)]"
                    >
                      <p className="font-medium">Connection error</p>
                      <p className="mt-1 text-xs opacity-90">{error}</p>
                    </div>
                  )}

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
                    <PredictionForm
                      onPredict={handlePredict}
                      loading={loading}
                      externalConfig={externalFormConfig}
                    />
                    <ResultsCard
                      result={result}
                      loading={loading}
                      onViewInMap={handleViewInMap}
                    />
                  </div>

                  <LightCurveChart
                    selectedPlanet={selectedPlanet}
                    activePreset={externalFormConfig?.preset}
                    onApplyToClassifier={handleApplyLightCurveToClassifier}
                  />

                  <FeaturedTargets onSelectTarget={handleFeaturedTargetSelect} />
                </div>
              )}

              <Footer onNavigateTeam={() => navigateTo("team")} />
            </div>
          </>
        )}

        {currentPage === "map" && (
          <Suspense fallback={<LoadingSpinner message="Loading Stellar Systems Explorer..." size="lg" />}>
            <GalaxyMap
              apiBaseUrl={API_BASE_URL}
              jobs={savedJobs}
              loading={jobsLoading}
              onRefreshJobs={fetchSavedJobs}
              onOpenAnalysisRun={handleOpenAnalysisRun}
              onNavigateHome={() => navigateTo("home")}
            />
          </Suspense>
        )}

        {currentPage === "analysis" && (
          <Suspense fallback={<LoadingSpinner message="Loading Target Analysis Explorer..." size="lg" />}>
            <PlanetAnalysis
              apiBaseUrl={API_BASE_URL}
              jobs={savedJobs}
              selectedJobId={selectedJobId}
              onSelectJobId={setSelectedJobId}
              onNavigateHome={() => navigateTo("home")}
            />
          </Suspense>
        )}

        {currentPage === "logbook" && (
          <Suspense fallback={<LoadingSpinner message="Loading Mission Logbook..." size="lg" />}>
            <MissionLogbook
              planets={discoveredPlanets}
              onSelectPlanet={handleSelectPlanet}
              onUpdateNotes={handleUpdatePlanetNotes}
            />
          </Suspense>
        )}

        {currentPage === "team" && (
          <Suspense fallback={<LoadingSpinner message="Loading Team..." size="lg" />}>
            <TeamPage />
          </Suspense>
        )}
      </main>

      <AnimatePresence>
        {showMessage && result && (
          <CaptainMessage
            prediction={result.prediction}
            confidence={result.confidence}
            onClose={handleCloseMessage}
          />
        )}
      </AnimatePresence>
    </div>
  );
}

export default App;
