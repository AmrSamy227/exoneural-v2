import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import axios from 'axios';
import RawLightCurveAnalyzer from '../RawLightCurveAnalyzer';

vi.mock('axios');
const mockedAxios = axios as unknown as {
  post: ReturnType<typeof vi.fn>;
  get: ReturnType<typeof vi.fn>;
};

describe('RawLightCurveAnalyzer', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders simplified Discover Exoplanets initial state and validates Star ID', () => {
    render(<RawLightCurveAnalyzer apiBaseUrl="http://localhost:5000" />);
    expect(screen.getByText(/Discover Exoplanets/i)).toBeInTheDocument();
    expect(screen.getByText(/1. Collect star observations/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Enter a Star ID/i)).toHaveValue('11446443');
    expect(screen.getByRole('button', { name: /Analyze Star/i })).toBeInTheDocument();
    expect(screen.getByText(/Upload Kepler Data/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Enter a Star ID/i), { target: { value: 'invalid' } });
    fireEvent.click(screen.getByRole('button', { name: /Analyze Star/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/valid numeric Star ID/i);
  });

  it('renders Known Planets, Previously Reported Signals, Signal Matching, and collapsible Advanced Details', async () => {
    mockedAxios.post = vi.fn().mockResolvedValueOnce({
      data: { status: 'accepted', job_id: 'job-123', status_code: 202 },
    });
    mockedAxios.get = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith('/api/lightcurve/jobs')) {
        return Promise.resolve({ data: { status: 'success', jobs: [] } });
      }
      return Promise.resolve({
        data: {
          status: 'success',
          job: {
            job_id: 'job-123',
            status: 'COMPLETED',
            stage: 'Completed',
            result: {
              kepid: 6922244,
              hostname: 'Kepler-8',
              kepmag: 13.56,
              runtime_s: 1.4,
              detection: {
                detected_period_days: 3.5224,
                measured_depth_ppm: 8534.3,
                detected_duration_hours: 2.48,
                sde: 19.93,
                bls_snr: 169.7,
                observed_transits: 12,
              },
              detected_signals: [{
                signal_id: 'BLS-1',
                detected_period_days: 3.5224,
                measured_depth_ppm: 8534.3,
                bls_snr: 169.7,
                observed_transits: 12,
              }],
              vetting: {
                assessment: 'PLANETARY_TRANSIT_LIKE',
                supporting_evidence: ['Consistent positive dips across 12 transits'],
                contradicting_evidence: [],
                cautions: [],
                missing_diagnostics: ['tpf_2d_bootstrap'],
              },
              archive: {
                archive_status: 'ok',
                retrieved_at: '2026-12-26T01:30:00Z',
                confirmed_planets: [{
                  pl_name: 'Kepler-8 b',
                  pl_orbper: 3.5225,
                  pl_rade: 15.87,
                  pl_bmasse: null,
                  pl_eqt: 1680,
                  disc_year: 2010,
                }],
                koi_objects: [{
                  kepoi_name: 'K00010.01',
                  kepler_name: 'Kepler-8 b',
                  disposition_label: 'Confirmed Planet',
                  koi_period: 3.5225,
                  koi_depth: 9145.7,
                }],
              },
              signal_matches: [{
                signal_id: 'BLS-1',
                outcome: 'EXACT_OR_STRONG_MATCH',
                user_summary: 'Matches a previously confirmed planet.',
                matched_object_id: 'K00010.01',
                matched_kepler_name: 'Kepler-8 b',
                disposition_label: 'Confirmed Planet',
              }],
              diagnostics: {
                odd_even: { available: false },
                secondary_eclipse: { available: false },
                transit_shape: { shape_class: 'U-shaped', v_shape_ratio: 1.14 },
                tpf_2d: { available: false, reason: 'No TPF' },
                preprocessing: { n_clean_cadences: 1905, baseline_days: 44.44 },
              },
              series: { folded_light_curve: [], bls_periodogram: [], detrended_light_curve: [], raw_light_curve: [] },
              plots: {},
              provenance: { data_source: 'Cached NASA MAST Kepler FITS' },
            },
          },
        },
      });
    });

    render(<RawLightCurveAnalyzer apiBaseUrl="http://localhost:5000" />);
    fireEvent.click(screen.getByRole('button', { name: /Analyze Star/i }));

    await waitFor(() => {
      expect(screen.getByText(/Possible Planet Signal/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/Matches a previously confirmed planet/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Kepler-8 b/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Mass:/)).toHaveTextContent(/Unavailable/);

    // Advanced Details collapsed by default, opens on click
    expect(screen.queryByText(/Technical Detection Telemetry/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /View Detailed Analysis/i }));
    expect(screen.getByText(/Technical Detection Telemetry/i)).toBeInTheDocument();
    expect(screen.getByText(/PLANETARY_TRANSIT_LIKE/)).toBeInTheDocument();
  });

  it('renders New Transit Signal Candidate and Archive Unavailable states honestly', async () => {
    mockedAxios.post = vi.fn().mockResolvedValueOnce({
      data: { status: 'accepted', job_id: 'job-456' },
    });
    mockedAxios.get = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith('/api/lightcurve/jobs')) {
        return Promise.resolve({ data: { status: 'success', jobs: [] } });
      }
      return Promise.resolve({
        data: {
          status: 'success',
          job: {
            job_id: 'job-456',
            status: 'COMPLETED',
            result: {
              kepid: 99999999,
              runtime_s: 1.0,
              detected_signals: [{ signal_id: 'BLS-1', detected_period_days: 5.2, measured_depth_ppm: 400, bls_snr: 9.0, observed_transits: 8 }],
              vetting: { assessment: 'INCONCLUSIVE', supporting_evidence: [], contradicting_evidence: [], cautions: [] },
              archive: { archive_status: 'no_records', confirmed_planets: [], koi_objects: [] },
              signal_matches: [{ signal_id: 'BLS-1', outcome: 'NO_KNOWN_MATCH', user_summary: 'No matching object was found.' }],
              diagnostics: {},
              series: {},
              plots: {},
              provenance: { data_source: 'NASA MAST' },
            },
          },
        },
      });
    });

    render(<RawLightCurveAnalyzer apiBaseUrl="http://localhost:5000" />);
    fireEvent.click(screen.getByRole('button', { name: /Analyze Star/i }));

    await waitFor(() => {
      expect(screen.getByText(/New Transit Signal Candidate/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No confirmed planets are currently listed/i)).toBeInTheDocument();
  });

  it('loads Analysis History, opens a saved analysis, and deletes with confirmation', async () => {
    mockedAxios.get = vi.fn().mockImplementation((url: string) => {
      if (url.endsWith('/api/lightcurve/jobs')) {
        return Promise.resolve({
          data: {
            status: 'success',
            jobs: [{
              job_id: 'hist-1',
              kepid: 11446443,
              target_key: 'kplr011446443',
              hostname: 'TrES-2',
              status: 'COMPLETED',
              created_at: '2026-12-26T01:30:00Z',
              n_signals: 1,
              assessment: 'PLANETARY_TRANSIT_LIKE',
              has_catalog_match: true,
              matched_object_id: 'K00001.01',
            }],
          },
        });
      }
      return Promise.resolve({
        data: {
          status: 'success',
          job: {
            job_id: 'hist-1',
            kepid: 11446443,
            status: 'COMPLETED',
            stage: 'Completed',
            result: {
              kepid: 11446443,
              hostname: 'TrES-2',
              runtime_s: 1.2,
              detected_signals: [{ signal_id: 'BLS-1', detected_period_days: 2.4704, measured_depth_ppm: 12571, bls_snr: 172.8, observed_transits: 18 }],
              vetting: { assessment: 'PLANETARY_TRANSIT_LIKE', supporting_evidence: [], contradicting_evidence: [], cautions: [] },
              archive: { archive_status: 'ok', confirmed_planets: [], koi_objects: [] },
              signal_matches: [{ signal_id: 'BLS-1', outcome: 'EXACT_OR_STRONG_MATCH', user_summary: 'Matches a previously confirmed planet.', matched_object_id: 'K00001.01', disposition_label: 'Confirmed Planet' }],
              diagnostics: {},
              series: {},
              plots: {},
              provenance: { data_source: 'Cached NASA MAST Kepler FITS' },
            },
          },
        },
      });
    });
    mockedAxios.delete = vi.fn().mockResolvedValueOnce({ data: { status: 'success', deleted: true } });

    render(<RawLightCurveAnalyzer apiBaseUrl="http://localhost:5000" />);
    await waitFor(() => {
      expect(screen.getByText(/Match: K00001.01/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /^Open$/i }));
    await waitFor(() => {
      expect(screen.getByText(/What did we find\?/i)).toBeInTheDocument();
    });
    expect(screen.getAllByText(/Possible Planet Signal/i).length).toBeGreaterThanOrEqual(2);

    fireEvent.click(screen.getByLabelText(/Delete KIC 11446443/i));
    fireEvent.click(screen.getByRole('button', { name: /^Confirm$/i }));
    await waitFor(() => {
      expect(screen.getByText(/No saved analyses yet/i)).toBeInTheDocument();
    });
  });
});
