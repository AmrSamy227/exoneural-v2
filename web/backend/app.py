#!/usr/bin/env python3
"""
ExoNeural Backend API
NASA Space Apps Challenge 2025
Team: ExoNeural

Flask API for exoplanet detection predictions using LightGBM model
"""

import os
# Prevent NumPy/SciPy/LightGBM OpenBLAS/OMP thread oversubscription on constrained CPUs (e.g. Render 0.1 CPU)
for _env_key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_env_key, "1")

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_jwt_extended import JWTManager, jwt_required, create_access_token
from marshmallow import Schema, fields, validate, ValidationError, EXCLUDE
from werkzeug.utils import secure_filename
import numpy as np
import pandas as pd
import joblib
import logging
import time
import uuid
from datetime import timedelta
from dotenv import load_dotenv

from lightcurve_service import LightCurveJobManager
from services.nasa_catalog_media import NasaCatalogMediaService

# Base directory of this backend module
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.abspath(os.path.join(BASE_DIR, '..', '..', 'Data'))

# Load environment variables
load_dotenv()

# Configure logging
log_level = os.getenv('LOG_LEVEL', 'INFO')
logging.basicConfig(
    level=getattr(logging, log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Security & Upload Configuration
IS_PRODUCTION = os.getenv('FLASK_ENV', 'development').lower() == 'production'
app.config['DEBUG'] = False if IS_PRODUCTION else os.getenv('FLASK_DEBUG', 'True').lower() == 'true'
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'jwt-secret-key-change-in-production')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_UPLOAD_MB', '50')) * 1024 * 1024

STORAGE_DIR = os.getenv('STORAGE_DIR') or os.getenv('EXONEURAL_STORAGE_DIR')
UPLOADS_DIR = os.getenv(
    'UPLOADS_DIR',
    os.path.join(STORAGE_DIR, 'uploads') if STORAGE_DIR else os.path.join(BASE_DIR, 'uploads'),
)
os.makedirs(UPLOADS_DIR, exist_ok=True)

@app.errorhandler(413)
def payload_too_large(e):
    return jsonify({
        "status": "error",
        "error": "Uploaded file exceeds the maximum allowed size (50 MB)."
    }), 413

# Initialize extensions
jwt = JWTManager(app)

# Configure CORS based on environment (no wildcard in production)
raw_cors_origins = os.getenv(
    'CORS_ORIGINS',
    'http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173'
)
cors_origins = [origin.strip().rstrip('/') for origin in raw_cors_origins.split(',') if origin.strip() and origin.strip() != '*']
cors_origin_regex = os.getenv('CORS_ORIGIN_REGEX', '').strip()
allowed_origins = list(cors_origins)
if cors_origin_regex:
    import re
    allowed_origins.append(re.compile(cors_origin_regex))

CORS(
    app,
    resources={r"/*": {"origins": allowed_origins}},
    methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
    supports_credentials=True,
)

# Rate limiting (Flask-Limiter 3.x requires key_func as first/keyword argument)
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=[f"{os.getenv('RATE_LIMIT_PER_MINUTE', '60')} per minute"]
)

@app.errorhandler(429)
def ratelimit_handler(e):
    return jsonify({
        "error": "Rate limit exceeded. Please wait and try again.",
        "status": "error",
        "details": str(e.description)
    }), 429

class ExoplanetPredictor:
    """
    LightGBM model for exoplanet detection with 31 features
    Matches your ML engineer's trained model exactly
    """

    def __init__(self):
        self.model = None
        self.scaler = None
        self.imputer = None
        self.model_loaded = False
        self.load_models()

        # Class names matching your notebook
        self.class_names = ["False Positive", "Candidate Exoplanet", "Confirmed Exoplanet"]

        # Expected feature columns in the correct order
        self.feature_columns = [
            'koi_period', 'koi_prad', 'koi_sma', 'koi_incl', 'koi_teq',
            'koi_insol', 'koi_impact', 'koi_duration', 'koi_depth', 'koi_dor',
            'koi_eccen', 'koi_ror', 'koi_steff', 'koi_slogg', 'koi_smet',
            'koi_srad', 'koi_smass', 'koi_srho', 'koi_num_transits', 'koi_count',
            'koi_model_snr', 'koi_fpflag_nt', 'koi_fpflag_ss', 'koi_fpflag_co',
            'koi_fpflag_ec', 'planet_star_radius_ratio', 'period_duration_ratio',
            'star_density_proxy', 'insol_teq_ratio', 'signal_strength', 'total_fp_flags'
        ]

    def _resolve_path(self, env_var, default_filename):
        raw_path = os.getenv(env_var, default_filename)
        if os.path.isabs(raw_path):
            return raw_path
        return os.path.abspath(os.path.join(BASE_DIR, raw_path))

    def load_models(self):
        """Load the LightGBM model and preprocessing objects"""
        try:
            t0 = time.perf_counter()
            model_path = self._resolve_path("MODEL_PATH", "exoplanet_model_multiclass.pkl")
            scaler_path = self._resolve_path("SCALER_PATH", "scaler.pkl")
            imputer_path = self._resolve_path("IMPUTER_PATH", "imputer.pkl")

            if os.path.exists(model_path):
                self.model = joblib.load(model_path)
                logger.info(f"✅ LightGBM model loaded successfully from {model_path}")

                # Try to load scaler and imputer if they exist
                if os.path.exists(scaler_path):
                    self.scaler = joblib.load(scaler_path)
                    logger.info(f"✅ Scaler loaded successfully from {scaler_path}")

                if os.path.exists(imputer_path):
                    self.imputer = joblib.load(imputer_path)
                    # Backfill _fill_dtype / _fit_dtype for cross-version scikit-learn pickle compatibility (e.g. 1.7.x -> 1.8.x)
                    if not hasattr(self.imputer, "_fill_dtype"):
                        self.imputer._fill_dtype = getattr(
                            self.imputer, "_fit_dtype", np.dtype("float64")
                        )
                    if not hasattr(self.imputer, "_fit_dtype"):
                        self.imputer._fit_dtype = self.imputer._fill_dtype
                    logger.info(f"✅ Imputer loaded successfully from {imputer_path}")

                self.model_loaded = True
                logger.info(f"⏱️ Model initialization completed in {(time.perf_counter() - t0)*1000:.2f} ms")
            else:
                logger.warning(f"⚠️ Model file {model_path} not found")
                self.model_loaded = False
        except Exception as e:
            logger.error(f"❌ Error loading models: {str(e)}")
            self.model_loaded = False

    def calculate_derived_features(self, data):
        """
        Calculate the 6 engineered features from the 25 input features
        Matches the feature engineering in Notebook/ExoNeural.ipynb
        """
        try:
            eps = 1e-10
            # planet_star_radius_ratio = koi_prad / (koi_srad + 1e-10)
            data['planet_star_radius_ratio'] = data['koi_prad'] / (data['koi_srad'] + eps)

            # period_duration_ratio = koi_period / (koi_duration + 1e-10)
            data['period_duration_ratio'] = data['koi_period'] / (data['koi_duration'] + eps)

            # star_density_proxy = koi_smass / (koi_srad ** 3 + 1e-10)
            data['star_density_proxy'] = data['koi_smass'] / (data['koi_srad'] ** 3 + eps)

            # insol_teq_ratio = koi_insol / (koi_teq + 1e-10)
            data['insol_teq_ratio'] = data['koi_insol'] / (data['koi_teq'] + eps)

            # signal_strength = koi_depth * koi_duration (matches ExoNeural.ipynb & scaler.pkl)
            data['signal_strength'] = data['koi_depth'] * data['koi_duration']

            # total_fp_flags = sum of all false positive flags
            data['total_fp_flags'] = (
                data['koi_fpflag_nt'].fillna(0) +
                data['koi_fpflag_ss'].fillna(0) +
                data['koi_fpflag_co'].fillna(0) +
                data['koi_fpflag_ec'].fillna(0)
            )

            return data
        except Exception as e:
            logger.error(f"Error calculating derived features: {str(e)}")
            raise

    def _preprocess(self, df):
        """Compute derived features, impute missing values, and scale features preserving column names."""
        df = self.calculate_derived_features(df)
        df = df[self.feature_columns]

        if self.imputer is not None:
            if not hasattr(self.imputer, "_fill_dtype"):
                self.imputer._fill_dtype = getattr(self.imputer, "_fit_dtype", np.dtype("float64"))
            df = pd.DataFrame(
                self.imputer.transform(df),
                columns=self.feature_columns,
                index=df.index
            )

        if self.scaler is not None:
            df_scaled = pd.DataFrame(
                self.scaler.transform(df),
                columns=self.feature_columns,
                index=df.index
            )
        else:
            df_scaled = df

        return df_scaled

    def _format_result(self, prediction_idx, probabilities):
        prediction_idx = int(prediction_idx)
        return {
            "prediction": self.class_names[prediction_idx],
            "confidence": round(float(probabilities[prediction_idx]), 4),
            "raw_prediction": prediction_idx,
            "probabilities": {
                "false_positive": round(float(probabilities[0]), 4),
                "candidate": round(float(probabilities[1]), 4),
                "confirmed": round(float(probabilities[2]), 4)
            }
        }

    def predict(self, input_data):
        """
        Main prediction method
        Expects a dictionary with all 25 parameters
        """
        try:
            if not self.model_loaded or self.model is None:
                return {
                    "prediction": "Error",
                    "confidence": 0.0,
                    "error": "Model not loaded. Please ensure model files exist."
                }

            df = pd.DataFrame([input_data])
            df_scaled = self._preprocess(df)

            prediction = int(self.model.predict(df_scaled)[0])
            probabilities = self.model.predict_proba(df_scaled)[0]

            return self._format_result(prediction, probabilities)

        except Exception as e:
            logger.error(f"Prediction error: {str(e)}")
            return {
                "prediction": "Error",
                "confidence": 0.0,
                "error": str(e)
            }

    def predict_batch(self, items):
        """
        Vectorized batch prediction for multiple exoplanet candidates.
        """
        if not self.model_loaded or self.model is None:
            raise RuntimeError("Model not loaded. Please ensure model files exist.")

        df = pd.DataFrame(items)
        df_scaled = self._preprocess(df)

        predictions = self.model.predict(df_scaled)
        all_probabilities = self.model.predict_proba(df_scaled)

        results = []
        for i, (pred, probs) in enumerate(zip(predictions, all_probabilities)):
            res = self._format_result(pred, probs)
            res['row_index'] = i
            results.append(res)
        return results

# Input validation schemas
class PredictionSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    koi_period = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.01, max=200000))
    koi_prad = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.01, max=250000))
    koi_sma = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.001, max=200))
    koi_incl = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0, max=180))
    koi_teq = fields.Float(required=True, allow_none=True, validate=validate.Range(min=10, max=20000))
    koi_insol = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.0, max=20000000))
    koi_impact = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0, max=150))
    koi_duration = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.01, max=200))
    koi_depth = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.0, max=2000000))
    koi_dor = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.1, max=10000))
    koi_eccen = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0, max=1))
    koi_ror = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.0001, max=100))
    koi_steff = fields.Float(required=True, allow_none=True, validate=validate.Range(min=1500, max=20000))
    koi_slogg = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0, max=7))
    koi_smet = fields.Float(required=True, allow_none=True, validate=validate.Range(min=-5, max=2))
    koi_srad = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.05, max=300))
    koi_smass = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.05, max=10))
    koi_srho = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.0001, max=1000))
    koi_num_transits = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0, max=5000))
    koi_count = fields.Float(required=True, allow_none=True, validate=validate.Range(min=1, max=20))
    koi_model_snr = fields.Float(required=True, allow_none=True, validate=validate.Range(min=0.0, max=20000))
    koi_fpflag_nt = fields.Integer(required=True, allow_none=True, validate=validate.Range(min=0, max=1))
    koi_fpflag_ss = fields.Integer(required=True, allow_none=True, validate=validate.Range(min=0, max=1))
    koi_fpflag_co = fields.Integer(required=True, allow_none=True, validate=validate.Range(min=0, max=1))
    koi_fpflag_ec = fields.Integer(required=True, allow_none=True, validate=validate.Range(min=0, max=1))

class BatchPredictionSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    data = fields.List(fields.Nested(PredictionSchema), required=True, validate=validate.Length(min=1, max=100))

# Initialize the predictor & async light-curve job manager
predictor = ExoplanetPredictor()
lc_job_manager = LightCurveJobManager()
nasa_media_service = NasaCatalogMediaService()


class LightCurveAnalyzeSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    kepid = fields.Integer(required=True, validate=validate.Range(min=1, max=999999999))
    force_refresh = fields.Boolean(load_default=False)

@app.route('/', methods=['GET'])
@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "ExoNeural API",
        "version": "2.0.0",
        "team": "ExoNeural Team - NASA Space Apps Challenge 2025",
        "model_loaded": predictor.model_loaded
    })

@app.route('/datasets', methods=['GET'])
def list_datasets():
    """Report available NASA Exoplanet Archive datasets in Data/."""
    datasets = []
    if os.path.isdir(DATA_DIR):
        for fname in sorted(os.listdir(DATA_DIR)):
            if fname.lower().endswith('.csv'):
                fpath = os.path.join(DATA_DIR, fname)
                datasets.append({
                    "filename": fname,
                    "size_bytes": os.path.getsize(fpath),
                    "active_in_training": fname == "Kepler.csv",
                })
    return jsonify({"status": "success", "data_dir": DATA_DIR, "datasets": datasets})

@app.route('/predict', methods=['POST'])
@limiter.limit("10 per minute")
def predict_exoplanet():
    """
    Predict exoplanet classification from 25 input parameters
    """
    try:
        if not request.is_json:
            return jsonify({"error": "Request must be JSON", "status": "error"}), 400

        data = request.get_json()
        
        # Validate input using Marshmallow schema
        try:
            validated_data = PredictionSchema().load(data)
        except ValidationError as err:
            return jsonify({
                "error": "Validation error",
                "details": err.messages,
                "status": "error"
            }), 400

        # Make prediction
        t0 = time.perf_counter()
        result = predictor.predict(validated_data)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        if result.get("prediction") == "Error":
            status_code = 503 if not predictor.model_loaded else 500
            result.update({
                "status": "error",
                "inference_ms": elapsed_ms,
                "timestamp": pd.Timestamp.now().isoformat()
            })
            return jsonify(result), status_code

        # Add metadata
        result.update({
            "status": "success",
            "model_version": "ExoNeural-v2.0",
            "inference_ms": elapsed_ms,
            "timestamp": pd.Timestamp.now().isoformat()
        })

        logger.info(f"Prediction completed in {elapsed_ms} ms for request from {get_remote_address()}")
        return jsonify(result)

    except Exception as e:
        logger.error(f"Unexpected error in predict_exoplanet: {str(e)}")
        return jsonify({
            "error": "Internal server error",
            "status": "error",
            "details": "An unexpected error occurred"
        }), 500

@app.route('/batch_predict', methods=['POST'])
@limiter.limit("5 per minute")
def batch_predict():
    """
    Batch prediction for multiple exoplanet candidates
    """
    try:
        if not request.is_json:
            return jsonify({"error": "Request must be JSON", "status": "error"}), 400

        data = request.get_json()
        
        # Validate input using Marshmallow schema
        try:
            validated_data = BatchPredictionSchema().load(data)
        except ValidationError as err:
            return jsonify({
                "error": "Validation error",
                "details": err.messages,
                "status": "error"
            }), 400

        if not predictor.model_loaded or predictor.model is None:
            return jsonify({
                "error": "Model not loaded. Please ensure model files exist.",
                "status": "error"
            }), 503

        t0 = time.perf_counter()
        results = predictor.predict_batch(validated_data['data'])
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        logger.info(f"Batch prediction completed: {len(results)} items processed in {elapsed_ms} ms")
        return jsonify({
            "status": "success",
            "results": results,
            "total_processed": len(results),
            "inference_ms": elapsed_ms
        })

    except Exception as e:
        logger.error(f"Batch prediction error: {str(e)}")
        return jsonify({"error": "Internal server error", "status": "error"}), 500


@app.route('/api/lightcurve/analyze', methods=['POST'])
@limiter.limit("20 per minute")
def start_lightcurve_analysis():
    """
    Start an asynchronous raw light-curve detection & Phase 5.2 vetting job
    from a Kepler KIC ID (JSON) or an uploaded FITS file (multipart/form-data).
    """
    try:
        if 'file' in request.files:
            uploaded = request.files['file']
            if not uploaded or not uploaded.filename:
                return jsonify({"status": "error", "error": "Empty FITS file upload"}), 400
            fname = secure_filename(uploaded.filename)
            if not (fname.endswith('.fits') or fname.endswith('.fits.gz')):
                return jsonify({"status": "error", "error": "Only .fits or .fits.gz files are supported"}), 400
            upload_dir = os.path.join(UPLOADS_DIR, str(uuid.uuid4()))
            os.makedirs(upload_dir, exist_ok=True)
            dest = os.path.abspath(os.path.join(upload_dir, fname))
            if not dest.startswith(os.path.abspath(upload_dir) + os.sep):
                return jsonify({"status": "error", "error": "Invalid upload filename"}), 400
            uploaded.save(dest)
            job = lc_job_manager.submit_fits_upload_job([dest], label=fname)
            return jsonify({"status": "accepted", **job}), 202

        if not request.is_json:
            return jsonify({"status": "error", "error": "Request must be JSON with kepid or multipart FITS file"}), 400

        payload = request.get_json()
        try:
            validated = LightCurveAnalyzeSchema().load(payload)
        except ValidationError as err:
            return jsonify({"status": "error", "error": "Validation error", "details": err.messages}), 400

        job = lc_job_manager.submit_kic_job(
            kepid=validated['kepid'],
            force_refresh=validated['force_refresh'],
        )
        return jsonify({"status": "accepted", **job}), 202
    except Exception as exc:
        logger.error(f"Error starting light-curve analysis: {exc}")
        return jsonify({"status": "error", "error": "Failed to start light-curve analysis"}), 500


@app.route('/api/lightcurve/jobs', methods=['GET'])
def list_lightcurve_jobs():
    jobs = lc_job_manager.list_jobs(limit=20)
    return jsonify({"status": "success", "jobs": jobs})


@app.route('/api/lightcurve/jobs/<job_id>', methods=['GET'])
def get_lightcurve_job(job_id):
    job = lc_job_manager.get_job(job_id)
    if not job:
        return jsonify({"status": "error", "error": f"Job {job_id} not found"}), 404
    return jsonify({"status": "success", "job": job})


@app.route('/api/lightcurve/jobs/<job_id>', methods=['DELETE'])
def delete_lightcurve_job(job_id):
    deleted = lc_job_manager.delete_job(job_id)
    if not deleted:
        return jsonify({"status": "error", "error": f"Job {job_id} not found"}), 404
    return jsonify({"status": "success", "deleted": True, "job_id": job_id})


@app.route('/archive/target/<int:kepid>', methods=['GET'])
def get_archive_target(kepid):
    """Query NASA Exoplanet Archive (cumulative + pscomppars) for a Kepler KIC ID."""
    if kepid <= 0 or kepid > 999999999:
        return jsonify({"status": "error", "error": "KIC ID must be between 1 and 999999999"}), 400
    force_refresh = request.args.get('refresh', 'false').lower() == 'true'
    archive = lc_job_manager.archive_service.get_target_archive(kepid, force_refresh=force_refresh)
    http_code = 503 if archive.get("archive_status") == "unavailable" else 200
    return jsonify({"status": "success" if http_code == 200 else "error", **archive}), http_code


@app.route('/api/catalog/media/<path:planet_name>', methods=['GET'])
def get_nasa_catalog_media(planet_name):
    """Discover official NASA Exoplanet Catalog image and Eyes 3D link for a confirmed planet."""
    media = nasa_media_service.get_planet_media(planet_name)
    return jsonify({"status": "success", "media": media})


@app.route('/api/lightcurve/plots/<job_id>/<plot_name>', methods=['GET'])
def get_lightcurve_plot(job_id, plot_name):
    safe_job = secure_filename(job_id)
    safe_plot = secure_filename(plot_name)
    if not safe_plot.endswith('.png'):
        return jsonify({"status": "error", "error": "Invalid plot filename"}), 400
    plot_dir = os.path.join(lc_job_manager.jobs_output_dir, safe_job)
    if not os.path.exists(os.path.join(plot_dir, safe_plot)):
        return jsonify({"status": "error", "error": "Plot not found"}), 404
    return send_from_directory(plot_dir, safe_plot, mimetype='image/png')

if __name__ == '__main__':
    # Get configuration from environment variables (for local development; production uses Gunicorn)
    debug_mode = False if IS_PRODUCTION else os.getenv('FLASK_DEBUG', 'True').lower() == 'true'
    host = os.getenv('API_HOST', '0.0.0.0')
    port = int(os.getenv('PORT', os.getenv('API_PORT', '5000')))
    
    logger.info("🚀 Starting ExoNeural API server...")
    logger.info(f"📊 Model loaded: {predictor.model_loaded}")
    logger.info(f"🌍 Environment: {os.getenv('FLASK_ENV', 'development')}")
    logger.info(f"🔧 Debug mode: {debug_mode}")
    logger.info(f"🌐 Server: {host}:{port}")
    
    app.run(debug=debug_mode, host=host, port=port, use_reloader=False, threaded=True)
