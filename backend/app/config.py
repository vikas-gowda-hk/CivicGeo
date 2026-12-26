from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CIVICGEO_", extra="ignore")

    env: str = "development"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'civicgeo_dev.db'}"
    secret_key: str = "change-me-in-.env"  # overridden by CIVICGEO_SECRET_KEY
    access_token_minutes: int = 120
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_mb: int = 8
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # AI artefacts (produced by ai_ml/training, imported after Colab training)
    image_model_path: Path = BACKEND_DIR / "model_store" / "image_classifier.onnx"
    image_model_meta: Path = BACKEND_DIR / "model_store" / "image_classifier.json"
    nlp_model_path: Path = BACKEND_DIR / "model_store" / "nlp_classifier.joblib"
    jurisdiction_file: Path = BACKEND_DIR / "data" / "jurisdictions.json"

    # Decision thresholds. Defaults are conservative; tune with
    # ai_ml/evaluation/tune_thresholds.py on the validation split.
    image_accept_threshold: float = 0.80
    image_reject_threshold: float = 0.45
    text_accept_threshold: float = 0.55
    duplicate_radius_m: float = 60.0
    duplicate_window_days: int = 14

    rate_limit: str = "30/minute"
    rate_limit_enabled: bool = True

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
