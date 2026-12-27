import React, { useMemo, useState, useEffect } from 'react';
import {
  ComposedChart,
  Line,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts';
import { ArrowUpRight, RotateCcw, Eye, EyeOff } from 'lucide-react';
import TiltedCard from './ui/TiltedCard';
import type { Planet } from '../App';

export type LightCurvePresetKey = 'confirmed' | 'candidate' | 'false_positive' | 'hot_jupiter';

export interface LightCurveOverrides {
  koi_depth: number;
  koi_duration: number;
  koi_model_snr: number;
  koi_impact: number;
}

interface LightCurveChartProps {
  selectedPlanet?: Planet | null;
  activePreset?: LightCurvePresetKey | null;
  onApplyToClassifier?: (preset: LightCurvePresetKey, overrides: LightCurveOverrides) => void;
}

const PRESET_PROFILES: Record<
  LightCurvePresetKey,
  {
    label: string;
    depthPpm: number;
    durationHours: number;
    snr: number;
    impact: number;
    periodDays: number;
    color: string;
  }
> = {
  confirmed: {
    label: 'Confirmed KOI',
    depthPpm: 1055.4,
    durationHours: 5.61,
    snr: 95,
    impact: 0.23,
    periodDays: 41.75,
    color: '#10b981',
  },
  candidate: {
    label: 'Candidate',
    depthPpm: 450,
    durationHours: 4.78,
    snr: 18,
    impact: 0.63,
    periodDays: 8.29,
    color: '#f59e0b',
  },
  false_positive: {
    label: 'False Positive',
    depthPpm: 2195.5,
    durationHours: 1.79,
    snr: 28,
    impact: 1.05,
    periodDays: 0.52,
    color: '#ef4444',
  },
  hot_jupiter: {
    label: 'Hot Jupiter',
    depthPpm: 15000,
    durationHours: 3.8,
    snr: 160,
    impact: 0.45,
    periodDays: 3.5,
    color: '#0ea5e9',
  },
};

const LightCurveChart: React.FC<LightCurveChartProps> = ({
  selectedPlanet,
  activePreset,
  onApplyToClassifier,
}) => {
  const [selectedProfile, setSelectedProfile] = useState<LightCurvePresetKey>('hot_jupiter');
  const [depthPpm, setDepthPpm] = useState<number>(PRESET_PROFILES.hot_jupiter.depthPpm);
  const [durationHours, setDurationHours] = useState<number>(PRESET_PROFILES.hot_jupiter.durationHours);
  const [snr, setSnr] = useState<number>(PRESET_PROFILES.hot_jupiter.snr);
  const [impact, setImpact] = useState<number>(PRESET_PROFILES.hot_jupiter.impact);
  const [showScatter, setShowScatter] = useState<boolean>(true);
  const [showTransitWindow, setShowTransitWindow] = useState<boolean>(true);
  const [usingDetectedTarget, setUsingDetectedTarget] = useState<boolean>(false);

  // Sync when hero/featured preset changes
  useEffect(() => {
    if (!activePreset) return;
    const p = PRESET_PROFILES[activePreset];
    setSelectedProfile(activePreset);
    setDepthPpm(p.depthPpm);
    setDurationHours(p.durationHours);
    setSnr(p.snr);
    setImpact(p.impact);
    setUsingDetectedTarget(false);
  }, [activePreset]);

  // Sync when a real prediction returns
  useEffect(() => {
    if (!selectedPlanet?.inputData) return;
    const d = selectedPlanet.inputData;
    const nextDepth = Number(d.koi_depth);
    const nextDur = Number(d.koi_duration);
    const nextSnr = Number(d.koi_model_snr);
    const nextImpact = Number(d.koi_impact);

    if (!Number.isNaN(nextDepth) && nextDepth > 0) setDepthPpm(Math.min(20000, Math.max(100, nextDepth)));
    if (!Number.isNaN(nextDur) && nextDur > 0) setDurationHours(Math.min(12, Math.max(1, nextDur)));
    if (!Number.isNaN(nextSnr) && nextSnr > 0) setSnr(Math.min(200, Math.max(5, nextSnr)));
    if (!Number.isNaN(nextImpact) && nextImpact >= 0) setImpact(Math.min(1.15, Math.max(0, nextImpact)));
    setUsingDetectedTarget(true);
  }, [selectedPlanet]);

  const handleSelectProfile = (key: LightCurvePresetKey) => {
    const p = PRESET_PROFILES[key];
    setSelectedProfile(key);
    setDepthPpm(p.depthPpm);
    setDurationHours(p.durationHours);
    setSnr(p.snr);
    setImpact(p.impact);
    setUsingDetectedTarget(false);
  };

  const handleReset = () => {
    handleSelectProfile(selectedProfile);
  };

  const activeColor = useMemo(() => {
    if (usingDetectedTarget && selectedPlanet) {
      if (selectedPlanet.classification === 'confirmed') return '#10b981';
      if (selectedPlanet.classification === 'candidate') return '#f59e0b';
      return '#ef4444';
    }
    return PRESET_PROFILES[selectedProfile].color;
  }, [usingDetectedTarget, selectedPlanet, selectedProfile]);

  // Physically modeled transit light curve:
  // - Depth = depthPpm / 1e6
  // - Duration = durationHours centered at t = 0
  // - Impact parameter b shapes U-curve (low b) vs V-curve (high b)
  // - SNR controls photometric scatter amplitude
  const { data, halfWindowHours, halfDurHours, depthPercent, radiusRatioEst } = useMemo(() => {
    const points = [];
    const totalPoints = 100;
    const depthFraction = depthPpm / 1_000_000;
    const halfDur = durationHours / 2;
    const halfWin = Math.max(6, Math.ceil(durationHours * 1.35));
    const step = (halfWin * 2) / (totalPoints - 1);

    // Limb-darkened / impact-shaped exponent: 2.0 = U-shape, 1.0 = V-shape
    const shapePower = Math.max(0.85, 2.2 - impact * 1.15);
    // Noise std proportional to depth / SNR (clamped for visual clarity)
    const noiseAmp = Math.max(0.00015, Math.min(0.006, (depthFraction / Math.max(5, snr)) * 3.5));

    for (let i = 0; i < totalPoints; i++) {
      const hour = -halfWin + i * step;
      let modelFlux = 1.0;

      if (Math.abs(hour) <= halfDur) {
        const norm = Math.abs(hour) / halfDur; // 0 at center, 1 at edge
        const dipFactor = Math.pow(Math.max(0, 1 - Math.pow(norm, shapePower)), 0.7);
        modelFlux -= depthFraction * dipFactor;

        // If grazing false positive (b > 0.95), add slight asymmetry
        if (impact > 0.95) {
          modelFlux += Math.sin(hour * 4.5) * depthFraction * 0.14;
        }
      }

      // Deterministic pseudo-random photometric scatter
      const scatter =
        Math.sin(i * 2.17 + snr * 0.13) * noiseAmp * 0.65 +
        Math.cos(i * 4.83 + depthPpm * 0.01) * noiseAmp * 0.35;

      points.push({
        hour: Number(hour.toFixed(2)),
        brightness: Number(modelFlux.toFixed(5)),
        observed: Number((modelFlux + scatter).toFixed(5)),
      });
    }

    return {
      data: points,
      halfWindowHours: halfWin,
      halfDurHours: Number(halfDur.toFixed(2)),
      depthPercent: (depthFraction * 100).toFixed(3),
      radiusRatioEst: Math.sqrt(depthFraction).toFixed(3),
    };
  }, [depthPpm, durationHours, snr, impact]);

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const modelPt = payload.find((p: any) => p.dataKey === 'brightness');
      const obsPt = payload.find((p: any) => p.dataKey === 'observed');
      return (
        <div className="bg-[#050810]/95 border border-white/20 rounded-lg px-3 py-2 shadow-lg text-xs font-mono tabular-nums space-y-0.5">
          <p className="text-[var(--text-secondary)]">
            Phase: <span className="text-[var(--text-primary)]">{Number(label) >= 0 ? `+${Number(label).toFixed(2)}` : Number(label).toFixed(2)} h</span>
          </p>
          {modelPt && (
            <p className="text-[var(--text-secondary)]">
              Model flux: <span style={{ color: activeColor }}>{Number(modelPt.value).toFixed(5)}</span>
            </p>
          )}
          {obsPt && (
            <p className="text-[var(--text-secondary)]">
              Observed: <span className="text-sky-300">{Number(obsPt.value).toFixed(5)}</span>
            </p>
          )}
        </div>
      );
    }
    return null;
  };

  return (
    <TiltedCard
      as="section"
      aria-label="Interactive transit light curve simulator"
      maxTilt={1.5}
      className="p-6"
    >
      {/* Header + Live Metrics */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-5 mb-5 border-b border-white/10">
        <div>
          <div className="flex items-center gap-2.5">
            <h3 className="text-lg font-medium text-[var(--text-primary)]">
              Interactive Transit Light Curve
            </h3>
            {usingDetectedTarget && selectedPlanet ? (
              <span
                className="px-2 py-0.5 rounded text-[10px] font-mono border"
                style={{
                  color: activeColor,
                  borderColor: `${activeColor}55`,
                  backgroundColor: `${activeColor}18`,
                }}
              >
                {selectedPlanet.name}
              </span>
            ) : (
              <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-white/10 text-[var(--text-secondary)]">
                Simulated Profile
              </span>
            )}
          </div>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            {usingDetectedTarget
              ? 'Normalized transit model from classified KOI parameters'
              : 'Illustrative synthetic transit simulation from depth, duration, impact parameter, and S/N ratio'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-5 text-xs font-mono tabular-nums">
          <div>
            <span className="text-[var(--text-muted)] block">Depth</span>
            <span className="text-[var(--text-primary)]">{depthPercent}%</span>
          </div>
          <div>
            <span className="text-[var(--text-muted)] block">Duration</span>
            <span className="text-[var(--text-primary)]">{durationHours.toFixed(2)} h</span>
          </div>
          <div>
            <span className="text-[var(--text-muted)] block">Rp / R★</span>
            <span className="text-[var(--text-primary)]">{radiusRatioEst}</span>
          </div>
          <div>
            <span className="text-[var(--text-muted)] block">S/N Ratio</span>
            <span className="text-[var(--text-primary)]">{snr.toFixed(0)}</span>
          </div>
        </div>
      </div>

      {/* Preset Selector & Chart Layer Toggles */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="flex flex-wrap items-center gap-1.5">
          {(Object.keys(PRESET_PROFILES) as LightCurvePresetKey[]).map((key) => {
            const item = PRESET_PROFILES[key];
            const isSelected = !usingDetectedTarget && selectedProfile === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => handleSelectProfile(key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                  isSelected
                    ? 'bg-white/10 text-white border-sky-400/50'
                    : 'bg-white/[0.03] text-[var(--text-secondary)] border-white/10 hover:text-white hover:border-white/25'
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowScatter((s) => !s)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-mono bg-white/[0.03] border border-white/10 text-[var(--text-secondary)] hover:text-white transition-colors"
          >
            {showScatter ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
            <span>Photometry</span>
          </button>

          <button
            type="button"
            onClick={() => setShowTransitWindow((w) => !w)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-mono bg-white/[0.03] border border-white/10 text-[var(--text-secondary)] hover:text-white transition-colors"
          >
            <span>{showTransitWindow ? 'Window: On' : 'Window: Off'}</span>
          </button>

          <button
            type="button"
            onClick={handleReset}
            title="Reset parameters to preset"
            className="p-1.5 rounded-lg bg-white/[0.03] border border-white/10 text-[var(--text-secondary)] hover:text-white transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Chart Canvas */}
      <div className="h-72 w-full mb-5">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 10, right: 16, left: 4, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.08)" />
            <XAxis
              dataKey="hour"
              type="number"
              domain={[-halfWindowHours, halfWindowHours]}
              stroke="#64748B"
              fontSize={11}
              tickLine={false}
              axisLine={{ stroke: 'rgba(148, 163, 184, 0.14)' }}
              tickFormatter={(value) => `${Number(value) > 0 ? '+' : ''}${Number(value).toFixed(1)}h`}
            />
            <YAxis
              stroke="#64748B"
              fontSize={11}
              tickLine={false}
              axisLine={{ stroke: 'rgba(148, 163, 184, 0.14)' }}
              domain={['dataMin - 0.0015', 'dataMax + 0.0015']}
              tickFormatter={(value) => Number(value).toFixed(4)}
            />
            <Tooltip content={<CustomTooltip />} />
            {showTransitWindow && (
              <ReferenceArea
                x1={-halfDurHours}
                x2={halfDurHours}
                fill={activeColor}
                fillOpacity={0.07}
              />
            )}
            <ReferenceLine
              x={0}
              stroke="rgba(148, 163, 184, 0.28)"
              strokeDasharray="4 4"
            />
            {showScatter && (
              <Scatter
                dataKey="observed"
                fill="rgba(56, 189, 248, 0.48)"
                isAnimationActive={false}
              />
            )}
            <Line
              type="monotone"
              dataKey="brightness"
              stroke={activeColor}
              strokeWidth={2.2}
              dot={false}
              isAnimationActive={false}
              activeDot={{
                r: 4,
                fill: activeColor,
                stroke: '#050810',
                strokeWidth: 2,
              }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Live Parameter Tuning Sliders + Load into Classifier */}
      <div className="pt-4 border-t border-white/10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 items-end">
        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1.5">
            <label htmlFor="lc-depth" className="text-[var(--text-secondary)]">Depth</label>
            <span className="text-[var(--text-primary)] tabular-nums">{depthPpm.toFixed(0)} ppm</span>
          </div>
          <input
            id="lc-depth"
            type="range"
            min={100}
            max={20000}
            step={50}
            value={depthPpm}
            onChange={(e) => {
              setDepthPpm(Number(e.target.value));
              setUsingDetectedTarget(false);
            }}
            className="w-full accent-[#0099FF] cursor-pointer"
          />
        </div>

        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1.5">
            <label htmlFor="lc-duration" className="text-[var(--text-secondary)]">Duration</label>
            <span className="text-[var(--text-primary)] tabular-nums">{durationHours.toFixed(1)} h</span>
          </div>
          <input
            id="lc-duration"
            type="range"
            min={1}
            max={12}
            step={0.1}
            value={durationHours}
            onChange={(e) => {
              setDurationHours(Number(e.target.value));
              setUsingDetectedTarget(false);
            }}
            className="w-full accent-[#0099FF] cursor-pointer"
          />
        </div>

        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1.5">
            <label htmlFor="lc-impact" className="text-[var(--text-secondary)]">Impact (b)</label>
            <span className="text-[var(--text-primary)] tabular-nums">{impact.toFixed(2)}</span>
          </div>
          <input
            id="lc-impact"
            type="range"
            min={0}
            max={1.15}
            step={0.05}
            value={impact}
            onChange={(e) => {
              setImpact(Number(e.target.value));
              setUsingDetectedTarget(false);
            }}
            className="w-full accent-[#0099FF] cursor-pointer"
          />
        </div>

        <div>
          <div className="flex justify-between text-[11px] font-mono mb-1.5">
            <label htmlFor="lc-snr" className="text-[var(--text-secondary)]">S/N Ratio</label>
            <span className="text-[var(--text-primary)] tabular-nums">{snr.toFixed(0)}</span>
          </div>
          <input
            id="lc-snr"
            type="range"
            min={5}
            max={200}
            step={1}
            value={snr}
            onChange={(e) => {
              setSnr(Number(e.target.value));
              setUsingDetectedTarget(false);
            }}
            className="w-full accent-[#0099FF] cursor-pointer"
          />
        </div>

        {onApplyToClassifier && (
          <button
            type="button"
            onClick={() =>
              onApplyToClassifier(selectedProfile, {
                koi_depth: depthPpm,
                koi_duration: durationHours,
                koi_model_snr: snr,
                koi_impact: impact,
              })
            }
            className="w-full py-2 px-3 bg-[#0099FF] hover:bg-[#0EA5E9] text-white text-xs font-medium rounded-lg transition-colors flex items-center justify-center gap-1.5"
          >
            <span>Apply to Classifier</span>
            <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    </TiltedCard>
  );
};

export default LightCurveChart;
