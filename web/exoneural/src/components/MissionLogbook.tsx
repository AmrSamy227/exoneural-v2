import React, { useState, useMemo } from 'react';
import {
  Search,
  Filter,
  Globe,
  BookOpen,
  Download,
  Edit3,
  Save,
  TrendingUp,
  CheckCircle2,
  Activity,
  AlertTriangle,
  ArrowRight,
  FileText,
} from 'lucide-react';
import TiltedCard from './ui/TiltedCard';
import CustomSelect from './ui/CustomSelect';
import type { Planet } from '../App';

interface MissionLogbookProps {
  planets: Planet[];
  onSelectPlanet: (planet: Planet) => void;
  onUpdateNotes: (planetId: string, notes: string) => void;
}

const MissionLogbook: React.FC<MissionLogbookProps> = ({
  planets = [],
  onSelectPlanet,
  onUpdateNotes,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterClassification, setFilterClassification] = useState('all');
  const [sortBy, setSortBy] = useState('date');
  const [editingNotes, setEditingNotes] = useState<string | null>(null);
  const [noteText, setNoteText] = useState('');

  const filteredPlanets = useMemo(() => {
    return planets
      .filter((planet) => {
        const matchesSearch = planet.name.toLowerCase().includes(searchTerm.toLowerCase());
        const matchesFilter =
          filterClassification === 'all' || planet.classification === filterClassification;
        return matchesSearch && matchesFilter;
      })
      .sort((a, b) => {
        if (sortBy === 'date') {
          return new Date(b.discoveryDate).getTime() - new Date(a.discoveryDate).getTime();
        }
        if (sortBy === 'confidence') return b.detectionConfidence - a.detectionConfidence;
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        return 0;
      });
  }, [planets, searchTerm, filterClassification, sortBy]);

  const handleEditNotes = (planet: Planet) => {
    setEditingNotes(planet.id);
    setNoteText(planet.notes || '');
  };

  const handleSaveNotes = (planetId: string) => {
    onUpdateNotes(planetId, noteText);
    setEditingNotes(null);
    setNoteText('');
  };

  const handleExportData = () => {
    const payload = JSON.stringify(filteredPlanets, null, 2);
    const blob = new Blob([payload], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `exoneural-mission-logbook-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const getClassificationMeta = (classification: Planet['classification']) => {
    switch (classification) {
      case 'confirmed':
        return {
          icon: CheckCircle2,
          label: 'Confirmed Exoplanet',
          hex: '#10b981',
          bg: 'bg-[rgba(16,185,129,0.1)]',
          border: 'border-[rgba(16,185,129,0.3)]',
          text: 'text-[#10b981]',
          barBg: 'bg-[#10b981]',
          summary: 'High confidence: Confirmed exoplanet detection',
        };
      case 'candidate':
        return {
          icon: Activity,
          label: 'Candidate Exoplanet',
          hex: '#f59e0b',
          bg: 'bg-[rgba(245,158,11,0.1)]',
          border: 'border-[rgba(245,158,11,0.3)]',
          text: 'text-[#f59e0b]',
          barBg: 'bg-[#f59e0b]',
          summary: 'Moderate confidence: Candidate requiring follow-up',
        };
      case 'false-positive':
        return {
          icon: AlertTriangle,
          label: 'False Positive',
          hex: '#ef4444',
          bg: 'bg-[rgba(239,68,68,0.1)]',
          border: 'border-[rgba(239,68,68,0.3)]',
          text: 'text-[#ef4444]',
          barBg: 'bg-[#ef4444]',
          summary: 'Low confidence: Classified as false positive signal',
        };
    }
  };

  const formatDate = (dateString: string) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const LogbookBackdrop = () => (
    <div aria-hidden="true" className="fixed inset-0 pointer-events-none z-0 bg-[#050810]">
      <div
        className="absolute inset-0 bg-cover bg-center bg-no-repeat opacity-80"
        style={{ backgroundImage: "url('/images/logbook-bg.jpg')" }}
      />
      <div
        className="absolute inset-0"
        style={{
          background:
            'linear-gradient(180deg, rgba(5, 8, 16, 0.55) 0%, rgba(5, 8, 16, 0.3) 45%, rgba(5, 8, 16, 0.72) 100%)',
        }}
      />
    </div>
  );

  if (planets.length === 0) {
    return (
      <div className="min-h-[calc(100vh-4rem)] relative flex items-center justify-center p-6">
        <LogbookBackdrop />
        <TiltedCard maxTilt={4} className="relative z-10 text-center max-w-md p-8">
          <div className="w-12 h-12 rounded-xl bg-white/[0.04] border border-white/15 flex items-center justify-center text-[var(--accent)] mx-auto mb-4">
            <BookOpen className="w-6 h-6" strokeWidth={1.5} />
          </div>
          <h2 className="text-xl font-medium text-[var(--text-primary)] mb-2">
            Mission Logbook Empty
          </h2>
          <p className="text-sm text-[var(--text-secondary)] mb-6">
            Run a classification in Detection to record targets, telemetry waveforms, and observer notes here.
          </p>
          <div className="bg-white/[0.03] rounded-xl p-4 border border-white/10 text-left text-xs text-[var(--text-secondary)] space-y-2">
            <p className="font-medium text-[var(--text-primary)] mb-2">Classification System</p>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-[#10b981]" />
              <span>Confirmed: Verified exoplanet detections</span>
            </div>
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-[#f59e0b]" />
              <span>Candidate: Requires follow-up observation</span>
            </div>
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-[#ef4444]" />
              <span>False Positive: Non-planetary signals</span>
            </div>
          </div>
        </TiltedCard>
      </div>
    );
  }

  const stats = {
    total: planets.length,
    confirmed: planets.filter((p) => p.classification === 'confirmed').length,
    candidates: planets.filter((p) => p.classification === 'candidate').length,
    falsePositive: planets.filter((p) => p.classification === 'false-positive').length,
    avgConfidence: (
      (planets.reduce((sum, p) => sum + p.detectionConfidence, 0) / planets.length) *
      100
    ).toFixed(1),
  };

  return (
    <div className="min-h-[calc(100vh-4rem)] relative py-8 px-4 sm:px-6">
      <LogbookBackdrop />

      <div className="relative z-10 max-w-7xl mx-auto space-y-6">
        {/* Page Heading */}
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-white">
            Mission Logbook
          </h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Catalog of classified targets, confidence telemetry, and observer notes
          </p>
        </div>

        {/* 5-Column KPI Strip */}
        <TiltedCard maxTilt={1.2} className="p-3 sm:p-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] mb-2">
                <span>Total Detections</span>
                <Globe className="w-4 h-4 text-[var(--accent-hover)]" strokeWidth={1.5} />
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-white">
                {stats.total}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                Total candidates evaluated
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] mb-2">
                <span>Confirmed</span>
                <CheckCircle2 className="w-4 h-4 text-[#10b981]" strokeWidth={1.5} />
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#10b981]">
                {stats.confirmed}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                Confirmed exoplanets
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] mb-2">
                <span>Candidates</span>
                <Activity className="w-4 h-4 text-[#f59e0b]" strokeWidth={1.5} />
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#f59e0b]">
                {stats.candidates}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">Under review</div>
            </div>

            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs text-[var(--text-secondary)] mb-2">
                <span>False Positives</span>
                <AlertTriangle className="w-4 h-4 text-[#ef4444]" strokeWidth={1.5} />
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#ef4444]">
                {stats.falsePositive}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                Classified non-planetary
              </div>
            </div>

            <div className="col-span-2 sm:col-span-1 p-3.5 rounded-xl bg-white/[0.02] border border-white/10 flex items-center justify-between gap-3">
              <div>
                <div className="text-xs text-[var(--text-secondary)] mb-1">Mean Confidence</div>
                <div className="text-2xl font-mono font-semibold tabular-nums text-white">
                  {stats.avgConfidence}%
                </div>
                <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                  Classification reliability
                </div>
              </div>
              <div className="flex flex-col items-end gap-1.5 shrink-0">
                <TrendingUp className="w-4 h-4 text-[var(--accent-hover)]" strokeWidth={1.5} />
                <svg viewBox="0 0 64 24" className="w-16 h-6">
                  <path
                    d="M2 18 Q 14 14, 24 16 T 44 10 T 62 6"
                    fill="none"
                    stroke="#38BDF8"
                    strokeWidth="1.75"
                    strokeLinecap="round"
                  />
                </svg>
              </div>
            </div>
          </div>
        </TiltedCard>

        {/* Search, Filter, Sort & Export Toolbar */}
        <TiltedCard maxTilt={1.2} className="p-3 sm:p-4">
          <div className="grid grid-cols-1 md:grid-cols-[1.2fr_1fr_1fr_auto] gap-3 items-center">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)] w-4 h-4" />
              <input
                type="text"
                placeholder="Search planets..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-9 pr-3 py-2.5 bg-white/[0.03] border border-white/10 rounded-lg text-xs sm:text-sm text-white placeholder-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>

            <CustomSelect
              value={filterClassification}
              onChange={setFilterClassification}
              ariaLabel="Filter by classification"
              leftIcon={<Filter className="w-4 h-4" />}
              options={[
                { value: 'all', label: 'All Classifications' },
                { value: 'confirmed', label: 'Confirmed Exoplanets' },
                { value: 'candidate', label: 'Candidate Exoplanets' },
                { value: 'false-positive', label: 'False Positives' },
              ]}
            />

            <CustomSelect
              value={sortBy}
              onChange={setSortBy}
              ariaLabel="Sort targets"
              options={[
                { value: 'date', label: 'Sort by Discovery Date' },
                { value: 'confidence', label: 'Sort by Confidence' },
                { value: 'name', label: 'Sort by Name' },
              ]}
            />

            <button
              type="button"
              onClick={handleExportData}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 bg-[#0EA5E9]/20 hover:bg-[#0EA5E9]/30 border border-[#38BDF8]/40 text-white rounded-lg text-xs sm:text-sm font-medium transition-colors whitespace-nowrap"
            >
              <Download className="w-4 h-4 text-[#38BDF8]" strokeWidth={1.5} />
              <span>Export mission data</span>
            </button>
          </div>
        </TiltedCard>

        {/* 3-Column Target Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {filteredPlanets.map((planet) => {
            const meta = getClassificationMeta(planet.classification);
            const Icon = meta.icon;
            const isFP = planet.classification === 'false-positive';

            return (
              <TiltedCard key={planet.id} maxTilt={4} className="p-5 flex flex-col justify-between">
                <div className="space-y-4">
                  {/* Card Title + Status Pill */}
                  <div>
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <h3 className="text-lg font-semibold text-white">{planet.name}</h3>
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-medium ${meta.bg} ${meta.border} ${meta.text}`}
                      >
                        <Icon className="w-3 h-3" />
                        {meta.label}
                      </span>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] mt-1 font-mono tabular-nums">
                      Detected: {formatDate(planet.discoveryDate)} ·{' '}
                      <span className={meta.text}>
                        Confidence: {(planet.detectionConfidence * 100).toFixed(1)}%
                      </span>
                    </p>
                  </div>

                  {/* AI Detection Score + Waveform */}
                  <div className={`p-3.5 rounded-xl border ${meta.bg} ${meta.border} space-y-2.5`}>
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-white">AI Detection Score</span>
                      <span className={`text-base font-mono font-semibold tabular-nums ${meta.text}`}>
                        {(planet.detectionConfidence * 100).toFixed(2)}%
                      </span>
                    </div>

                    <div className="w-full h-1.5 bg-black/30 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full ${meta.barBg}`}
                        style={{ width: `${planet.detectionConfidence * 100}%` }}
                      />
                    </div>

                    <p className={`text-[11px] ${meta.text}`}>{meta.summary}</p>

                    {/* Mini Transit / Jitter Waveform */}
                    <svg viewBox="0 0 240 42" className="w-full h-10 block">
                      <defs>
                        <linearGradient id={`grad-${planet.id}`} x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor={meta.hex} stopOpacity="0.32" />
                          <stop offset="100%" stopColor={meta.hex} stopOpacity="0" />
                        </linearGradient>
                      </defs>
                      {isFP ? (
                        <>
                          <path
                            d="M0 16 Q 20 10, 38 18 T 74 28 T 108 14 T 142 30 T 178 16 T 212 24 T 240 16 L 240 42 L 0 42 Z"
                            fill={`url(#grad-${planet.id})`}
                          />
                          <path
                            d="M0 16 Q 20 10, 38 18 T 74 28 T 108 14 T 142 30 T 178 16 T 212 24 T 240 16"
                            fill="none"
                            stroke={meta.hex}
                            strokeWidth="1.5"
                          />
                        </>
                      ) : (
                        <>
                          <path
                            d="M0 14 L 84 14 Q 100 14, 108 26 Q 120 34, 132 26 Q 140 14, 156 14 L 240 14 L 240 42 L 0 42 Z"
                            fill={`url(#grad-${planet.id})`}
                          />
                          <path
                            d="M0 14 L 84 14 Q 100 14, 108 26 Q 120 34, 132 26 Q 140 14, 156 14 L 240 14"
                            fill="none"
                            stroke={meta.hex}
                            strokeWidth="1.5"
                          />
                        </>
                      )}
                    </svg>
                  </div>

                  {/* 4-Column Telemetry Metrics */}
                  <div className="grid grid-cols-4 gap-2">
                    <div className="p-2.5 rounded-lg bg-white/[0.03] border border-white/10">
                      <span className="block text-[10px] text-[var(--text-muted)]">Mass</span>
                      <span className="text-xs sm:text-sm font-mono font-medium tabular-nums text-white">
                        {planet.mass.toFixed(2)} M⊕
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-white/[0.03] border border-white/10">
                      <span className="block text-[10px] text-[var(--text-muted)]">Radius</span>
                      <span className="text-xs sm:text-sm font-mono font-medium tabular-nums text-white">
                        {planet.radius.toFixed(2)} R⊕
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-white/[0.03] border border-white/10">
                      <span className="block text-[10px] text-[var(--text-muted)]">Period</span>
                      <span className="text-xs sm:text-sm font-mono font-medium tabular-nums text-white">
                        {planet.orbitalPeriod.toFixed(1)} d
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-white/[0.03] border border-white/10">
                      <span className="block text-[10px] text-[var(--text-muted)]">Temp</span>
                      <span className="text-xs sm:text-sm font-mono font-medium tabular-nums text-white">
                        {planet.equilibriumTemp.toFixed(0)} K
                      </span>
                    </div>
                  </div>

                  {/* Captain's Notes */}
                  <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/10">
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-white">
                        <FileText className="w-3.5 h-3.5 text-[var(--text-secondary)]" />
                        Captain's Notes
                      </span>
                      {editingNotes !== planet.id && (
                        <button
                          type="button"
                          onClick={() => handleEditNotes(planet)}
                          aria-label={`Edit notes for ${planet.name}`}
                          className="p-1 text-[var(--text-muted)] hover:text-white transition-colors"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>

                    {editingNotes === planet.id ? (
                      <div className="space-y-2">
                        <textarea
                          value={noteText}
                          onChange={(e) => setNoteText(e.target.value)}
                          placeholder="Record your observations about this detection..."
                          className="w-full px-3 py-2 bg-[#050810]/80 border border-white/15 rounded-lg text-xs text-white focus:border-[var(--accent)] focus:outline-none resize-none"
                          rows={3}
                        />
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingNotes(null)}
                            className="px-3 py-1.5 bg-white/10 text-white text-xs rounded-lg hover:bg-white/15 transition-colors"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => handleSaveNotes(planet.id)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#0099FF] hover:bg-[#0EA5E9] text-white text-xs font-medium rounded-lg transition-colors"
                          >
                            <Save className="w-3.5 h-3.5" />
                            Save
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="text-xs text-[var(--text-muted)] leading-relaxed">
                        {planet.notes ||
                          'No observations recorded yet. Click to add notes about this detection.'}
                      </p>
                    )}
                  </div>
                </div>

                {/* Full Analysis Button */}
                <button
                  type="button"
                  onClick={() => onSelectPlanet(planet)}
                  className="mt-4 w-full py-2.5 px-4 bg-white/[0.04] hover:bg-white/10 border border-white/15 hover:border-sky-400/40 text-white rounded-lg text-xs font-medium transition-colors flex items-center justify-center gap-1.5"
                >
                  <span>Full Analysis</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </TiltedCard>
            );
          })}
        </div>

        {filteredPlanets.length === 0 && planets.length > 0 && (
          <TiltedCard maxTilt={2} className="p-10 text-center">
            <Search className="w-10 h-10 mx-auto mb-3 text-[var(--text-muted)]" />
            <p className="text-sm font-medium text-white">No planets match your search criteria</p>
            <p className="text-xs text-[var(--text-secondary)] mt-1">
              Try adjusting your filters or search term
            </p>
          </TiltedCard>
        )}

        {/* Bottom Mission Summary Card */}
        <TiltedCard maxTilt={1.5} className="p-5 sm:p-6">
          <h3 className="text-base font-medium text-white mb-4">Mission Summary</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div>
              <div className="text-xs text-[var(--text-secondary)] mb-1">
                Detection Success Rate
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#38BDF8]">
                {(((stats.confirmed + stats.candidates) / stats.total) * 100).toFixed(1)}%
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-1">
                {stats.confirmed + stats.candidates} of {stats.total} detections classified as planets
              </div>
            </div>

            <div>
              <div className="text-xs text-[var(--text-secondary)] mb-1">
                Confirmed Discoveries
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#10b981]">
                {stats.confirmed}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-1">
                High-confidence exoplanet detections ready for characterization
              </div>
            </div>

            <div>
              <div className="text-xs text-[var(--text-secondary)] mb-1">
                Average Detection Quality
              </div>
              <div className="text-2xl font-mono font-semibold tabular-nums text-[#38BDF8]">
                {stats.avgConfidence}%
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-1">
                Mean confidence across all ExoNeural AI detections
              </div>
            </div>
          </div>
        </TiltedCard>
      </div>
    </div>
  );
};

export default MissionLogbook;
