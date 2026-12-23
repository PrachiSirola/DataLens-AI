"""Application configuration loaded from environment variables."""

import httpx
from pydantic_settings import BaseSettings
from pathlib import Path
from typing import Optional


class Settings(BaseSettings):
    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    db_name: str = "datalensai"

    # Data directories
    data_dir: str = "./data"

    # Session
    session_cookie_name: str = "session_id"
    session_max_age: int = 86400 * 7  # 7 days

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"  # base URL used in password-reset links

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "datalens-sql"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_api_key: str = ""  # bearer token for a remote Ollama behind an authenticating proxy
    ollama_max_concurrency: int = 1  # calls in flight; the model host is shared with other projects
    ollama_queue_size: int = 20  # calls allowed to wait before new ones use the offline fallback

    # PDF limits, sized for a 512 MB backend
    pdf_max_pages: int = 300
    ocr_max_pages: int = 50  # scanned pages read per document

    # SMTP (Gmail)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_email: str = ""
    smtp_password: str = ""

    # Brevo HTTPS email API; used instead of SMTP when set (sender is smtp_email)
    brevo_api_key: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ollama_client_options(self, timeout: float) -> dict:
        """httpx.AsyncClient options for Ollama. Connecting fails fast so an offline host falls back quickly."""
        key = self.ollama_api_key.strip()
        return {
            "timeout": httpx.Timeout(timeout, connect=10.0),
            "headers": {"Authorization": f"Bearer {key}"} if key else {},
        }

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def duckdb_dir(self) -> Path:
        p = self.data_path / "duckdb"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def uploads_dir(self) -> Path:
        p = self.data_path / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
