export type VettingAssessmentKey =
  | 'PLANETARY_TRANSIT_LIKE'
  | 'POSSIBLE_ECLIPSING_BINARY'
  | 'POSSIBLE_BACKGROUND_ECLIPSING_BINARY'
  | 'POSSIBLE_OFF_TARGET_CONTAMINANT'
  | 'POSSIBLE_INSTRUMENTAL_ARTIFACT'
  | 'INCONCLUSIVE';

export type SignalMatchOutcome =
  | 'EXACT_OR_STRONG_MATCH'
  | 'POSSIBLE_HARMONIC_MATCH'
  | 'POSSIBLE_MATCH'
  | 'NO_KNOWN_MATCH'
  | 'INSUFFICIENT_DATA';

export interface AnalysisJobSummary {
  job_id: string;
  target_key: string;
  kepid: number | null;
  input_type: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  stage: string;
  created_at: string;
  completed_at: string | null;
  error: string | null;
  hostname: string | null;
  n_signals: number;
  assessment: VettingAssessmentKey | null;
  has_catalog_match: boolean;
  matched_object_id: string | null;
  match_outcome: SignalMatchOutcome | null;
  detected_period_days: number | null;
  measured_depth_ppm: number | null;
  bls_snr: number | null;
  confirmed_planet_names: string[];
  koi_count: number;
}

export interface DetectedSignal {
  signal_id?: string;
  detected_period_days: number | null;
  detected_duration_hours: number | null;
  detected_epoch_bkjd: number | null;
  bls_depth_ppm: number | null;
  measured_depth_ppm: number | null;
  sde: number | null;
  bls_snr: number | null;
  observed_transits: number | null;
  in_transit_cadences: number | null;
  oot_scatter_ppm: number | null;
  duty_cycle: number | null;
  odd_depth_ppm?: number | null;
  even_depth_ppm?: number | null;
  odd_even_diff_sigma?: number | null;
}

export interface ConfirmedArchivePlanet {
  pl_name: string;
  hostname: string | null;
  pl_letter: string | null;
  pl_rade: number | null;
  pl_bmasse: number | null;
  pl_orbper: number | null;
  pl_trandep: number | null;
  pl_trandur: number | null;
  pl_eqt: number | null;
  sy_dist: number | null;
  discoverymethod: string | null;
  disc_year: number | null;
}

export interface KoiCatalogObject {
  kepid: number | null;
  kepoi_name: string;
  kepler_name: string | null;
  koi_disposition: string;
  disposition_label: string;
  koi_period: number | null;
  koi_time0bk: number | null;
  koi_duration: number | null;
  koi_depth: number | null;
  koi_prad: number | null;
  koi_teq: number | null;
}

export interface SignalMatchResult {
  signal_id: string;
  outcome: SignalMatchOutcome;
  user_summary: string;
  matched_object_id: string | null;
  matched_kepler_name: string | null;
  catalog_disposition: string | null;
  disposition_label: string | null;
  harmonic_ratio: string | null;
  period_diff_days: number | null;
  period_rel_diff: number | null;
  epoch_diff_days: number | null;
  supporting_measurements?: Record<string, number | null>;
  explanation: string;
  limitations?: string[];
}

export interface AnalysisJobResult {
  target_label: string;
  kepid: number | null;
  kepmag: number | null;
  hostname: string | null;
  detection: DetectedSignal;
  detected_signals: DetectedSignal[];
  vetting: {
    assessment: VettingAssessmentKey;
    confidence: number;
    eb_score?: number;
    secondary_interpretation?: string;
    supporting_evidence: string[];
    contradicting_evidence: string[];
    cautions: string[];
    available_diagnostics: string[];
    missing_diagnostics: string[];
    explanation: string;
  };
  archive: {
    target_id: number | null;
    source: string;
    retrieved_at: string | null;
    confirmed_planets: ConfirmedArchivePlanet[];
    koi_objects: KoiCatalogObject[];
    hostname: string | null;
    archive_status: string;
    warnings: string[];
  } | null;
  signal_matches: SignalMatchResult[];
  diagnostics: Record<string, any>;
  series: {
    raw_light_curve?: Array<{ time: number; flux: number }>;
    detrended_light_curve?: Array<{ time: number; flux: number; in_transit: boolean }>;
    folded_light_curve?: Array<{ phase: number; flux: number; model: number }>;
    bls_periodogram?: Array<{ period: number; power: number }>;
  };
  plots: Record<string, string>;
  provenance: {
    data_source: string;
    fits_files?: Array<{ file: string; quarter: number; cadences: number }>;
    limitations?: string[];
  };
  runtime_s: number;
}

export interface AnalysisJobDetail {
  job_id: string;
  target_key: string;
  kepid: number | null;
  input_type: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  stage: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  error: string | null;
  result?: AnalysisJobResult;
}

export interface StellarTargetGroup {
  targetKey: string;
  kepid: number | null;
  hostname: string | null;
  runs: AnalysisJobSummary[];
  latestRun: AnalysisJobSummary;
  confirmedPlanetNames: string[];
  koiCount: number;
}

export interface PlanetMedia {
  planetName: string;
  imageUrl: string | null;
  imageSource: string | null;
  imageType: string | null;
  catalogDetailUrl: string | null;
  threeDUrl: string | null;
  threeDEmbedUrl: string | null;
  threeDAssetUrl: string | null;
  mediaAvailability: 'full' | 'image_only' | 'three_d_only' | 'unavailable';
  reason?: string;
}

export const VETTING_DISPLAY: Record<
  string,
  { label: string; technical: string; color: string; bg: string; summary: string }
> = {
  PLANETARY_TRANSIT_LIKE: {
    label: 'Possible Planet Signal',
    technical: 'PLANETARY_TRANSIT_LIKE',
    color: '#10b981',
    bg: 'bg-[rgba(16,185,129,0.12)] border-[rgba(16,185,129,0.35)] text-[#10b981]',
    summary: 'Consistent U-shaped periodic dips on target. Indicates a planetary transit candidate, not a confirmed exoplanet.',
  },
  POSSIBLE_ECLIPSING_BINARY: {
    label: 'Possible Binary Star',
    technical: 'POSSIBLE_ECLIPSING_BINARY',
    color: '#ef4444',
    bg: 'bg-[rgba(239,68,68,0.12)] border-[rgba(239,68,68,0.35)] text-[#ef4444]',
    summary: 'On-target periodic signal exhibits eclipsing-binary indicators.',
  },
  POSSIBLE_BACKGROUND_ECLIPSING_BINARY: {
    label: 'Likely Background Star',
    technical: 'POSSIBLE_BACKGROUND_ECLIPSING_BINARY',
    color: '#ef4444',
    bg: 'bg-[rgba(239,68,68,0.12)] border-[rgba(239,68,68,0.35)] text-[#ef4444]',
    summary: 'Off-target centroid displacement combined with binary-star indicators points to a blended background star.',
  },
  POSSIBLE_OFF_TARGET_CONTAMINANT: {
    label: 'Nearby Contaminating Star',
    technical: 'POSSIBLE_OFF_TARGET_CONTAMINANT',
    color: '#f59e0b',
    bg: 'bg-[rgba(245,158,11,0.12)] border-[rgba(245,158,11,0.35)] text-[#f59e0b]',
    summary: 'Centroid displacement suggests flux variations come from a nearby source.',
  },
  POSSIBLE_INSTRUMENTAL_ARTIFACT: {
    label: 'Possible Instrumental Issue',
    technical: 'POSSIBLE_INSTRUMENTAL_ARTIFACT',
    color: '#f59e0b',
    bg: 'bg-[rgba(245,158,11,0.12)] border-[rgba(245,158,11,0.35)] text-[#f59e0b]',
    summary: 'Weak or inconsistent signal across epochs, consistent with systematics or noise.',
  },
  INCONCLUSIVE: {
    label: 'Not Enough Evidence',
    technical: 'INCONCLUSIVE',
    color: '#94a3b8',
    bg: 'bg-white/5 border-white/15 text-[var(--text-secondary)]',
    summary: 'Conflicting or incomplete diagnostics; additional follow-up required.',
  },
};
