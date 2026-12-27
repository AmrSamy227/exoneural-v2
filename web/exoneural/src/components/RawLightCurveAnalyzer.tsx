import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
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
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Globe,
  History,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Telescope,
  Trash2,
  Upload,
  XCircle,
} from 'lucide-react';
import TiltedCard from './ui/TiltedCard';

interface RawLightCurveAnalyzerProps {
  apiBaseUrl: string;
  onJobsChanged?: () => void;
}

type ChartTab = 'folded' | 'periodogram' | 'detrended' | 'raw' | 'plots';

const QUICK_KICS = [
  { kepid: '11446443', label: 'KIC 11446443', hint: 'Kepler-1 b' },
  { kepid: '10666592', label: 'KIC 10666592', hint: 'Kepler-2 b' },
  { kepid: '6922244', label: 'KIC 6922244', hint: 'Kepler-8 b' },
  { kepid: '10419211', label: 'KIC 10419211', hint: 'K00742.01' },
  { kepid: '3554600', label: 'KIC 3554600', hint: 'K00803.01' },
];

const TAXONOMY_USER_META: Record<
  string,
  { simpleLabel: string; summary: string; color: string; bg: string }
> = {
  PLANETARY_TRANSIT_LIKE: {
    simpleLabel: 'Possible Planet Signal',
    summary:
      'The star shows regular, U-shaped dips in brightness that are consistent with a planet passing in front of it. This is a promising planet-like signal, not a confirmed discovery.',
    color: 'text-[var(--status-confirmed)]',
    bg: 'bg-[rgba(16,185,129,0.10)] border-[rgba(16,185,129,0.35)]',
  },
  POSSIBLE_ECLIPSING_BINARY: {
    simpleLabel: 'Possible Binary Star',
    summary:
      'The detected dips are more likely caused by two stars eclipsing each other (an eclipsing binary) rather than a planet.',
    color: 'text-[var(--status-false-positive)]',
    bg: 'bg-[rgba(239,68,68,0.10)] border-[rgba(239,68,68,0.35)]',
  },
  POSSIBLE_BACKGROUND_ECLIPSING_BINARY: {
    simpleLabel: 'Likely Background Star',
    summary:
      'The detected signal is more likely caused by another eclipsing star behind or near the target, rather than a planet orbiting the target star.',
    color: 'text-[var(--status-false-positive)]',
    bg: 'bg-[rgba(239,68,68,0.10)] border-[rgba(239,68,68,0.35)]',
  },
  POSSIBLE_OFF_TARGET_CONTAMINANT: {
    simpleLabel: 'Nearby Contaminating Star',
    summary:
      'Brightness changes appear to come from a nearby star rather than the target star itself.',
    color: 'text-[var(--status-candidate)]',
    bg: 'bg-[rgba(245,158,11,0.10)] border-[rgba(245,158,11,0.35)]',
  },
  POSSIBLE_INSTRUMENTAL_ARTIFACT: {
    simpleLabel: 'Possible Instrumental Issue',
    summary:
      'The repeating signal is weak or inconsistent across transits, pointing to instrument noise or stellar variability rather than a planet.',
    color: 'text-[var(--status-candidate)]',
    bg: 'bg-[rgba(245,158,11,0.10)] border-[rgba(245,158,11,0.35)]',
  },
  INCONCLUSIVE: {
    simpleLabel: 'Not Enough Evidence',
    summary:
      'The available observations show mixed or incomplete clues. More data is needed to classify this signal.',
    color: 'text-[var(--text-secondary)]',
    bg: 'bg-white/[0.04] border-white/15',
  },
};

function simplifyStageText(stage: string | null): string {
  if (!stage) return 'Preparing your results...';
  const s = stage.toLowerCase();
  if (s.includes('queued') || s.includes('acquiring') || s.includes('uploading')) {
    return 'Finding star observations...';
  }
  if (s.includes('loading') || s.includes('preprocessing')) {
    return 'Preparing brightness data...';
  }
  if (s.includes('box least squares') || s.includes('bls')) {
    return 'Searching for repeating signals...';
  }
  if (s.includes('vetting') || s.includes('comparing') || s.includes('archive')) {
    return 'Checking the detected signals...';
  }
  if (s.includes('plot') || s.includes('completed')) {
    return 'Preparing your results...';
  }
  return stage;
}

function formatErrorMessage(raw: string, apiBaseUrl: string): { title: string; detail: string } {
  if (!apiBaseUrl) {
    return {
      title: 'Backend Not Configured',
      detail: 'VITE_API_BASE_URL is not set. Configure the backend API URL in your deployment environment.',
    };
  }
  const lower = raw.toLowerCase();
  if (lower.includes('network error') || lower.includes('econnrefused') || lower.includes('cannot reach')) {
    return {
      title: 'Backend Service Unavailable',
      detail: `Cannot reach ExoNeural API at ${apiBaseUrl}. The server may be waking up or temporarily unreachable — please retry in a few seconds.`,
    };
  }
  if (lower.includes('timeout') || lower.includes('econnaborted')) {
    return {
      title: 'Request Timed Out',
      detail: 'The request took too long. Uncached NASA observations can take several minutes; retry to check progress.',
    };
  }
  if (lower.includes('no kepler _llc.fits') || lower.includes('not found')) {
    return {
      title: 'Star Observations Not Found',
      detail: raw,
    };
  }
  return { title: 'Analysis Failed', detail: raw };
}

function fmtVal(val: any, suffix = '', digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'Unavailable';
  const n = Number(val);
  return `${Number.isInteger(n) && digits === 0 ? n : n.toFixed(digits)}${suffix}`;
}

const RawLightCurveAnalyzer: React.FC<RawLightCurveAnalyzerProps> = ({ apiBaseUrl, onJobsChanged }) => {
  const [kepidInput, setKepidInput] = useState('11446443');
  const [inputError, setInputError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobStatus, setJobStatus] = useState<string | null>(null);
  const [jobStage, setJobStage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [activeTab, setActiveTab] = useState<ChartTab>('folded');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [lastMode, setLastMode] = useState<'kic' | 'fits'>('kic');
  const [history, setHistory] = useState<any[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const fetchHistory = async () => {
    setHistoryLoading(true);
    try {
      const res = await axios.get(`${apiBaseUrl}/api/lightcurve/jobs`, { timeout: 8000 });
      if (Array.isArray(res.data?.jobs)) {
        setHistory(res.data.jobs);
      }
    } catch {
      // Non-fatal if backend is temporarily unreachable
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
    return () => stopPolling();
  }, [apiBaseUrl]);

  const stopPolling = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  const handleOpenHistoryJob = async (id: string) => {
    stopPolling();
    setErrorMsg(null);
    setShowAdvanced(false);
    try {
      const res = await axios.get(`${apiBaseUrl}/api/lightcurve/jobs/${id}`, { timeout: 10000 });
      const job = res.data?.job;
      if (!job) return;
      setJobId(job.job_id);
      setJobStatus(job.status);
      setJobStage(job.stage);
      if (job.kepid) setKepidInput(String(job.kepid));
      if (job.status === 'COMPLETED') {
        setResult(job.result || null);
      } else if (job.status === 'FAILED') {
        setResult(null);
        setErrorMsg(job.error || 'This saved analysis failed.');
      } else {
        setResult(null);
        startPolling(job.job_id);
      }
    } catch (err: any) {
      setErrorMsg(err.response?.data?.error || err.message || 'Could not load saved analysis.');
    }
  };

  const handleDeleteHistoryJob = async (id: string) => {
    try {
      await axios.delete(`${apiBaseUrl}/api/lightcurve/jobs/${id}`, { timeout: 8000 });
      setHistory((prev) => prev.filter((item) => item.job_id !== id));
      setConfirmDeleteId(null);
      if (jobId === id) {
        setJobId(null);
        setJobStatus(null);
        setResult(null);
      }
      onJobsChanged?.();
    } catch (err: any) {
      setErrorMsg(err.response?.data?.error || err.message || 'Could not delete saved analysis.');
    }
  };

  const startPolling = (id: string) => {
    stopPolling();
    const poll = async () => {
      try {
        const res = await axios.get(`${apiBaseUrl}/api/lightcurve/jobs/${id}`, { timeout: 10000 });
        const job = res.data?.job;
        if (!job) return;
        setJobStatus(job.status);
        setJobStage(job.stage);

        if (job.status === 'COMPLETED') {
          setResult(job.result || null);
          stopPolling();
          fetchHistory();
          onJobsChanged?.();
        } else if (job.status === 'FAILED') {
          setErrorMsg(job.error || 'Analysis failed.');
          stopPolling();
          fetchHistory();
          onJobsChanged?.();
        }
      } catch (err: any) {
        setJobStatus('FAILED');
        setErrorMsg(err.response?.data?.error || err.message || 'Failed to check analysis status.');
        stopPolling();
      }
    };
    poll();
    pollTimerRef.current = window.setInterval(poll, 2000);
  };

  const submitKicAnalysis = async () => {
    const trimmed = kepidInput.trim();
    if (!/^\d+$/.test(trimmed)) {
      setInputError('Enter a valid numeric Star ID (digits only, e.g., 11446443).');
      return;
    }
    const cleaned = parseInt(trimmed, 10);
    if (cleaned <= 0 || cleaned > 999999999) {
      setInputError('Star ID must be between 1 and 999,999,999.');
      return;
    }

    setInputError(null);
    setErrorMsg(null);
    setResult(null);
    setShowAdvanced(false);
    setLastMode('kic');
    setJobStatus('PENDING');
    setJobStage('Finding star observations...');

    try {
      const res = await axios.post(
        `${apiBaseUrl}/api/lightcurve/analyze`,
        { kepid: cleaned },
        { timeout: 15000 }
      );
      const id = res.data?.job_id;
      setJobId(id);
      setJobStatus(res.data?.status || 'PENDING');
      setJobStage(res.data?.stage || 'Finding star observations...');
      if (id) startPolling(id);
    } catch (err: any) {
      setJobStatus('FAILED');
      setErrorMsg(err.response?.data?.error || err.message || 'Failed to start analysis.');
    }
  };

  const handleAnalyzeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isRunning) return;
    submitKicAnalysis();
  };

  const handleFitsUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || isRunning) return;

    if (!file.name.endsWith('.fits') && !file.name.endsWith('.fits.gz')) {
      setInputError('Please upload a Kepler .fits or .fits.gz file.');
      return;
    }

    setInputError(null);
    setErrorMsg(null);
    setResult(null);
    setShowAdvanced(false);
    setLastMode('fits');
    setJobStatus('PENDING');
    setJobStage('Finding star observations...');

    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await axios.post(`${apiBaseUrl}/api/lightcurve/analyze`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 30000,
      });
      const id = res.data?.job_id;
      setJobId(id);
      setJobStatus(res.data?.status || 'PENDING');
      setJobStage(res.data?.stage || 'Preparing brightness data...');
      if (id) startPolling(id);
    } catch (err: any) {
      setJobStatus('FAILED');
      setErrorMsg(err.response?.data?.error || err.message || 'Upload failed.');
    }
  };

  const isRunning = jobStatus === 'PENDING' || jobStatus === 'RUNNING';
  const assessmentKey = result?.vetting?.assessment || 'INCONCLUSIVE';
  const taxonomy = TAXONOMY_USER_META[assessmentKey] || TAXONOMY_USER_META.INCONCLUSIVE;
  const formattedErr = errorMsg ? formatErrorMessage(errorMsg, apiBaseUrl) : null;

  const archive = result?.archive;
  const confirmedPlanets: any[] = archive?.confirmed_planets || [];
  const koiObjects: any[] = archive?.koi_objects || [];
  const signalMatches: any[] = result?.signal_matches || [];
  const primaryMatch = signalMatches[0];
  const detectedSignals: any[] = result?.detected_signals || (result?.detection ? [{ signal_id: 'BLS-1', ...result.detection }] : []);

  return (
    <TiltedCard as="section" maxTilt={1.5} aria-label="Discover Exoplanets" className="p-4 sm:p-7">
      {/* Main Screen Header */}
      <div className="pb-5 mb-6 border-b border-white/10 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Telescope className="w-5 h-5 text-[var(--accent)]" />
            <h3 className="text-xl sm:text-2xl font-medium text-[var(--text-primary)]">
              Discover Exoplanets
            </h3>
          </div>
          <p className="text-xs sm:text-sm text-[var(--text-secondary)] mt-1">
            Explore distant stars and search for signs of planets orbiting them.
          </p>
        </div>
        <span className="text-[11px] font-mono text-[var(--text-muted)] shrink-0">
          NASA Kepler Archive · Live Search
        </span>
      </div>

      {/* Star Selection & Upload */}
      <form onSubmit={handleAnalyzeSubmit} className="space-y-3 mb-6">
        <label htmlFor="star-id-input" className="block text-xs font-medium text-[var(--text-secondary)]">
          Enter a Star ID
        </label>
        <div className="flex flex-col md:flex-row gap-3">
          <div className="flex-1 flex flex-col sm:flex-row gap-2">
            <input
              id="star-id-input"
              type="text"
              inputMode="numeric"
              value={kepidInput}
              onChange={(e) => {
                setKepidInput(e.target.value);
                if (inputError) setInputError(null);
              }}
              placeholder="Enter a Star ID (e.g. 11446443)"
              aria-label="Enter a Star ID"
              className="flex-1 px-3.5 py-2.5 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] text-sm font-mono text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={isRunning}
              className="px-5 py-2.5 rounded-lg bg-[#0099FF] hover:bg-[#0EA5E9] disabled:opacity-50 text-white text-sm font-medium flex items-center justify-center gap-2 transition-colors shrink-0"
            >
              {isRunning ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
              <span>{isRunning ? 'Analyzing...' : 'Analyze Star'}</span>
            </button>
          </div>

          <label
            className={`px-4 py-2.5 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] hover:border-white/25 text-xs sm:text-sm text-[var(--text-secondary)] flex items-center justify-center gap-2 transition-colors shrink-0 ${
              isRunning ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'
            }`}
          >
            <Upload className="w-4 h-4 text-[var(--accent)]" />
            <span>Upload Kepler Data</span>
            <input
              type="file"
              accept=".fits,.fits.gz"
              onChange={handleFitsUpload}
              disabled={isRunning}
              className="hidden"
            />
          </label>
        </div>

        {inputError && (
          <p role="alert" className="text-xs text-[var(--status-false-positive)]">
            {inputError}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-[11px] text-[var(--text-muted)] mr-1">Try a star:</span>
          {QUICK_KICS.map((q) => (
            <button
              key={q.kepid}
              type="button"
              disabled={isRunning}
              onClick={() => {
                setKepidInput(q.kepid);
                setInputError(null);
              }}
              className={`px-2.5 py-1 rounded-md text-[11px] font-mono border transition-colors ${
                kepidInput === q.kepid
                  ? 'bg-[var(--accent-muted)] border-[rgba(14,165,233,0.4)] text-[var(--text-primary)]'
                  : 'bg-[var(--bg-deep)] border-[var(--border-hairline)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              }`}
            >
              {q.label} <span className="text-[var(--text-muted)]">({q.hint})</span>
            </button>
          ))}
        </div>
      </form>

      {/* How It Works (Initial State) */}
      {!jobStatus && !result && !formattedErr && (
        <div className="rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] p-5">
          <p className="text-xs font-medium text-[var(--text-primary)] mb-3">How it works</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div>
              <p className="font-medium text-[var(--text-primary)] mb-1">1. Collect star observations</p>
              <p className="text-[var(--text-secondary)] leading-relaxed">
                Fetch real brightness measurements recorded by NASA&apos;s Kepler space telescope.
              </p>
            </div>
            <div>
              <p className="font-medium text-[var(--text-primary)] mb-1">2. Search for possible planet signals</p>
              <p className="text-[var(--text-secondary)] leading-relaxed">
                Clean the star&apos;s light curve and scan for repeating dips that could come from an orbiting planet.
              </p>
            </div>
            <div>
              <p className="font-medium text-[var(--text-primary)] mb-1">3. Check and analyze the results</p>
              <p className="text-[var(--text-secondary)] leading-relaxed">
                Verify whether the signal behaves like a planet and compare it with NASA&apos;s planet database.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Simplified Loading State */}
      {jobStatus && isRunning && (
        <div
          aria-live="polite"
          className="mb-5 p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
        >
          <div className="flex items-center gap-2.5">
            <Loader2 className="w-4 h-4 text-[var(--accent)] animate-spin shrink-0" />
            <div>
              <p className="font-medium text-[var(--text-primary)]">{simplifyStageText(jobStage)}</p>
              <p className="text-[11px] text-[var(--text-muted)] mt-0.5 flex items-center gap-1">
                <Clock className="w-3 h-3" /> New stars from NASA MAST may take a few minutes to download.
              </p>
            </div>
          </div>
          {jobId && <span className="font-mono text-[11px] text-[var(--text-muted)] shrink-0">ID {jobId.slice(0, 8)}</span>}
        </div>
      )}

      {/* Error State */}
      {formattedErr && (
        <div
          role="alert"
          className="mb-5 p-4 rounded-xl bg-[rgba(239,68,68,0.08)] border border-[rgba(239,68,68,0.3)] flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="text-xs space-y-1">
            <p className="font-medium text-[var(--status-false-positive)] flex items-center gap-1.5">
              <XCircle className="w-4 h-4 shrink-0" /> {formattedErr.title}
            </p>
            <p className="text-[var(--text-secondary)]">{formattedErr.detail}</p>
          </div>
          {lastMode === 'kic' && (
            <button
              type="button"
              onClick={submitKicAnalysis}
              disabled={isRunning}
              className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-xs font-medium text-[var(--text-primary)] flex items-center gap-1.5 shrink-0"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      {/* Results View */}
      <AnimatePresence>
        {result && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25 }}
            className="space-y-6"
          >
            {/* A. Star Overview */}
            <div className="p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-mono uppercase tracking-wider text-[var(--text-muted)]">
                  Star Analysis · Completed
                </p>
                <h4 className="text-xl sm:text-2xl font-mono font-semibold text-[var(--text-primary)] mt-0.5">
                  {result.kepid ? `KIC ${result.kepid}` : result.target_label}
                  {result.hostname ? ` (${result.hostname})` : ''}
                </h4>
                <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                  Kepler mission · {result.provenance?.data_source || 'NASA data'}
                  {result.kepmag != null ? ` · Magnitude ${Number(result.kepmag).toFixed(2)}` : ''}
                </p>
              </div>
              <div className="text-left sm:text-right text-xs text-[var(--text-muted)] shrink-0">
                <p>Analyzed in {result.runtime_s}s</p>
                {archive?.retrieved_at && (
                  <p className="text-[11px]">Archive checked {new Date(archive.retrieved_at).toLocaleTimeString()}</p>
                )}
              </div>
            </div>

            {/* B. What Did We Find? (Signal Assessment) */}
            <div className={`p-5 rounded-xl border ${taxonomy.bg} space-y-2.5`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-medium uppercase tracking-wider text-[var(--text-secondary)]">
                  What did we find?
                </p>
                <span className={`text-sm sm:text-base font-semibold ${taxonomy.color}`}>
                  {taxonomy.simpleLabel}
                </span>
              </div>
              <p className="text-xs sm:text-sm text-[var(--text-secondary)] leading-relaxed">
                {taxonomy.summary}
              </p>
              <p className="text-[11px] text-[var(--text-muted)] pt-1">
                This is a scientific assessment from ExoNeural&apos;s signal verification, not a confirmed discovery.
              </p>
            </div>

            {/* C. Signals Detected in This Analysis */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h5 className="text-sm font-medium text-[var(--text-primary)]">
                  Signals Detected in This Analysis
                </h5>
                <span className="text-[11px] text-[var(--text-muted)]">Measured from light-curve data</span>
              </div>

              {detectedSignals.map((sig, idx) => (
                <div key={sig.signal_id || idx} className="space-y-3">
                  <div className="flex flex-wrap gap-2">
                    {sig.detected_period_days != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">P</span>
                        <span>= {Number(sig.detected_period_days).toFixed(2)} d</span>
                      </span>
                    )}
                    {sig.sde != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">SDE</span>
                        <span>= {Number(sig.sde).toFixed(1)}</span>
                      </span>
                    )}
                    {sig.bls_snr != null && (
                      <span className="telemetry-badge">
                        <span className="text-[var(--text-muted)]">SNR</span>
                        <span>= {Number(sig.bls_snr).toFixed(1)}</span>
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3.5 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)]">
                    <span className="block text-[11px] text-[var(--text-muted)]">Time Between Transits</span>
                    <span className="text-base font-mono font-medium text-[var(--text-primary)]">
                      {fmtVal(sig.detected_period_days, ' days', 4)}
                    </span>
                  </div>
                  <div className="p-3.5 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)]">
                    <span className="block text-[11px] text-[var(--text-muted)]">Drop in Star Brightness</span>
                    <span className="text-base font-mono font-medium text-[var(--text-primary)]">
                      {fmtVal(sig.measured_depth_ppm, ' ppm', 1)}
                    </span>
                  </div>
                  <div className="p-3.5 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)]">
                    <span className="block text-[11px] text-[var(--text-muted)]">Signal Strength</span>
                    <span className="text-base font-mono font-medium text-[var(--text-primary)]">
                      {fmtVal(sig.bls_snr, '', 1)}
                    </span>
                  </div>
                  <div className="p-3.5 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)]">
                    <span className="block text-[11px] text-[var(--text-muted)]">Observed Transits</span>
                    <span className="text-base font-mono font-medium text-[var(--text-primary)]">
                      {fmtVal(sig.observed_transits, '', 0)}
                    </span>
                  </div>
                </div>
                </div>
              ))}
            </div>

            {/* D. Comparison With Known Discoveries */}
            <div className="p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] space-y-2.5">
              <div className="flex items-center justify-between">
                <h5 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-[var(--accent)]" />
                  Comparison With Known Discoveries
                </h5>
                {archive?.archive_status === 'unavailable' && (
                  <span className="text-[11px] text-[var(--status-candidate)]">NASA Planet Database Unavailable</span>
                )}
              </div>

              {archive?.archive_status === 'unavailable' ? (
                <p className="text-xs text-[var(--text-secondary)]">
                  The NASA Planet Database could not be reached. Signal detection results above are still valid, but catalog comparison is unavailable.
                </p>
              ) : archive?.archive_status === 'skipped_no_kepid' ? (
                <p className="text-xs text-[var(--text-secondary)]">
                  This uploaded FITS file did not include a valid Kepler Star ID, so NASA Planet Database comparison was skipped.
                </p>
              ) : primaryMatch ? (
                <div className="space-y-2 text-xs">
                  {primaryMatch.outcome === 'NO_KNOWN_MATCH' ? (
                    <div className="p-3 rounded-lg bg-[rgba(14,165,233,0.08)] border border-[rgba(14,165,233,0.3)] space-y-1">
                      <p className="font-medium text-[var(--accent-hover)]">New Transit Signal Candidate</p>
                      <p className="text-[var(--text-secondary)]">
                        This signal was detected in the available light-curve data but was not matched to a known object in the archive. Additional observations and independent validation are required.
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-1">
                      <p className="text-sm font-medium text-[var(--text-primary)]">
                        {primaryMatch.user_summary}
                      </p>
                      {primaryMatch.matched_object_id && (
                        <p className="text-[var(--text-secondary)]">
                          Matched Catalog Entry:{' '}
                          <span className="font-mono text-[var(--text-primary)]">
                            {primaryMatch.matched_object_id}
                            {primaryMatch.matched_kepler_name ? ` (${primaryMatch.matched_kepler_name})` : ''}
                          </span>{' '}
                          · Official Classification:{' '}
                          <span className="font-medium text-[var(--text-primary)]">
                            {primaryMatch.disposition_label}
                          </span>
                        </p>
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-xs text-[var(--text-secondary)]">
                  No catalog comparison was performed for this upload.
                </p>
              )}
            </div>

            {/* E. Known Planets & Previously Reported Signals (NASA Planet Database) */}
            {archive && archive.archive_status !== 'unavailable' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Known Planets (pscomppars) */}
                <div className="p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h5 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-1.5">
                      <Globe className="w-4 h-4 text-[var(--status-confirmed)]" />
                      Known Planets
                    </h5>
                    <span className="text-[10px] text-[var(--text-muted)]">NASA Planet Database</span>
                  </div>
                  {confirmedPlanets.length === 0 ? (
                    <p className="text-xs text-[var(--text-secondary)]">
                      No confirmed planets are currently listed for this star in the NASA archive.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {confirmedPlanets.map((pl) => (
                        <div key={pl.pl_name} className="p-3 rounded-lg bg-white/[0.03] border border-white/10 text-xs space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-[var(--status-confirmed)]">{pl.pl_name}</span>
                            {pl.disc_year && <span className="text-[11px] text-[var(--text-muted)]">Discovered {pl.disc_year}</span>}
                          </div>
                          <p className="text-[var(--text-secondary)]">
                            Period: <span className="font-mono text-[var(--text-primary)]">{fmtVal(pl.pl_orbper, ' d', 3)}</span>
                            {' · '}Radius: <span className="font-mono text-[var(--text-primary)]">{fmtVal(pl.pl_rade, ' R⊕', 2)}</span>
                          </p>
                          <p className="text-[var(--text-secondary)]">
                            Mass: <span className="font-mono text-[var(--text-primary)]">{fmtVal(pl.pl_bmasse, ' M⊕', 1)}</span>
                            {' · '}Temp: <span className="font-mono text-[var(--text-primary)]">{fmtVal(pl.pl_eqt, ' K', 0)}</span>
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Previously Reported Signals (cumulative KOIs) */}
                <div className="p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h5 className="text-sm font-medium text-[var(--text-primary)]">
                      Previously Reported Signals
                    </h5>
                    <span className="text-[10px] text-[var(--text-muted)]">Previously cataloged</span>
                  </div>
                  {koiObjects.length === 0 ? (
                    <p className="text-xs text-[var(--text-secondary)]">
                      No previously reported Kepler signals are listed for this star.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {koiObjects.map((k) => (
                        <div key={k.kepoi_name} className="p-3 rounded-lg bg-white/[0.03] border border-white/10 text-xs flex items-center justify-between gap-2">
                          <div>
                            <p className="font-mono font-medium text-[var(--text-primary)]">
                              {k.kepoi_name} {k.kepler_name ? `(${k.kepler_name})` : ''}
                            </p>
                            <p className="text-[var(--text-secondary)]">
                              Period: {fmtVal(k.koi_period, ' d', 3)} · Depth: {fmtVal(k.koi_depth, ' ppm', 0)}
                            </p>
                          </div>
                          <span className="px-2 py-0.5 rounded text-[11px] bg-white/10 text-[var(--text-primary)] shrink-0">
                            {k.disposition_label}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* F. Signal Verification (Why this result?) */}
            <div className="p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)] space-y-2 text-xs">
              <p className="font-medium text-[var(--text-primary)]">Signal Verification — Why this result?</p>
              {(result.vetting?.supporting_evidence || []).map((s: string, i: number) => (
                <p key={i} className="text-[var(--status-confirmed)] flex items-start gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{s}</span>
                </p>
              ))}
              {(result.vetting?.contradicting_evidence || []).map((c: string, i: number) => (
                <p key={i} className="text-[var(--status-false-positive)] flex items-start gap-1.5">
                  <XCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{c}</span>
                </p>
              ))}
              {(result.vetting?.cautions || []).map((w: string, i: number) => (
                <p key={i} className="text-[var(--status-candidate)] flex items-start gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> <span>{w}</span>
                </p>
              ))}
            </div>

            {/* G. Collapsible Advanced Details */}
            <div className="border-t border-white/10 pt-4">
              <button
                type="button"
                onClick={() => setShowAdvanced((v) => !v)}
                aria-expanded={showAdvanced}
                className="px-4 py-2 rounded-lg bg-[var(--bg-deep)] border border-[var(--border-hairline)] hover:border-white/25 text-xs font-medium text-[var(--text-primary)] inline-flex items-center gap-2 transition-colors"
              >
                <span>{showAdvanced ? 'Hide Detailed Analysis' : 'View Detailed Analysis'}</span>
                {showAdvanced ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>

              {showAdvanced && (
                <div className="mt-5 space-y-5">
                  {/* Technical Taxonomy & Metrics */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs p-4 rounded-xl bg-[var(--bg-deep)] border border-[var(--border-hairline)]">
                    <div className="space-y-1.5">
                      <p className="font-medium text-[var(--text-primary)]">Technical Detection Telemetry</p>
                      <p className="text-[var(--text-secondary)]">
                        Vetting Taxonomy: <span className="font-mono text-[var(--text-primary)]">{assessmentKey}</span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        BLS Period / Duration: <span className="font-mono text-[var(--text-primary)]">
                          {fmtVal(result.detection?.detected_period_days, ' d', 6)} / {fmtVal(result.detection?.detected_duration_hours, ' h', 2)}
                        </span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        BLS SDE / SNR: <span className="font-mono text-[var(--text-primary)]">
                          {fmtVal(result.detection?.sde, '', 2)} / {fmtVal(result.detection?.bls_snr, '', 2)}
                        </span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        Clean Cadences / Baseline: <span className="font-mono text-[var(--text-primary)]">
                          {result.diagnostics?.preprocessing?.n_clean_cadences ?? 'Unavailable'} / {fmtVal(result.diagnostics?.preprocessing?.baseline_days, ' d', 2)}
                        </span>
                      </p>
                    </div>

                    <div className="space-y-1.5">
                      <p className="font-medium text-[var(--text-primary)]">Physical Vetting & Pixel Diagnostics</p>
                      <p className="text-[var(--text-secondary)]">
                        Event-Level Odd/Even: <span className="font-mono text-[var(--text-primary)]">
                          {result.diagnostics?.odd_even?.available
                            ? `${result.diagnostics.odd_even.event_odd_even_sigma} σ (±${result.diagnostics.odd_even.event_uncertainty_ppm} ppm)`
                            : 'Unavailable'}
                        </span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        Secondary Eclipse: <span className="font-mono text-[var(--text-primary)]">
                          {result.diagnostics?.secondary_eclipse?.available
                            ? `SNR ${result.diagnostics.secondary_eclipse.secondary_snr} (${result.vetting?.secondary_interpretation})`
                            : 'Unavailable'}
                        </span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        Transit Shape: <span className="font-mono text-[var(--text-primary)]">
                          {result.diagnostics?.transit_shape?.shape_class || 'Unavailable'} (V={result.diagnostics?.transit_shape?.v_shape_ratio ?? 'Unavailable'})
                        </span>
                      </p>
                      <p className="text-[var(--text-secondary)]">
                        2D TPF Centroid: <span className="font-mono text-[var(--text-primary)]">
                          {result.diagnostics?.tpf_2d?.available
                            ? `${result.diagnostics.tpf_2d.tpf_shift_px} ± ${result.diagnostics.tpf_2d.tpf_uncertainty_px} px (${result.diagnostics.tpf_2d.tpf_shift_sigma} σ)`
                            : `Unavailable (${result.diagnostics?.tpf_2d?.reason || 'No TPF'})`}
                        </span>
                      </p>
                    </div>
                  </div>

                  {/* Scientific Charts */}
                  <div className="space-y-3">
                    <div className="flex flex-wrap gap-1.5 border-b border-white/10 pb-2">
                      {(
                        [
                          ['folded', 'Repeating Signal Pattern'],
                          ['periodogram', 'Signal Search Results'],
                          ['detrended', 'Cleaned Star Brightness'],
                          ['raw', 'Raw PDCSAP_FLUX'],
                          ['plots', 'Analysis Diagnostics'],
                        ] as [ChartTab, string][]
                      ).map(([key, label]) => (
                        <button
                          key={key}
                          type="button"
                          onClick={() => setActiveTab(key)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                            activeTab === key
                              ? 'bg-[var(--accent)] text-white'
                              : 'bg-[var(--bg-deep)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    {activeTab === 'folded' && (
                      <div className="h-72 w-full bg-[var(--bg-deep)] rounded-xl p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <ComposedChart data={result.series?.folded_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="phase" stroke="#94a3b8" fontSize={11} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Scatter dataKey="flux" fill="#64748b" name="Cleaned Flux" />
                            <Line type="stepAfter" dataKey="model" stroke="#ef4444" dot={false} strokeWidth={2} name="BLS Box Model" />
                          </ComposedChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeTab === 'periodogram' && (
                      <div className="h-72 w-full bg-[var(--bg-deep)] rounded-xl p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={result.series?.bls_periodogram || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="period" stroke="#94a3b8" fontSize={11} />
                            <YAxis stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="power" stroke="#0ea5e9" dot={false} strokeWidth={1.5} name="BLS Power" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeTab === 'detrended' && (
                      <div className="h-72 w-full bg-[var(--bg-deep)] rounded-xl p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={result.series?.detrended_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="flux" stroke="#10b981" dot={false} strokeWidth={1.2} name="Cleaned Flux" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeTab === 'raw' && (
                      <div className="h-72 w-full bg-[var(--bg-deep)] rounded-xl p-3 border border-[var(--border-hairline)]">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={result.series?.raw_light_curve || []}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                            <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} />
                            <YAxis domain={['auto', 'auto']} stroke="#94a3b8" fontSize={11} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1324', borderColor: '#1e293b', fontSize: 11 }} />
                            <Line type="monotone" dataKey="flux" stroke="#f59e0b" dot={false} strokeWidth={1.2} name="PDCSAP_FLUX" />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {activeTab === 'plots' && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {Object.entries(result.plots || {}).map(([key, url]) => (
                          <div key={key} className="rounded-xl overflow-hidden border border-[var(--border-hairline)] bg-[var(--bg-deep)] p-2.5">
                            <p className="text-[11px] font-mono text-[var(--text-secondary)] mb-2">{key}</p>
                            <img src={`${apiBaseUrl}${url}`} alt={key} className="w-full h-auto rounded-lg" />
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Analysis History */}
      <div className="mt-8 pt-6 border-t border-white/10">
        <div className="flex items-center justify-between gap-2 mb-3">
          <h4 className="text-sm font-medium text-[var(--text-primary)] flex items-center gap-2">
            <History className="w-4 h-4 text-[var(--accent)]" />
            Analysis History
          </h4>
          <button
            type="button"
            onClick={fetchHistory}
            disabled={historyLoading}
            className="text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${historyLoading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>

        {history.length === 0 ? (
          <p className="text-xs text-[var(--text-muted)] py-3">
            No saved analyses yet. Run a star analysis or upload a FITS file to save it here.
          </p>
        ) : (
          <div className="space-y-2">
            {history.map((item) => {
              const simpleAssess = item.assessment
                ? (TAXONOMY_USER_META[item.assessment]?.simpleLabel || item.assessment)
                : item.status;
              const isSelected = jobId === item.job_id;
              return (
                <div
                  key={item.job_id}
                  className={`p-3 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs ${
                    isSelected
                      ? 'bg-[var(--accent-muted)] border-[rgba(14,165,233,0.45)]'
                      : 'bg-[var(--bg-deep)] border-[var(--border-hairline)]'
                  }`}
                >
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-medium text-[var(--text-primary)]">
                        {item.kepid ? `KIC ${item.kepid}` : item.target_key}
                        {item.hostname ? ` (${item.hostname})` : ''}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                          item.status === 'COMPLETED'
                            ? 'bg-[rgba(16,185,129,0.15)] text-[var(--status-confirmed)]'
                            : item.status === 'FAILED'
                            ? 'bg-[rgba(239,68,68,0.15)] text-[var(--status-false-positive)]'
                            : 'bg-white/10 text-[var(--text-secondary)]'
                        }`}
                      >
                        {item.status}
                      </span>
                      {item.has_catalog_match && (
                        <span className="px-2 py-0.5 rounded text-[10px] bg-white/10 text-[var(--text-primary)]">
                          Match: {item.matched_object_id}
                        </span>
                      )}
                    </div>
                    <p className="text-[var(--text-secondary)]">
                      {simpleAssess}
                      {item.status === 'COMPLETED' ? ` · ${item.n_signals || 0} signal(s)` : ''}
                      {' · '}
                      {new Date(item.created_at).toLocaleString()}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleOpenHistoryJob(item.job_id)}
                      className="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-[var(--text-primary)] font-medium transition-colors"
                    >
                      Open
                    </button>
                    {confirmDeleteId === item.job_id ? (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleDeleteHistoryJob(item.job_id)}
                          className="px-2.5 py-1.5 rounded-lg bg-[rgba(239,68,68,0.2)] text-[var(--status-false-positive)] font-medium"
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="px-2 py-1.5 rounded-lg bg-white/5 text-[var(--text-secondary)]"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        aria-label={`Delete ${item.kepid ? `KIC ${item.kepid}` : item.target_key}`}
                        onClick={() => setConfirmDeleteId(item.job_id)}
                        className="p-1.5 rounded-lg text-[var(--text-muted)] hover:text-[var(--status-false-positive)] hover:bg-white/5 transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </TiltedCard>
  );
};

export default RawLightCurveAnalyzer;
