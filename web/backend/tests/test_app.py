import pytest
import json
from app import app, predictor

@pytest.fixture
def client():
    """Create a test client for the Flask application."""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def sample_prediction_data():
    """Sample data for testing predictions."""
    return {
        'koi_period': 41.749,
        'koi_prad': 2.94,
        'koi_sma': 0.228,
        'koi_incl': 89.77,
        'koi_teq': 486.0,
        'koi_insol': 13.22,
        'koi_impact': 0.226,
        'koi_duration': 5.6098,
        'koi_depth': 1055.4,
        'koi_dor': 57.11,
        'koi_eccen': 0.0,
        'koi_ror': 0.029414,
        'koi_steff': 5506.0,
        'koi_slogg': 4.473,
        'koi_smet': 0.04,
        'koi_srad': 0.914,
        'koi_smass': 0.904,
        'koi_srho': 2.02141,
        'koi_num_transits': 34.0,
        'koi_count': 3,
        'koi_model_snr': 95.0,
        'koi_fpflag_nt': 0,
        'koi_fpflag_ss': 0,
        'koi_fpflag_co': 0,
        'koi_fpflag_ec': 0
    }

class TestHealthCheck:
    def test_health_check(self, client):
        """Test the health check endpoint."""
        response = client.get('/')
        assert response.status_code == 200
        
        data = json.loads(response.data)
        assert data['status'] == 'healthy'
        assert data['service'] == 'ExoNeural API'
        assert 'model_loaded' in data

class TestPrediction:
    def test_predict_success(self, client, sample_prediction_data):
        """Test successful prediction."""
        response = client.post('/predict', 
                             data=json.dumps(sample_prediction_data),
                             content_type='application/json')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert 'prediction' in data
        assert 'confidence' in data

    def test_predict_missing_fields(self, client):
        """Test prediction with missing required fields."""
        incomplete_data = {'koi_period': 41.749}  # Missing other fields
        
        response = client.post('/predict',
                             data=json.dumps(incomplete_data),
                             content_type='application/json')
        
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['status'] == 'error'
        assert 'Validation error' in data['error']

    def test_predict_invalid_data(self, client):
        """Test prediction with invalid data types."""
        invalid_data = {
            'koi_period': 'not_a_number',  # Should be float
            'koi_prad': 2.94,
            # ... other fields would be missing too
        }
        
        response = client.post('/predict',
                         data=json.dumps(invalid_data),
                         content_type='application/json')
        
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['status'] == 'error'

    def test_predict_out_of_range_values(self, client):
        """Test prediction with values outside valid ranges."""
        out_of_range_data = {
            'koi_period': -1,  # Should be positive
            'koi_prad': 2.94,
            # ... other fields
        }
        
        response = client.post('/predict',
                             data=json.dumps(out_of_range_data),
                             content_type='application/json')
        
        assert response.status_code == 400

    def test_predict_non_json_request(self, client):
        """Test prediction with non-JSON request."""
        response = client.post('/predict', data='not json')
        assert response.status_code == 400

class TestBatchPrediction:
    def test_batch_predict_success(self, client, sample_prediction_data):
        """Test successful batch prediction."""
        batch_data = {
            'data': [sample_prediction_data, sample_prediction_data]
        }
        
        response = client.post('/batch_predict',
                             data=json.dumps(batch_data),
                             content_type='application/json')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'success'
        assert len(data['results']) == 2

    def test_batch_predict_empty_data(self, client):
        """Test batch prediction with empty data array."""
        batch_data = {'data': []}
        
        response = client.post('/batch_predict',
                             data=json.dumps(batch_data),
                             content_type='application/json')
        
        assert response.status_code == 400

    def test_batch_predict_too_many_items(self, client, sample_prediction_data):
        """Test batch prediction with too many items."""
        batch_data = {
            'data': [sample_prediction_data] * 101  # Exceeds limit of 100
        }
        
        response = client.post('/batch_predict',
                             data=json.dumps(batch_data),
                             content_type='application/json')
        
        assert response.status_code == 400

class TestModelLoading:
    def test_model_initialization(self):
        """Test that the model initializes properly."""
        assert predictor is not None
        assert predictor.model_loaded is True
        assert predictor.model is not None
        assert predictor.scaler is not None
        assert predictor.imputer is not None


class TestAuditRegressions:
    def test_health_alias_and_datasets(self, client):
        resp = client.get('/health')
        assert resp.status_code == 200
        assert resp.get_json()['model_loaded'] is True

        ds_resp = client.get('/datasets')
        assert ds_resp.status_code == 200
        ds_data = ds_resp.get_json()
        assert ds_data['status'] == 'success'
        filenames = {d['filename'] for d in ds_data['datasets']}
        assert {'Kepler.csv', 'K2.csv', 'TESS.csv'}.issubset(filenames)

    def test_predict_accepts_frontend_metadata_and_null_imputation(self, client, sample_prediction_data):
        payload = {
            **sample_prediction_data,
            'koi_smet': None,
            'model_name': 'LightGBM',
            'n_estimators': 500,
            'max_depth': 6,
            'learning_rate': 0.03,
        }
        resp = client.post('/predict', data=json.dumps(payload), content_type='application/json')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['status'] == 'success'
        assert data['prediction'] in ['False Positive', 'Candidate Exoplanet', 'Confirmed Exoplanet']
        assert 'inference_ms' in data

    def test_predict_real_nasa_kepler_rows(self, client):
        import os, pandas as pd
        kepler_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'Data', 'Kepler.csv'))
        df = pd.read_csv(kepler_path, comment='#', low_memory=False)
        cols = [
            'koi_period', 'koi_prad', 'koi_sma', 'koi_incl', 'koi_teq',
            'koi_insol', 'koi_impact', 'koi_duration', 'koi_depth', 'koi_dor',
            'koi_eccen', 'koi_ror', 'koi_steff', 'koi_slogg', 'koi_smet',
            'koi_srad', 'koi_smass', 'koi_srho', 'koi_num_transits', 'koi_count',
            'koi_model_snr', 'koi_fpflag_nt', 'koi_fpflag_ss', 'koi_fpflag_co',
            'koi_fpflag_ec'
        ]
        samples = []
        for disp in ['CONFIRMED', 'CANDIDATE', 'FALSE POSITIVE']:
            row = df[df['koi_disposition'] == disp].iloc[0][cols]
            item = {k: (None if pd.isna(v) else (int(v) if 'fpflag' in k else float(v))) for k, v in row.items()}
            samples.append(item)

        resp = client.post('/batch_predict', data=json.dumps({'data': samples}), content_type='application/json')
        assert resp.status_code == 200
        res = resp.get_json()
        assert res['total_processed'] == 3
        assert res['results'][0]['prediction'] == 'Confirmed Exoplanet'
        assert res['results'][2]['prediction'] == 'False Positive'

    def test_predict_returns_503_when_model_unloaded(self, client, sample_prediction_data, monkeypatch):
        monkeypatch.setattr(predictor, 'model_loaded', False)
        resp = client.post('/predict', data=json.dumps(sample_prediction_data), content_type='application/json')
        assert resp.status_code == 503
        data = resp.get_json()
        assert data['status'] == 'error'

    def test_concurrent_predict_requests(self, sample_prediction_data):
        from concurrent.futures import ThreadPoolExecutor
        from app import limiter
        limiter.reset()

        def call_once(_):
            with app.test_client() as c:
                r = c.post('/predict', data=json.dumps(sample_prediction_data), content_type='application/json')
                data = r.get_json() or {}
                return r.status_code, data.get('prediction')

        with ThreadPoolExecutor(max_workers=4) as ex:
            outcomes = list(ex.map(call_once, range(6)))
        assert all(code == 200 and pred == 'Confirmed Exoplanet' for code, pred in outcomes)

    def test_predict_handles_imputer_without_fill_dtype(self, client, sample_prediction_data, monkeypatch):
        if predictor.imputer is not None and hasattr(predictor.imputer, '_fill_dtype'):
            monkeypatch.delattr(predictor.imputer, '_fill_dtype')
        resp = client.post('/predict', data=json.dumps(sample_prediction_data), content_type='application/json')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['status'] == 'success'
        assert data['prediction'] == 'Confirmed Exoplanet'
