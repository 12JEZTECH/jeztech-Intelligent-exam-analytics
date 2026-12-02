import os
import secrets
from pathlib import Path
os.environ.setdefault("APP_SECRET", secrets.token_urlsafe(48))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/jeztech-preview.db")
os.environ.setdefault("APP_ENV", "production")
from .main import app
from fastapi.staticfiles import StaticFiles
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
