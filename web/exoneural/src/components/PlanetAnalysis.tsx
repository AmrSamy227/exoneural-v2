import React, { useState, useMemo, useEffect } from 'react';
import axios from 'axios';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Box,
  CheckCircle2,
  ExternalLink,
  Globe,
  Loader2,
  Menu,
  Search,
  Sparkles,
  Telescope,
  X,
  XCircle,
} from 'lucide-react';
import {
  ComposedChart,
  LineChart,
  Line,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import type {
  AnalysisJobDetail,
  AnalysisJobSummary,
  PlanetMedia,
} from '../types/analysis';
import { VETTING_DISPLAY } from '../types/analysis';
import TiltedCard from './ui/TiltedCard';

interface PlanetAnalysisProps {
  apiBaseUrl: string;
  jobs: AnalysisJobSummary[];
  selectedJobId: string | null;
  onSelectJobId: (jobId: string) => void;
  onNavigateHome?: () => void;
}

type ChartTab = 'folded' | 'periodogram' | 'detrended' | 'raw' | 'plots';

function fmt(val: any, unit = '', digits = 3): string {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'Not available';
  const n = Number(val);
  return `${Number.isInteger(n) && digits === 0 ? n : n.toFixed(digits)}${unit}`;
}

const PlanetAnalysis: React.FC<PlanetAnalysisProps> = ({
  apiBaseUrl,
  jobs = [],
  selectedJobId,
  onSelectJobId,
  onNavigateHome,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [runsPage, setRunsPage] = useState(1);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [activeChart, setActiveChart] = useState<ChartTab>('folded');
  const [jobDetail, setJobDetail] = useState<AnalysisJobDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [mediaMap, setMediaMap] = useState<Record<string, PlanetMedia>>({});
  const [open3DPlanet, setOpen3DPlanet] = useState<string | null>(null);

  const activeJobId = useMemo(() => {
    if (selectedJobId && jobs.some((j) => j.job_id === selectedJobId)) {
      return selectedJobId;
    }
    const firstCompleted = jobs.find((j) => j.status === 'COMPLETED');
    return (firstCompleted || jobs[0])?.job_id || null;
  }, [selectedJobId, jobs]);

  useEffect(() => {
    setOpen3DPlanet(null);
    if (!activeJobId) {
      setJobDetail(null);
      return;
    }
    let cancelled = false;
    setLoadingDetail(true);
    setDetailError(null);
    axios
      .get(`${apiBaseUrl}/api/lightcurve/jobs/${activeJobId}`, { timeout: 12000 })
      .then((res) => {
        if (!cancelled) setJobDetail(res.data?.job || null);
      })
      .catch((err) => {
        if (!cancelled) {
          setDetailError(err.response?.data?.error || err.message || 'Failed to load analysis run.');
          setJobDetail(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeJobId, apiBaseUrl]);

  // Lazy-fetch NASA Science media only for confirmed catalog planets on the active run
  useEffect(() => {
    const confirmed = jobDetail?.result?.archive?.confirmed_planets || [];
    confirmed.forEach((pl) => {
      if (!pl.pl_name || mediaMap[pl.pl_name]) return;
      axios
        .get(`${apiBaseUrl}/api/catalog/media/${encodeURIComponent(pl.pl_name)}`, { timeout: 8000 })
        .then((res) => {
          if (res.data?.media) {
            setMediaMap((prev) => ({ ...prev, [pl.pl_name]: res.data.media }));
          }
        })
        .catch(() => {
          // Non-fatal
        });
    });
  }, [jobDetail, apiBaseUrl]);

  const filteredRuns = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return jobs.filter((j) => {
      if (!q) return true;
      return (
        (j.kepid && String(j.kepid).includes(q)) ||
        j.target_key.toLowerCase().includes(q) ||
        (j.hostname && j.hostname.toLowerCase().includes(q)) ||
        j.job_id.toLowerCase().includes(q)
      );
    });
  }, [jobs, searchTerm]);

  const RUNS_PER_PAGE = 6;
  const totalRunPages = Math.max(1, Math.ceil(filteredRuns.length / RUNS_PER_PAGE));
  const safeRunsPage = Math.min(runsPage, totalRunPages);
  const paginatedRuns = useMemo(() => {
    const start = (safeRunsPage - 1) * RUNS_PER_PAGE;
    return filteredRuns.slice(start, start + RUNS_PER_PAGE);
  }, [filteredRuns, safeRunsPage]);

  useEffect(() => {
    setRunsPage(1);
  }, [searchTerm]);

  if (jobs.length === 0) {
    return (
      <div className="min-h-[calc(100vh-3.5rem)] flex items-center justify-center p-6">
        <div className="text-center max-w-md surface-panel p-8 space-y-4">
          <div className="w-12 h-12 rounded-xl bg-[var(--bg-raised)] border border-[var(--border-hairline)] flex items-center justify-center text-[var(--accent)] mx-auto">
            <Telescope className="w-6 h-6" strokeWidth={1.5} />
          </div>
          <h2 className="text-xl font-medium text-[var(--text-primary)]">
            No Saved Analyses Yet
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Run a star analysis in Search for Planets to inspect real light curves, vetting evidence, and NASA Archive matches here.
          </p>
          {onNavigateHome && (
            <button
              type="button"
              onClick={onNavigateHome}
              className="px-4 py-2.5 rounded-lg bg-[#0099FF] hover:bg-[#0EA5E9] text-white text-sm font-medium inline-flex items-center gap-2 transition-colors"
            >
              <span>Go to Search for Planets</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
    );
  }

  const res = jobDetail?.result;
  const assessKey = res?.vetting?.assessment || 'INCONCLUSIVE';
  const assessMeta = VETTING_DISPLAY[assessKey] || VETTING_DISPLAY.INCONCLUSIVE;
  const primaryMatch = res?.signal_matches?.[0];
  const confirmedPlanets = res?.archive?.confirmed_planets || [];
  const koiObjects = res?.archive?.koi_objects || [];
  const hasSeries = Boolean(
    res?.series?.folded_light_curve?.length ||
      res?.series?.bls_periodogram?.length ||
      res?.series?.detrended_light_curve?.length ||
      res?.series?.raw_light_curve?.length
  );
  const hasPlots = Boolean(res?.plots && Object.keys(res.plots).length > 0);

  return (
    <div className="min-h-[calc(100vh-3.5rem)] flex flex-col lg:flex-row">
      {/* Mobile Header */}
      <div className="lg:hidden sticky top-14 z-20 px-4 py-3 border-b border-white/15 bg-white/[0.03] backdrop-blur-xl flex items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-sm font-medium text-[var(--text-primary)] truncate">Target Analysis Explorer</h2>
          <p className="text-[11px] font-mono text-[var(--text-muted)]">{jobs.length} saved run(s)</p>
        </div>
        <button
          type="button"
          onClick={() => setIsDrawerOpen((o) => !o)}
          aria-label="Toggle analysis runs list"
          className="px-3 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/15 text-xs font-medium text-[var(--text-primary)] inline-flex items-center gap-1.5 shrink-0"
        >
          {isDrawerOpen ? <X className="w-3.5 h-3.5" /> : <Menu className="w-3.5 h-3.5" />}
          <span>{isDrawerOpen ? 'Close' : 'Runs'}</span>
        </button>
      </div>

      {/* Left Sidebar: All Individual Saved Analysis Runs */}
      <aside
        className={`${
          isDrawerOpen ? 'flex' : 'hidden'
        } lg:flex lg:fixed lg:top-14 lg:bottom-0 lg:left-0 lg:z-20 w-full lg:w-80 shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] backdrop-blur-xl p-5 space-y-4 overflow-y-auto`}
      >
        <div>
          <h2 className="text-base font-medium text-[var(--text-primary)]">Target Analysis Explorer</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Select any individual saved analysis run
          </p>
        </div>

        <div className="relative">
          <Search className="w-3.5 h-3.5 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Filter by KIC, star, or job ID..."
            aria-label="Filter saved runs"
            className="w-full pl-8 pr-3 py-2 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
          />
        </div>

        <div className="space-y-2 lg:flex-1 lg:overflow-y-auto lg:pr-1">
          {paginatedRuns.map((run) => {
            const isSel = run.job_id === activeJobId;
            const meta = run.assessment ? VETTING_DISPLAY[run.assessment] : null;
            return (
              <button
                key={run.job_id}
                type="button"
                onClick={() => {
                  onSelectJobId(run.job_id);
                  setIsDrawerOpen(false);
                }}
                className={`w-full text-left p-3 rounded-xl border transition-colors text-xs space-y-1 ${
                  isSel
                    ? 'bg-[var(--accent-muted)] border-[rgba(14,165,233,0.5)]'
                    : 'bg-[var(--bg-deep)] border-[var(--border-hairline)] hover:border-white/25'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-medium text-[var(--text-primary)]">
                    {run.kepid ? `KIC ${run.kepid}` : run.target_key}
                  </span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">
                    {run.status}
                  </span>
                </div>
                {run.hostname && <p className="text-[var(--text-secondary)]">{run.hostname}</p>}
                <p className="text-[11px] text-[var(--text-muted)]">
                  {meta ? meta.label : run.stage} · {new Date(run.created_at).toLocaleString()}
                </p>
              </button>
            );
          })}
          {filteredRuns.length === 0 && (
            <p className="text-xs text-[var(--text-muted)] py-3 text-center">
              No matching runs found.
            </p>
          )}
        </div>

        {totalRunPages > 1 && (
          <div className="pt-2 border-t border-white/10 flex items-center justify-between gap-2 text-[11px]">
            <button
              type="button"
              onClick={() => setRunsPage((p) => Math.max(1, p - 1))}
              disabled={safeRunsPage <= 1}
              className="px-2.5 py-1 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Previous
            </button>
            <span className="font-mono text-[var(--text-muted)] tabular-nums">
              {safeRunsPage} / {totalRunPages}
            </span>
            <button
              type="button"
              onClick={() => setRunsPage((p) => Math.min(totalRunPages, p + 1))}
              disabled={safeRunsPage >= totalRunPages}
              className="px-2.5 py-1 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Next
            </button>
          </div>
        )}
      </aside>

      {/* Main Analysis Run Content */}
      <div className="flex-1 lg:ml-80 p-3.5 sm:p-5 lg:p-8 overflow-y-auto space-y-4 sm:space-y-6 max-w-6xl w-full">
        {loadingDetail && (
          <div className="surface-panel p-8 flex items-center justify-center gap-3 text-sm text-[var(--text-secondary)]">
            <Loader2 className="w-5 h-5 animate-spin text-[var(--accent)]" />
            <span>Loading persisted analysis run...</span>
          </div>
        )}

        {detailError && (
          <div role="alert" className="p-4 rounded-xl bg-[rgba(239,68,68,0.1)] border border-[rgba(239,68,68,0.3)] text-sm text-[var(--status-false-positive)]">
            {detailError}
          </div>
        )}

        {!loadingDetail && jobDetail && jobDetail.status !== 'COMPLETED' && (
          <div className="surface-panel p-6 space-y-2">
            <p className="text-xs font-mono text-[var(--text-muted)]">Run ID: {jobDetail.job_id}</p>
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              {jobDetail.kepid ? `KIC ${jobDetail.kepid}` : jobDetail.target_key} — {jobDetail.status}
            </h3>
            <p className="text-sm text-[var(--text-secondary)]">
              Stage: {jobDetail.stage}
            </p>
            {jobDetail.error && (
              <p className="text-xs text-[var(--status-false-positive)]">Error: {jobDetail.error}</p>
            )}
          </div>
        )}

        {!loadingDetail && res && (
          <>
            {/* A. Target Overview */}
            <TiltedCard maxTilt={2} className="p-4 sm:p-6">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 sm:gap-4">
                <div className="min-w-0">
                  <p className="text-[11px] font-mono uppercase tracking-wider text-[var(--text-muted)]">
                    Target Analysis Explorer · Run {jobDetail.job_id.slice(0, 8)}
                  </p>
                  <h2 className="text-xl sm:text-2xl font-mono font-semibold text-[var(--text-primary)] mt-1 break-words">
                    {res.kepid ? `KIC ${res.kepid}` : res.target_label}
                    {res.hostname ? ` (${res.hostname})` : ''}
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)] mt-1 leading-relaxed">
                    Source: {res.provenance?.data_source || 'NASA MAST'}
                    {res.kepmag != null ? ` · Kp ${Number(res.kepmag).toFixed(2)}` : ''}
                    {' · '}Analyzed {new Date(jobDetail.created_at).toLocaleString()}
                  </p>
                </div>
                <div className={`w-full md:w-auto px-4 py-2.5 rounded-xl border ${assessMeta.bg} shrink-0`}>
                  <p className="text-[10px] font-mono uppercase opacity-80">ExoNeural Vetting</p>
                  <p className="text-sm font-semibold">{assessMeta.label}</p>
                  <p className="text-[10px] font-mono opacity-75">{assessMeta.technical}</p>
                </div>
              </div>
            </TiltedCard>

            {/* B. Real Light Curve & BLS Visualizations (Zero Synthetic Data) */}
            <TiltedCard maxTilt={2} className="p-4 sm:p-6">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)]">
                      Real Light Curve & Transit Visualizations
                    </h3>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Rendered directly from persisted NASA MAST flux measurements and BLS outputs
                    </p>
                  </div>
                  <span className="text-[11px] font-mono text-[var(--text-muted)]">
                    {res.detected_signals?.length || 1} detected signal(s)
                  </span>
                </div>

                {!hasSeries && !hasPlots ? (
                  <div className="p-5 sm:p-6 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)]">
                    Light-curve series and diagnostic plots are not available for this analysis run.
                  </div>
                ) : (
                  <>
                    <div className="flex overflow-x-auto no-scrollbar sm:flex-wrap gap-1.5 border-b border-white/10 pb-2">
                      {(
                        [
                          ['folded', 'Phase-Folded Light Curve'],
                          ['periodogram', 'BLS Periodogram'],
                          ['detrended', 'Detrended Light Curve'],
                          ['raw', 'Raw Light Curve'],
                          ['plots', 'Diagnostic PNGs'],
                        ] as [ChartTab, string][]
                      ).map(([key, label]) => (
                        <button
                          key={key}
                          type="button"
                          onClick={() => setActiveChart(key)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                            activeChart === key
                              ? 'bg-[var(--accent)] text-white'
                              : 'bg-[var(--bg-deep)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    {activeChart === 'folded' && (
                      <div className="h-56 sm:h-72 w-full bg-[var(--bg-deep)] rounded-xl p-2 sm:p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <ComposedChart data={res.series?.folded_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="phase" stroke="#94a3b8" fontSize={10} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={10} width={45} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Scatter dataKey="flux" fill="#64748b" name="Detrended Flux" />
                            <Line type="stepAfter" dataKey="model" stroke="#ef4444" dot={false} strokeWidth={2} name="BLS Box Model" />
                          </ComposedChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeChart === 'periodogram' && (
                      <div className="h-56 sm:h-72 w-full bg-[var(--bg-deep)] rounded-xl p-2 sm:p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={res.series?.bls_periodogram || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="period" stroke="#94a3b8" fontSize={10} />
                            <YAxis stroke="#94a3b8" fontSize={10} width={45} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="power" stroke="#0ea5e9" dot={false} strokeWidth={1.5} name="BLS Power" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeChart === 'detrended' && (
                      <div className="h-56 sm:h-72 w-full bg-[var(--bg-deep)] rounded-xl p-2 sm:p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={res.series?.detrended_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="time" stroke="#94a3b8" fontSize={10} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={10} width={45} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="flux" stroke="#10b981" dot={false} strokeWidth={1.2} name="Detrended Flux" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeChart === 'raw' && (
                      <div className="h-56 sm:h-72 w-full bg-[var(--bg-deep)] rounded-xl p-2 sm:p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={res.series?.raw_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="time" stroke="#94a3b8" fontSize={10} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={10} width={45} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="flux" stroke="#f59e0b" dot={false} strokeWidth={1.2} name="PDCSAP_FLUX" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeChart === 'plots' && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 sm:gap-4">
                        {Object.entries(res.plots || {}).map(([key, url]) => (
                          <div key={key} className="rounded-xl overflow-hidden border border-[var(--border-hairline)] bg-[var(--bg-deep)] p-2.5">
                            <p className="text-[11px] font-mono text-[var(--text-secondary)] mb-2 truncate">{key}</p>
                            <img src={`${apiBaseUrl}${url}`} alt={key} className="w-full h-auto rounded-lg" />
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            </TiltedCard>

            {/* C. Transit Detection Metrics */}
            <TiltedCard maxTilt={2} className="p-4 sm:p-6">
              <div className="space-y-3 sm:space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)]">
                    Transit Detection Metrics (Measured by ExoNeural)
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {res.detection?.detected_period_days != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">P</span>
                        <span>= {Number(res.detection.detected_period_days).toFixed(2)} d</span>
                      </span>
                    )}
                    {res.detection?.sde != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">SDE</span>
                        <span>= {Number(res.detection.sde).toFixed(1)}</span>
                      </span>
                    )}
                    {res.detection?.bls_snr != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">SNR</span>
                        <span>= {Number(res.detection.bls_snr).toFixed(1)}</span>
                      </span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 sm:gap-3 text-xs">
                  {[
                    { label: 'Orbital Period', value: fmt(res.detection?.detected_period_days, ' d', 6) },
                    { label: 'Transit Depth', value: fmt(res.detection?.measured_depth_ppm, ' ppm', 1) },
                    { label: 'Transit Duration', value: fmt(res.detection?.detected_duration_hours, ' hrs', 3) },
                    { label: 'Transit Epoch (BKJD)', value: fmt(res.detection?.detected_epoch_bkjd, '', 4) },
                    { label: 'BLS SDE', value: fmt(res.detection?.sde, '', 2) },
                    { label: 'BLS SNR', value: fmt(res.detection?.bls_snr, '', 2) },
                    { label: 'Observed Transits', value: fmt(res.detection?.observed_transits, '', 0) },
                    { label: 'In-Transit Cadences', value: fmt(res.detection?.in_transit_cadences, '', 0) },
                    { label: 'Duty Cycle', value: fmt(res.detection?.duty_cycle, '', 5) },
                    {
                      label: 'Odd/Even Diff',
                      value: res.diagnostics?.odd_even?.available
                        ? `${res.diagnostics.odd_even.event_odd_even_sigma} σ`
                        : 'Not available',
                    },
                  ].map((m) => (
                    <TiltedCard key={m.label} maxTilt={5} className="p-3 min-w-0">
                      <span className="block text-[11px] text-[var(--text-muted)] truncate">{m.label}</span>
                      <span className="text-xs sm:text-sm font-mono font-medium text-[var(--text-primary)] break-words">{m.value}</span>
                    </TiltedCard>
                  ))}
                </div>
              </div>
            </TiltedCard>

            {/* D. Vetting Results & E. NASA Archive Matching */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
              <TiltedCard maxTilt={3} className="p-4 sm:p-6 text-xs">
                <div className="space-y-3">
                  <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)] flex items-center gap-2">
                    <Activity className="w-4 h-4 text-[var(--accent)]" />
                    Vetting Diagnostics (Phase 5.2)
                  </h3>
                  <p className="text-[var(--text-secondary)] leading-relaxed">{res.vetting?.explanation}</p>
                  <div className="space-y-1.5 pt-1">
                    {(res.vetting?.supporting_evidence || []).map((s, i) => (
                      <p key={i} className="text-[var(--status-confirmed)] flex items-start gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{s}</span>
                      </p>
                    ))}
                    {(res.vetting?.contradicting_evidence || []).map((c, i) => (
                      <p key={i} className="text-[var(--status-false-positive)] flex items-start gap-1.5">
                        <XCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{c}</span>
                      </p>
                    ))}
                    {(res.vetting?.cautions || []).map((w, i) => (
                      <p key={i} className="text-[var(--status-candidate)] flex items-start gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{w}</span>
                      </p>
                    ))}
                  </div>
                  <div className="pt-2 border-t border-white/10 text-[var(--text-secondary)] space-y-1">
                    <p>
                      Secondary Eclipse:{' '}
                      <span className="font-mono text-[var(--text-primary)]">
                        {res.diagnostics?.secondary_eclipse?.available
                          ? `SNR ${res.diagnostics.secondary_eclipse.secondary_snr} (${res.vetting?.secondary_interpretation})`
                          : 'Not available'}
                      </span>
                    </p>
                    <p>
                      2D TPF Centroid:{' '}
                      <span className="font-mono text-[var(--text-primary)]">
                        {res.diagnostics?.tpf_2d?.available
                          ? `${res.diagnostics.tpf_2d.tpf_shift_px} ± ${res.diagnostics.tpf_2d.tpf_uncertainty_px} px (${res.diagnostics.tpf_2d.tpf_shift_sigma} σ)`
                          : `Not available (${res.diagnostics?.tpf_2d?.reason || 'No TPF'})`}
                      </span>
                    </p>
                  </div>
                </div>
              </TiltedCard>

              <TiltedCard maxTilt={3} className="p-4 sm:p-6 text-xs">
                <div className="space-y-3">
                  <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)] flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[var(--accent)]" />
                    NASA Exoplanet Archive Matching
                  </h3>
                  {primaryMatch ? (
                    <div className="space-y-2 lg:flex-1 lg:overflow-y-auto lg:pr-1">
                      <p className="font-mono text-sm text-[var(--text-primary)] break-words">{primaryMatch.outcome}</p>
                      <p className="text-[var(--text-secondary)] leading-relaxed">{primaryMatch.explanation}</p>
                      {primaryMatch.outcome === 'NO_KNOWN_MATCH' && (
                        <p className="p-2.5 rounded-lg bg-[rgba(14,165,233,0.08)] border border-[rgba(14,165,233,0.3)] text-[var(--accent-hover)]">
                          Unconfirmed Signal Candidate: No matching object found in the current archive search. Additional observations are required.
                        </p>
                      )}
                      {primaryMatch.matched_object_id && (
                        <p className="text-[var(--text-secondary)]">
                          Catalog Object: <span className="font-mono text-[var(--text-primary)]">{primaryMatch.matched_object_id}</span>
                          {' · '}Official Disposition:{' '}
                          <span className="font-medium text-[var(--text-primary)]">{primaryMatch.disposition_label}</span>
                        </p>
                      )}
                      <p className="text-[var(--text-secondary)]">
                        Period Diff: <span className="font-mono text-[var(--text-primary)]">{fmt(primaryMatch.period_diff_days, ' d', 6)}</span>
                        {' · '}Epoch Diff: <span className="font-mono text-[var(--text-primary)]">{fmt(primaryMatch.epoch_diff_days, ' d', 4)}</span>
                      </p>
                    </div>
                  ) : (
                    <p className="text-[var(--text-secondary)]">No archive matching record for this run.</p>
                  )}

                  {koiObjects.length > 0 && (
                    <div className="pt-2 border-t border-white/10 space-y-1.5">
                      <p className="font-medium text-[var(--text-primary)]">Cataloged KOIs ({koiObjects.length})</p>
                      {koiObjects.map((k) => (
                        <div key={k.kepoi_name} className="flex flex-wrap items-center justify-between gap-2 text-[var(--text-secondary)]">
                          <span className="font-mono">{k.kepoi_name} {k.kepler_name ? `(${k.kepler_name})` : ''}</span>
                          <span className="px-2 py-0.5 rounded bg-white/10 text-[var(--text-primary)]">{k.disposition_label}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </TiltedCard>
            </div>

            {/* F. Confirmed NASA Catalog Physical Parameters & Official Media (Only if confirmed planet exists) */}
            {confirmedPlanets.length > 0 && (
              <TiltedCard maxTilt={2} className="p-4 sm:p-6">
                <div className="space-y-4 sm:space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)] flex items-center gap-2">
                        <Globe className="w-4 h-4 text-[var(--status-confirmed)]" />
                        NASA Exoplanet Catalog — Confirmed Planet Data & Media
                      </h3>
                      <p className="text-xs text-[var(--text-secondary)]">
                        Physical properties from NASA Exoplanet Archive (pscomppars); visuals from NASA Science Exoplanet Catalog
                      </p>
                    </div>
                  </div>

                  {confirmedPlanets.map((pl) => {
                    const media = mediaMap[pl.pl_name];
                    const is3DOpen = open3DPlanet === pl.pl_name;
                    return (
                      <div key={pl.pl_name} className="p-3.5 sm:p-4 rounded-xl bg-white/[0.02] border border-white/10 space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h4 className="text-base sm:text-lg font-medium text-[var(--status-confirmed)]">{pl.pl_name}</h4>
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            {media?.catalogDetailUrl && (
                              <a
                                href={media.catalogDetailUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="px-2.5 py-1 rounded bg-white/10 hover:bg-white/15 text-[var(--text-primary)] inline-flex items-center gap-1"
                              >
                                <span>NASA Catalog Page</span>
                                <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                            {media?.threeDUrl && (
                              <a
                                href={media.threeDUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="px-2.5 py-1 rounded bg-[#0099FF]/20 hover:bg-[#0099FF]/30 text-[var(--accent-hover)] inline-flex items-center gap-1"
                              >
                                <span>Explore in NASA 3D</span>
                                <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                        </div>

                        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                          {/* NASA Official Image */}
                          <div className="space-y-2 lg:flex-1 lg:overflow-y-auto lg:pr-1">
                            {media?.imageUrl ? (
                              <>
                                <img
                                  src={media.imageUrl}
                                  alt={`${pl.pl_name} (${media.imageType || "Artist's Concept"})`}
                                  className="w-full h-40 sm:h-44 object-cover rounded-xl border border-white/10"
                                />
                                <p className="text-[11px] text-[var(--text-muted)]">
                                  {media.imageType || "Artist's Concept"} · {media.imageSource}
                                </p>
                              </>
                            ) : (
                              <div className="h-40 sm:h-44 rounded-xl border border-white/10 bg-black/25 flex items-center justify-center text-xs text-[var(--text-muted)] p-4 text-center">
                                Official NASA image not available for {pl.pl_name}
                              </div>
                            )}
                          </div>

                          {/* Physical Parameters (Strictly from pscomppars, never fabricated) */}
                          <div className="lg:col-span-2 grid grid-cols-2 sm:grid-cols-3 gap-2.5 sm:gap-3 text-xs">
                            {[
                              { label: 'Planet Radius', value: fmt(pl.pl_rade, ' R⊕', 2) },
                              { label: 'Planet Mass', value: fmt(pl.pl_bmasse, ' M⊕', 1) },
                              { label: 'Orbital Period', value: fmt(pl.pl_orbper, ' d', 4) },
                              { label: 'Equilibrium Temp.', value: fmt(pl.pl_eqt, ' K', 0) },
                              { label: 'System Distance', value: fmt(pl.sy_dist, ' pc', 1) },
                              { label: 'Discovery Year', value: fmt(pl.disc_year, '', 0) },
                            ].map((p) => (
                              <TiltedCard key={p.label} maxTilt={5} className="p-3 min-w-0">
                                <span className="block text-[11px] text-[var(--text-muted)] truncate">{p.label}</span>
                                <span className="text-xs sm:text-sm font-mono text-[var(--text-primary)]">{p.value}</span>
                              </TiltedCard>
                            ))}
                          </div>
                        </div>

                        {/* Lazy-Loaded Interactive NASA Eyes 3D Embed */}
                        {media?.threeDEmbedUrl && (
                          <div className="pt-2 border-t border-white/10 space-y-3">
                            <button
                              type="button"
                              onClick={() => setOpen3DPlanet(is3DOpen ? null : pl.pl_name)}
                              className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-xs font-medium text-[var(--text-primary)] inline-flex items-center gap-2"
                            >
                              <Box className="w-4 h-4 text-[var(--accent)]" />
                              <span>{is3DOpen ? 'Hide Interactive NASA Eyes 3D' : 'Open Interactive NASA Eyes 3D'}</span>
                            </button>
                            {is3DOpen && (
                              <div className="rounded-xl overflow-hidden border border-white/15 h-60 sm:h-80 bg-black">
                                <iframe
                                  src={media.threeDEmbedUrl}
                                  title={`NASA Eyes 3D — ${pl.pl_name}`}
                                  className="w-full h-full border-0"
                                  loading="lazy"
                                  allowFullScreen
                                />
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </TiltedCard>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default PlanetAnalysis;
