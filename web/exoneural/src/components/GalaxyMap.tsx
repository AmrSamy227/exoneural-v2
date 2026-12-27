import React, { useEffect, useMemo, useRef, useState } from 'react';
import gsap from 'gsap';
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ExternalLink,
  Filter,
  Globe,
  Orbit,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Star,
  X,
} from 'lucide-react';
import {
  VETTING_DISPLAY,
  type AnalysisJobSummary,
  type PlanetMedia,
  type StellarTargetGroup,
} from '../types/analysis';
import GalaxyScene3D, { type Selected3DObject } from './GalaxyScene3D';
import TiltedCard from './ui/TiltedCard';

export interface GalaxyMapProps {
  apiBaseUrl: string;
  jobs: AnalysisJobSummary[];
  loading?: boolean;
  onRefreshJobs?: () => void;
  onOpenAnalysisRun: (jobId: string) => void;
  onNavigateHome?: () => void;
}

const ARCHIVE_BADGE_MAP: Record<string, { label: string; className: string }> = {
  EXACT_OR_STRONG_MATCH: {
    label: 'Archive Match',
    className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  },
  POSSIBLE_HARMONIC_MATCH: {
    label: 'Harmonic Match',
    className: 'bg-teal-500/15 text-teal-300 border-teal-500/30',
  },
  POSSIBLE_MATCH: {
    label: 'Possible Match',
    className: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  },
  NO_KNOWN_MATCH: {
    label: 'Unmatched Signal',
    className: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  },
  INSUFFICIENT_DATA: {
    label: 'Insufficient Data',
    className: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  },
};

function formatDate(iso?: string | null): string {
  if (!iso) return 'Unknown date';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const GalaxyMap: React.FC<GalaxyMapProps> = ({
  apiBaseUrl,
  jobs,
  loading = false,
  onRefreshJobs,
  onOpenAnalysisRun,
  onNavigateHome,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [vettingFilter, setVettingFilter] = useState<string>('ALL');
  const [archiveFilter, setArchiveFilter] = useState<string>('ALL');
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window === 'undefined' ? true : window.innerWidth >= 768
  );
  const [selectedObj, setSelectedObj] = useState<Selected3DObject | null>(null);
  const [mobileSheetExpanded, setMobileSheetExpanded] = useState(false);
  const [resetSignal, setResetSignal] = useState(0);
  const [mediaMap, setMediaMap] = useState<Record<string, PlanetMedia>>({});
  const fetchedMediaRef = useRef<Set<string>>(new Set());
  const detailPanelRef = useRef<HTMLDivElement | null>(null);
  const detailScrollRef = useRef<HTMLDivElement | null>(null);
  const touchStartYRef = useRef<number | null>(null);

  // Group analysis jobs by unique stellar target so each star appears once in 3D space
  const targetGroups = useMemo<StellarTargetGroup[]>(() => {
    const map = new Map<string, AnalysisJobSummary[]>();
    for (const job of jobs) {
      const key = job.kepid ? `kic:${job.kepid}` : job.target_key || job.job_id;
      const list = map.get(key) || [];
      list.push(job);
      map.set(key, list);
    }

    const groups: StellarTargetGroup[] = [];
    for (const [targetKey, runs] of map.entries()) {
      const sorted = [...runs].sort((a, b) => {
        const ta = new Date(a.created_at || 0).getTime();
        const tb = new Date(b.created_at || 0).getTime();
        return tb - ta;
      });
      const latest = sorted.find((r) => r.status === 'COMPLETED') || sorted[0];

      const confirmedSet = new Set<string>();
      let maxKoiCount = 0;
      for (const r of sorted) {
        if (Array.isArray(r.confirmed_planet_names)) {
          for (const p of r.confirmed_planet_names) {
            if (p) confirmedSet.add(p);
          }
        }
        if ((r.koi_count || 0) > maxKoiCount) {
          maxKoiCount = r.koi_count || 0;
        }
      }

      const kepid = sorted.find((r) => r.kepid != null)?.kepid ?? null;
      const hostname = sorted.find((r) => r.hostname)?.hostname ?? null;

      groups.push({
        targetKey,
        kepid,
        hostname,
        runs: sorted,
        latestRun: latest,
        confirmedPlanetNames: Array.from(confirmedSet),
        koiCount: maxKoiCount,
      });
    }

    return groups.sort((a, b) => {
      const ta = new Date(a.latestRun.created_at || 0).getTime();
      const tb = new Date(b.latestRun.created_at || 0).getTime();
      return tb - ta;
    });
  }, [jobs]);

  const filteredTargets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return targetGroups.filter((t) => {
      if (statusFilter !== 'ALL' && t.latestRun.status !== statusFilter) return false;
      if (vettingFilter !== 'ALL' && t.latestRun.assessment !== vettingFilter) {
        return false;
      }
      if (archiveFilter !== 'ALL' && t.latestRun.match_outcome !== archiveFilter) {
        return false;
      }
      if (!q) return true;
      const hay = [
        t.kepid ? String(t.kepid) : '',
        t.kepid ? `kic ${t.kepid}` : '',
        t.targetKey,
        t.hostname || '',
        ...t.confirmedPlanetNames,
      ]
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }, [targetGroups, searchQuery, statusFilter, vettingFilter, archiveFilter]);

  const stats = useMemo(() => {
    let confirmedTargets = 0;
    let planetaryLike = 0;
    const totalRuns = jobs.length;
    for (const t of targetGroups) {
      if (t.confirmedPlanetNames.length > 0) confirmedTargets += 1;
      if (t.latestRun.assessment === 'PLANETARY_TRANSIT_LIKE') {
        planetaryLike += 1;
      }
    }
    return {
      totalTargets: targetGroups.length,
      confirmedTargets,
      planetaryLike,
      totalRuns,
    };
  }, [targetGroups, jobs.length]);

  const selectedTarget = useMemo(() => {
    if (!selectedObj) return null;
    return targetGroups.find((t) => t.targetKey === selectedObj.targetKey) || null;
  }, [targetGroups, selectedObj]);

  // Fetch NASA catalog media lazily for confirmed planets in visible targets
  useEffect(() => {
    const namesToFetch: string[] = [];
    for (const t of targetGroups) {
      for (const name of t.confirmedPlanetNames) {
        if (!fetchedMediaRef.current.has(name)) {
          fetchedMediaRef.current.add(name);
          namesToFetch.push(name);
        }
      }
    }
    if (namesToFetch.length === 0) return;

    let cancelled = false;
    namesToFetch.slice(0, 12).forEach(async (planetName) => {
      try {
        const res = await fetch(
          `${apiBaseUrl}/api/catalog/media/${encodeURIComponent(planetName)}`
        );
        if (!res.ok) return;
        const data: PlanetMedia = await res.json();
        if (!cancelled && data) {
          setMediaMap((prev) => ({ ...prev, [planetName]: data }));
        }
      } catch {
        // Non-critical visual enhancement; ignore transient fetch errors
      }
    });

    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, targetGroups]);

  // Reset mobile sheet to compact peek whenever a new star/planet is selected
  useEffect(() => {
    setMobileSheetExpanded(false);
  }, [selectedObj?.targetKey, selectedObj?.kind, selectedObj?.planetName]);

  // Animate floating detail panel on selection change
  useEffect(() => {
    const el = detailPanelRef.current;
    if (!el || !selectedTarget) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        { opacity: 0, y: 12 },
        { opacity: 1, y: 0, duration: 0.28, ease: 'power2.out' }
      );
    }, el);
    return () => ctx.revert();
  }, [selectedObj?.targetKey, selectedObj?.kind, selectedObj?.planetName, selectedTarget]);

  const handleReturnToOverview = () => {
    setSelectedObj(null);
    setResetSignal((n) => n + 1);
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (filteredTargets.length > 0) {
      setSelectedObj({ kind: 'star', targetKey: filteredTargets[0].targetKey });
    }
  };

  const latest = selectedTarget?.latestRun;
  const vettingInfo = latest?.assessment
    ? VETTING_DISPLAY[latest.assessment] || {
        label: latest.assessment,
        technical: latest.assessment,
        color: '#94a3b8',
        bg: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
        summary: 'Raw light-curve vetting classification.',
      }
    : null;
  const archiveBadge = latest?.match_outcome
    ? ARCHIVE_BADGE_MAP[latest.match_outcome] || {
        label: latest.match_outcome,
        className: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
      }
    : null;

  const activePlanetName =
    selectedObj?.kind === 'planet'
      ? selectedObj.planetName || selectedTarget?.confirmedPlanetNames[0]
      : selectedTarget?.confirmedPlanetNames[0];
  const activeMedia = activePlanetName ? mediaMap[activePlanetName] : undefined;
  const isSelectedPlanetConfirmed = Boolean(
    selectedObj?.kind === 'planet' &&
      selectedObj.planetName &&
      selectedTarget?.confirmedPlanetNames.includes(selectedObj.planetName)
  );

  const selectedTargetTitle = selectedTarget
    ? selectedTarget.hostname
      ? `${selectedTarget.hostname}${selectedTarget.kepid ? ` (KIC ${selectedTarget.kepid})` : ''}`
      : selectedTarget.kepid
        ? `KIC ${selectedTarget.kepid}`
        : selectedTarget.targetKey
    : '';

  return (
    <div className="relative w-full h-[calc(100vh-4rem)] min-h-[640px] overflow-hidden bg-[#02050d] text-slate-100 select-none">
      {/* Full-Viewport 3D Astronomical Canvas */}
      <div className="absolute inset-0 z-0">
        {filteredTargets.length > 0 ? (
          <GalaxyScene3D
            targets={filteredTargets}
            selected={selectedObj}
            onSelect={setSelectedObj}
            resetSignal={resetSignal}
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center px-6 text-center bg-[radial-gradient(ellipse_at_center,_rgba(14,165,233,0.12)_0%,_#02050d_70%)]">
            <Orbit className="w-12 h-12 text-sky-400/70 mb-3" />
            <h2 className="text-lg font-semibold text-white">
              {targetGroups.length === 0
                ? 'No Stellar Systems Analyzed Yet'
                : 'No Stellar Systems Match Current Filters'}
            </h2>
            <p className="text-sm text-slate-400 max-w-md mt-1">
              {targetGroups.length === 0
                ? 'Run a Raw Light Curve Analysis on a Kepler target (e.g., KIC 11446443) to populate the 3D Stellar Systems Explorer.'
                : 'Adjust your search query or filters in the left panel to view stellar systems.'}
            </p>
            {targetGroups.length === 0 && onNavigateHome && (
              <button
                type="button"
                onClick={onNavigateHome}
                className="mt-4 px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-medium text-sm transition"
              >
                Go to Raw Light Curve Analysis
              </button>
            )}
          </div>
        )}
      </div>

      {/* Top-Right HUD Controls */}
      <div className="absolute top-4 right-4 z-20 flex flex-wrap items-center gap-2">
        <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-950/75 backdrop-blur-md border border-white/10 text-[11px] text-slate-300">
          <Sparkles className="w-3.5 h-3.5 text-sky-400" />
          Confirmed NASA planets only · Illustrative orbital distances
        </span>
        <button
          type="button"
          onClick={handleReturnToOverview}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-950/85 hover:bg-slate-900 backdrop-blur-md border border-sky-400/30 text-xs font-medium text-sky-200 transition shadow-lg"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          Return to Overview
        </button>
      </div>

      {/* Collapsible Left Navigation & Filter Sidebar */}
      <div
        className={`absolute top-3 left-3 bottom-3 sm:top-4 sm:left-4 sm:bottom-4 z-20 flex items-start transition-all duration-300 ${
          sidebarOpen ? 'w-[calc(100vw-1.5rem)] sm:w-88 max-w-sm' : 'w-auto'
        }`}
      >
        {sidebarOpen ? (
          <aside className="w-full max-h-full flex flex-col rounded-2xl bg-white/[0.03] backdrop-blur-xl border border-white/15 shadow-2xl overflow-hidden">
            {/* Sidebar Header */}
            <div className="p-4 border-b border-white/10 flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <Globe className="w-4 h-4 text-sky-400" />
                  <h1 className="text-sm font-semibold tracking-wide text-white uppercase">
                    Stellar Systems Explorer
                  </h1>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Click any 3D star or planet to inspect its NASA catalog &amp; BLS vetting runs.
                </p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                {onRefreshJobs && (
                  <button
                    type="button"
                    onClick={onRefreshJobs}
                    disabled={loading}
                    title="Refresh saved runs"
                    className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-300 transition"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setSidebarOpen(false)}
                  title="Collapse sidebar"
                  className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-300 transition"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Compact Stats Strip */}
            <div className="grid grid-cols-4 gap-1.5 px-4 py-2.5 border-b border-white/10 bg-white/[0.02] text-center">
              <div>
                <div className="text-sm font-semibold text-white">{stats.totalTargets}</div>
                <div className="text-[10px] text-slate-400">Stars</div>
              </div>
              <div>
                <div className="text-sm font-semibold text-emerald-300">{stats.confirmedTargets}</div>
                <div className="text-[10px] text-slate-400">Confirmed</div>
              </div>
              <div>
                <div className="text-sm font-semibold text-sky-300">{stats.planetaryLike}</div>
                <div className="text-[10px] text-slate-400">Transit-Like</div>
              </div>
              <div>
                <div className="text-sm font-semibold text-slate-200">{stats.totalRuns}</div>
                <div className="text-[10px] text-slate-400">Runs</div>
              </div>
            </div>

            {/* Search & Filters */}
            <div className="p-3 border-b border-white/10 space-y-2">
              <form onSubmit={handleSearchSubmit} className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search KIC ID, star, or planet..."
                  className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-slate-900/90 border border-white/10 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-sky-400/60"
                />
              </form>
              <div className="grid grid-cols-3 gap-1.5">
                <select
                  aria-label="Filter by job status"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="px-2 py-1 rounded-md bg-slate-900/90 border border-white/10 text-[11px] text-slate-200 focus:outline-none"
                >
                  <option value="ALL">All Status</option>
                  <option value="COMPLETED">Completed</option>
                  <option value="RUNNING">Running</option>
                  <option value="FAILED">Failed</option>
                </select>
                <select
                  aria-label="Filter by vetting assessment"
                  value={vettingFilter}
                  onChange={(e) => setVettingFilter(e.target.value)}
                  className="px-2 py-1 rounded-md bg-slate-900/90 border border-white/10 text-[11px] text-slate-200 focus:outline-none"
                >
                  <option value="ALL">All Vetting</option>
                  <option value="PLANETARY_TRANSIT_LIKE">Planetary-Like</option>
                  <option value="POSSIBLE_ECLIPSING_BINARY">Eclipsing Binary</option>
                  <option value="POSSIBLE_OFF_TARGET_CONTAMINANT">Contaminant</option>
                  <option value="INCONCLUSIVE">Inconclusive</option>
                </select>
                <select
                  aria-label="Filter by archive match"
                  value={archiveFilter}
                  onChange={(e) => setArchiveFilter(e.target.value)}
                  className="px-2 py-1 rounded-md bg-slate-900/90 border border-white/10 text-[11px] text-slate-200 focus:outline-none"
                >
                  <option value="ALL">All Archive</option>
                  <option value="EXACT_OR_STRONG_MATCH">Exact Match</option>
                  <option value="NO_KNOWN_MATCH">Unmatched</option>
                </select>
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-400 pt-0.5">
                <span className="inline-flex items-center gap-1">
                  <Filter className="w-3 h-3" />
                  Showing {filteredTargets.length} of {targetGroups.length} targets
                </span>
              </div>
            </div>

            {/* Target List */}
            <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
              {filteredTargets.map((target) => {
                const isSelected = selectedObj?.targetKey === target.targetKey;
                const vInfo = target.latestRun.assessment
                  ? VETTING_DISPLAY[target.latestRun.assessment]
                  : null;
                const labelPrimary = target.hostname
                  ? target.hostname
                  : target.kepid
                    ? `KIC ${target.kepid}`
                    : target.targetKey;
                return (
                  <TiltedCard
                    key={target.targetKey}
                    as="button"
                    type="button"
                    maxTilt={4}
                    onClick={() => {
                      setSelectedObj({ kind: 'star', targetKey: target.targetKey });
                      if (typeof window !== 'undefined' && window.innerWidth < 768) {
                        setSidebarOpen(false);
                      }
                    }}
                    className={`w-full text-left p-2.5 transition ${
                      isSelected
                        ? 'bg-sky-500/15 border-sky-400/50 shadow-sm'
                        : 'bg-white/[0.025] hover:bg-white/[0.05] border-white/10'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white truncate">
                        {labelPrimary}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/10 text-slate-300 shrink-0">
                        {target.runs.length} {target.runs.length === 1 ? 'run' : 'runs'}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {target.kepid ? `KIC ${target.kepid}` : target.targetKey}
                      {target.confirmedPlanetNames.length > 0 &&
                        ` · ${target.confirmedPlanetNames.join(', ')}`}
                    </div>
                    <div className="flex flex-wrap items-center gap-1 mt-1.5">
                      {vInfo && (
                        <span className={`text-[10px] px-1.5 py-0.5 rounded border ${vInfo.bg}`}>
                          {vInfo.label}
                        </span>
                      )}
                      {target.confirmedPlanetNames.length > 0 && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded border bg-emerald-500/15 text-emerald-300 border-emerald-500/30">
                          Confirmed Planet
                        </span>
                      )}
                    </div>
                  </TiltedCard>
                );
              })}
            </div>
          </aside>
        ) : (
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open Stellar Systems Explorer"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] backdrop-blur-xl border border-white/15 text-xs font-medium text-white shadow-xl transition"
          >
            <Globe className="w-4 h-4 text-sky-400" />
            <span>Systems ({filteredTargets.length})</span>
            <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
          </button>
        )}
      </div>

      {/* Floating Selected Star / Planet Information Panel (compact swipeable bottom sheet on mobile) */}
      {selectedTarget && selectedObj && (
        <div
          ref={detailPanelRef}
          onTouchStart={(e) => {
            touchStartYRef.current = e.touches[0]?.clientY ?? null;
          }}
          onTouchEnd={(e) => {
            const startY = touchStartYRef.current;
            const endY = e.changedTouches[0]?.clientY ?? null;
            touchStartYRef.current = null;
            if (startY === null || endY === null) return;
            const deltaY = endY - startY;
            if (deltaY < -35) {
              setMobileSheetExpanded(true);
            } else if (deltaY > 35 && (detailScrollRef.current?.scrollTop ?? 0) <= 4) {
              setMobileSheetExpanded(false);
            }
          }}
          className={`absolute right-3 bottom-3 md:top-16 md:bottom-4 md:right-4 z-20 w-[calc(100%-1.5rem)] md:w-96 flex flex-col rounded-2xl bg-[#070d1c]/88 md:bg-white/[0.03] backdrop-blur-xl border border-white/15 shadow-2xl overflow-hidden transition-[max-height] duration-300 ${
            mobileSheetExpanded ? 'max-h-[70dvh] md:max-h-full' : 'max-h-[112px] md:max-h-full'
          }`}
        >
          {/* Mobile Swipe Handle Pill */}
          <button
            type="button"
            onClick={() => setMobileSheetExpanded((v) => !v)}
            aria-label={mobileSheetExpanded ? 'Collapse details' : 'Expand details'}
            className="md:hidden w-full pt-2 pb-1 flex flex-col items-center justify-center shrink-0 focus:outline-none"
          >
            <span className="w-10 h-1 rounded-full bg-white/30" />
          </button>

          {/* Panel Header */}
          <div
            onClick={() => {
              if (typeof window !== 'undefined' && window.innerWidth < 768) {
                setMobileSheetExpanded((v) => !v);
              }
            }}
            className="px-4 pb-3 pt-1 md:p-4 border-b border-white/10 flex items-start justify-between gap-2 cursor-pointer md:cursor-default shrink-0"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-sky-400 font-medium">
                <Star className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">
                  {selectedObj.kind === 'planet'
                    ? isSelectedPlanetConfirmed
                      ? 'Confirmed Exoplanet'
                      : 'Detected Transit Signal'
                    : 'Kepler Host Star System'}
                </span>
              </div>
              <h2 className="text-sm md:text-base font-semibold text-white mt-0.5 truncate">
                {selectedObj.kind === 'planet'
                  ? selectedObj.planetName ||
                    `Signal around ${selectedTarget.kepid ? `KIC ${selectedTarget.kepid}` : selectedTarget.targetKey}`
                  : selectedTargetTitle}
              </h2>
              <p className="text-xs text-slate-400 truncate">
                {mobileSheetExpanded || (typeof window !== 'undefined' && window.innerWidth >= 768) ? (
                  <>
                    Host: {selectedTarget.hostname || `KIC ${selectedTarget.kepid || selectedTarget.targetKey}`}
                    {selectedTarget.kepid ? ` (KIC ${selectedTarget.kepid})` : ''}
                  </>
                ) : (
                  <>
                    {latest?.detected_period_days != null
                      ? `P=${latest.detected_period_days.toFixed(3)} d`
                      : `KIC ${selectedTarget.kepid || selectedTarget.targetKey}`}
                    {latest?.measured_depth_ppm != null
                      ? ` · ${Math.round(latest.measured_depth_ppm).toLocaleString()} ppm`
                      : ''}
                    {' · Swipe up for details'}
                  </>
                )}
              </p>
            </div>
            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setMobileSheetExpanded((v) => !v);
                }}
                aria-label={mobileSheetExpanded ? 'Minimize panel' : 'Expand panel'}
                className="md:hidden p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-sky-300 transition"
              >
                {mobileSheetExpanded ? (
                  <ChevronDown className="w-4 h-4" />
                ) : (
                  <ChevronUp className="w-4 h-4" />
                )}
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedObj(null);
                }}
                aria-label="Close details"
                className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-300 transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div
            ref={detailScrollRef}
            className={`flex-1 overflow-y-auto p-4 space-y-4 ${
              mobileSheetExpanded ? 'block' : 'hidden md:block'
            }`}
          >
            {/* Scientific Distinction Banner */}
            {selectedObj.kind === 'planet' && !isSelectedPlanetConfirmed && (
              <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-200 leading-relaxed">
                This 3D object represents an ExoNeural BLS transit signal or candidate,{' '}
                <strong>not</strong> an officially confirmed exoplanet.
              </div>
            )}

            {/* NASA Artist's Concept Image (when confirmed planet media is available) */}
            {activeMedia?.imageUrl && (
              <div className="rounded-xl overflow-hidden border border-white/10 bg-slate-900/70">
                <img
                  src={activeMedia.imageUrl}
                  alt={`${activePlanetName} — NASA Artist's Concept`}
                  className="w-full h-36 object-cover"
                />
                <div className="px-3 py-2 flex items-center justify-between gap-2 text-[11px] text-slate-300 bg-slate-950/70">
                  <span>{activeMedia.imageType || "Artist's Concept (NASA)"}</span>
                  {activeMedia.threeDUrl && (
                    <a
                      href={activeMedia.threeDUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300 font-medium"
                    >
                      Explore in NASA 3D
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            )}

            {/* Associated Confirmed Planets in this System */}
            <div>
              <div className="text-[11px] uppercase tracking-wider text-slate-400 mb-1.5">
                System Bodies (Click to Focus Camera)
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    setSelectedObj({ kind: 'star', targetKey: selectedTarget.targetKey })
                  }
                  className={`px-2.5 py-1 rounded-lg text-xs border transition ${
                    selectedObj.kind === 'star'
                      ? 'bg-amber-500/20 border-amber-400/50 text-amber-200'
                      : 'bg-white/5 border-white/10 text-slate-300 hover:bg-white/10'
                  }`}
                >
                  ★ {selectedTarget.hostname || `KIC ${selectedTarget.kepid || selectedTarget.targetKey}`}
                </button>
                {selectedTarget.confirmedPlanetNames.map((pName) => {
                  const isActive =
                    selectedObj.kind === 'planet' && selectedObj.planetName === pName;
                  return (
                    <button
                      key={pName}
                      type="button"
                      onClick={() =>
                        setSelectedObj({
                          kind: 'planet',
                          targetKey: selectedTarget.targetKey,
                          planetName: pName,
                        })
                      }
                      className={`px-2.5 py-1 rounded-lg text-xs border transition ${
                        isActive
                          ? 'bg-sky-500/25 border-sky-400/60 text-sky-200'
                          : 'bg-white/5 border-white/10 text-slate-300 hover:bg-white/10'
                      }`}
                    >
                      ● {pName}
                    </button>
                  );
                })}
              </div>
              {selectedTarget.confirmedPlanetNames.length === 0 && (
                <p className="text-[11px] text-slate-400 mt-1.5 leading-relaxed">
                  No confirmed NASA Exoplanet Archive planets for this star — host star only rendered in 3D. Detected transit signals and vetting results are shown below.
                </p>
              )}
            </div>

            {/* Latest Detection & Vetting Summary */}
            {latest && (
              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/10 space-y-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  {vettingInfo && (
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-md border font-medium ${vettingInfo.bg}`}
                    >
                      {vettingInfo.label}
                    </span>
                  )}
                  {archiveBadge && (
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-md border ${archiveBadge.className}`}
                    >
                      {archiveBadge.label}
                    </span>
                  )}
                  {latest.detected_period_days != null && (
                    <span className="telemetry-badge">
                      <span className="text-slate-400">P</span>
                      <span>= {latest.detected_period_days.toFixed(2)} d</span>
                    </span>
                  )}
                  {latest.bls_snr != null && (
                    <span className="telemetry-badge">
                      <span className="text-slate-400">SNR</span>
                      <span>= {latest.bls_snr.toFixed(1)}</span>
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="p-2 rounded-lg bg-slate-900/70">
                    <div className="text-[10px] text-slate-400">Detected Period</div>
                    <div className="font-mono text-slate-100 mt-0.5">
                      {latest.detected_period_days != null
                        ? `${latest.detected_period_days.toFixed(4)} d`
                        : 'Unavailable'}
                    </div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-900/70">
                    <div className="text-[10px] text-slate-400">Transit Depth</div>
                    <div className="font-mono text-slate-100 mt-0.5">
                      {latest.measured_depth_ppm != null
                        ? `${Math.round(latest.measured_depth_ppm).toLocaleString()} ppm`
                        : 'Unavailable'}
                    </div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-900/70">
                    <div className="text-[10px] text-slate-400">Detected Signals</div>
                    <div className="font-mono text-slate-100 mt-0.5">
                      {latest.n_signals ?? '—'}
                    </div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-900/70">
                    <div className="text-[10px] text-slate-400">NASA Catalog KOIs</div>
                    <div className="font-mono text-slate-100 mt-0.5">
                      {latest.koi_count ?? '—'}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Saved Analysis Runs */}
            <div>
              <h3 className="text-xs font-semibold text-slate-200 mb-2">
                Saved Analysis Runs ({selectedTarget.runs.length})
              </h3>
              <div className="space-y-2">
                {selectedTarget.runs.map((run) => (
                  <div
                    key={run.job_id}
                    className="p-2.5 rounded-xl bg-white/[0.03] border border-white/10 space-y-2"
                  >
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-mono text-slate-300">{run.status}</span>
                      <span className="text-slate-400">{formatDate(run.created_at)}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => onOpenAnalysisRun(run.job_id)}
                      className="w-full py-1.5 px-3 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-400/40 text-xs font-medium text-sky-200 transition"
                    >
                      Open Run in Analysis Explorer
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default GalaxyMap;
