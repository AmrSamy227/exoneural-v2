import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import axios from 'axios';
import GalaxyMap from '../GalaxyMap';
import { STAR_MODEL_URL, resolvePlanetModelUrl } from '../GalaxyScene3D';
import PlanetAnalysis from '../PlanetAnalysis';
import type { AnalysisJobSummary } from '../../types/analysis';

vi.mock('axios');
const mockedAxios = axios as unknown as {
  get: ReturnType<typeof vi.fn>;
};

const SAMPLE_JOBS: AnalysisJobSummary[] = [
  {
    job_id: 'job-1a',
    target_key: 'kplr011446443',
    kepid: 11446443,
    input_type: 'kic',
    status: 'COMPLETED',
    stage: 'Completed',
    created_at: '2026-12-26T02:00:00Z',
    completed_at: '2026-12-26T02:00:05Z',
    error: null,
    hostname: 'TrES-2',
    n_signals: 1,
    assessment: 'PLANETARY_TRANSIT_LIKE',
    has_catalog_match: true,
    matched_object_id: 'K00001.01',
    match_outcome: 'EXACT_OR_STRONG_MATCH',
    detected_period_days: 2.47037,
    measured_depth_ppm: 12571.4,
    bls_snr: 172.8,
    confirmed_planet_names: ['TrES-2 b'],
    koi_count: 1,
  },
  {
    job_id: 'job-1b',
    target_key: 'kplr011446443',
    kepid: 11446443,
    input_type: 'kic',
    status: 'COMPLETED',
    stage: 'Completed',
    created_at: '2026-12-26T01:00:00Z',
    completed_at: '2026-12-26T01:00:05Z',
    error: null,
    hostname: 'TrES-2',
    n_signals: 1,
    assessment: 'PLANETARY_TRANSIT_LIKE',
    has_catalog_match: true,
    matched_object_id: 'K00001.01',
    match_outcome: 'EXACT_OR_STRONG_MATCH',
    detected_period_days: 2.4704,
    measured_depth_ppm: 12500.0,
    bls_snr: 170.0,
    confirmed_planet_names: ['TrES-2 b'],
    koi_count: 1,
  },
  {
    job_id: 'job-2',
    target_key: 'kplr003554600',
    kepid: 3554600,
    input_type: 'kic',
    status: 'COMPLETED',
    stage: 'Completed',
    created_at: '2026-12-26T02:05:00Z',
    completed_at: '2026-12-26T02:05:10Z',
    error: null,
    hostname: null,
    n_signals: 1,
    assessment: 'POSSIBLE_BACKGROUND_ECLIPSING_BINARY',
    has_catalog_match: true,
    matched_object_id: 'K00803.01',
    match_outcome: 'EXACT_OR_STRONG_MATCH',
    detected_period_days: 7.54414,
    measured_depth_ppm: 374.65,
    bls_snr: 8.61,
    confirmed_planet_names: [],
    koi_count: 1,
  },
];

describe('GalaxyMap (Stellar Systems Explorer)', () => {
  beforeEach(() => vi.clearAllMocks());

  it('renders empty state when no saved jobs exist', () => {
    render(<GalaxyMap apiBaseUrl="http://localhost:5000" jobs={[]} onOpenAnalysisRun={vi.fn()} />);
    expect(screen.getByText(/No Stellar Systems Analyzed Yet/i)).toBeInTheDocument();
  });

  it('groups duplicate KIC runs into unique targets and opens specific runs', async () => {
    mockedAxios.get = vi.fn().mockResolvedValue({
      data: {
        status: 'success',
        media: {
          planetName: 'TrES-2 b',
          imageUrl: 'https://assets.science.nasa.gov/tres2b.jpg',
          imageSource: 'NASA Science Exoplanet Catalog',
          imageType: "Artist's Concept",
          catalogDetailUrl: 'https://science.nasa.gov/exoplanet-catalog/tres-2-b/',
          threeDUrl: 'https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b',
          threeDEmbedUrl: 'https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b',
          mediaAvailability: 'full',
        },
      },
    });

    const onOpen = vi.fn();
    render(<GalaxyMap apiBaseUrl="http://localhost:5000" jobs={SAMPLE_JOBS} onOpenAnalysisRun={onOpen} />);

    // 3 jobs across 2 unique KICs
    expect(screen.getByText(/Showing 2 of 2 targets/i)).toBeInTheDocument();
    expect(screen.getByText('2 runs')).toBeInTheDocument();

    // Open KIC 11446443 details
    fireEvent.click(screen.getAllByText(/KIC 11446443/)[0]);
    expect(screen.getByText(/Saved Analysis Runs \(2\)/i)).toBeInTheDocument();

    const openButtons = screen.getAllByRole('button', { name: /Open Run in Analysis Explorer/i });
    expect(openButtons).toHaveLength(2);
    fireEvent.click(openButtons[1]);
    expect(onOpen).toHaveBeenCalledWith('job-1b');

    // Switch focus to the confirmed planet TrES-2 b and then return to overview
    fireEvent.click(screen.getByRole('button', { name: /● TrES-2 b/i }));
    expect(screen.getByText(/Confirmed Exoplanet/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Return to Overview/i }));
    expect(screen.queryByText(/Saved Analysis Runs/i)).not.toBeInTheDocument();
  });

  it('displays host star only when a target has signals but no confirmed NASA planets, and maps user GLB assets', () => {
    expect(STAR_MODEL_URL).toBe('/models/sun_model.glb');
    expect(resolvePlanetModelUrl('TrES-2 b')).toBe('/models/TrES-2.glb');
    expect(resolvePlanetModelUrl('Kepler-1 b')).toBe('/models/TrES-2.glb');
    expect(resolvePlanetModelUrl('Kepler-22 b')).toBe('/models/kepler_22_b.glb');
    expect(resolvePlanetModelUrl('Kepler-8 b')).toBe('/models/kepler_22_b.glb');
    expect(resolvePlanetModelUrl('Kepler-16 b')).toBe('/models/pixel_planet_kepler-16_b.glb');
    expect(resolvePlanetModelUrl('Unknown Signal')).toBeNull();

    render(<GalaxyMap apiBaseUrl="http://localhost:5000" jobs={SAMPLE_JOBS} onOpenAnalysisRun={vi.fn()} />);

    // Select KIC 3554600 (unconfirmed target in SAMPLE_JOBS)
    fireEvent.click(screen.getAllByText(/KIC 3554600/)[0]);
    expect(
      screen.getByText(/No confirmed NASA Exoplanet Archive planets for this star — host star only rendered in 3D/i)
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /KIC 3554600 Signal/i })).not.toBeInTheDocument();
  });

  it('starts with the sidebar collapsed on mobile and opens it when tapping the Systems button', () => {
    const origWidth = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 375 });
    try {
      render(<GalaxyMap apiBaseUrl="http://localhost:5000" jobs={SAMPLE_JOBS} onOpenAnalysisRun={vi.fn()} />);
      expect(screen.queryByText(/Showing 2 of 2 targets/i)).not.toBeInTheDocument();
      const openBtn = screen.getByRole('button', { name: /Open Stellar Systems Explorer/i });
      fireEvent.click(openBtn);
      expect(screen.getByText(/Showing 2 of 2 targets/i)).toBeInTheDocument();
    } finally {
      Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: origWidth });
    }
  });
});

describe('PlanetAnalysis (Target Analysis Explorer)', () => {
  beforeEach(() => vi.clearAllMocks());

  it('loads real persisted run data, renders missing values honestly, and lazy-loads NASA 3D', async () => {
    mockedAxios.get = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/lightcurve/jobs/job-1a')) {
        return Promise.resolve({
          data: {
            status: 'success',
            job: {
              job_id: 'job-1a',
              kepid: 11446443,
              status: 'COMPLETED',
              created_at: '2026-12-26T02:00:00Z',
              result: {
                target_label: 'KIC 11446443',
                kepid: 11446443,
                kepmag: 11.34,
                hostname: 'TrES-2',
                detection: {
                  detected_period_days: 2.47037,
                  measured_depth_ppm: 12571.4,
                  detected_duration_hours: 1.2,
                  detected_epoch_bkjd: 122.7641,
                  sde: 20.9,
                  bls_snr: 172.8,
                  observed_transits: 18,
                  in_transit_cadences: 42,
                  duty_cycle: 0.02024,
                },
                detected_signals: [{ signal_id: 'BLS-1' }],
                vetting: {
                  assessment: 'PLANETARY_TRANSIT_LIKE',
                  confidence: 0.85,
                  supporting_evidence: ['Event-level odd/even depths consistent (0.69 sigma)'],
                  contradicting_evidence: [],
                  cautions: [],
                  explanation: 'Consistent U-shaped transits.',
                },
                archive: {
                  archive_status: 'ok',
                  confirmed_planets: [{
                    pl_name: 'TrES-2 b',
                    pl_rade: 15.24,
                    pl_bmasse: null,
                    pl_orbper: 2.4706,
                    pl_eqt: 1466,
                    sy_dist: 215.3,
                    disc_year: 2006,
                  }],
                  koi_objects: [{ kepoi_name: 'K00001.01', kepler_name: 'Kepler-1 b', disposition_label: 'Confirmed Planet' }],
                },
                signal_matches: [{
                  signal_id: 'BLS-1',
                  outcome: 'EXACT_OR_STRONG_MATCH',
                  matched_object_id: 'K00001.01',
                  disposition_label: 'Confirmed Planet',
                  period_diff_days: 0.00024,
                  epoch_diff_days: 0.0008,
                  explanation: 'Matched K00001.01 at 1:1 period ratio.',
                }],
                diagnostics: { odd_even: { available: true, event_odd_even_sigma: 0.69 }, tpf_2d: { available: false, reason: 'No TPF' } },
                series: { folded_light_curve: [{ phase: 0, flux: 0.99, model: 0.99 }] },
                plots: {},
                provenance: { data_source: 'Cached NASA MAST Kepler FITS' },
              },
            },
          },
        });
      }
      return Promise.resolve({
        data: {
          status: 'success',
          media: {
            planetName: 'TrES-2 b',
            imageUrl: 'https://assets.science.nasa.gov/tres2b.jpg',
            imageSource: 'NASA Science Exoplanet Catalog',
            imageType: "Artist's Concept",
            catalogDetailUrl: 'https://science.nasa.gov/exoplanet-catalog/tres-2-b/',
            threeDUrl: 'https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b',
            threeDEmbedUrl: 'https://eyes.nasa.gov/apps/exo/#/planet/TrES-2_b',
            mediaAvailability: 'full',
          },
        },
      });
    });

    render(
      <PlanetAnalysis
        apiBaseUrl="http://localhost:5000"
        jobs={SAMPLE_JOBS}
        selectedJobId="job-1a"
        onSelectJobId={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/Transit Detection Metrics/i)).toBeInTheDocument();
    });

    expect(screen.getByText('2.470370 d')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/Artist's Concept/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Planet Mass/).parentElement).toHaveTextContent('Not available');

    // Lazy-loaded 3D iframe only appears when button clicked
    expect(screen.queryByTitle(/NASA Eyes 3D/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Open Interactive NASA Eyes 3D/i }));
    expect(screen.getByTitle(/NASA Eyes 3D — TrES-2 b/i)).toBeInTheDocument();
  });
});
