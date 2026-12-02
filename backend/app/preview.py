import os
import secrets
from pathlib import Path
os.environ.setdefault("APP_SECRET", secrets.token_urlsafe(48))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/jeztech-preview.db")
os.environ.setdefault("APP_ENV", "production")
from .main import app
from fastapi.staticfiles import StaticFiles
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if not (dist / "index.html").exists():
    import subprocess
    subprocess.run(["npm", "run", "build"], cwd=dist.parent, check=True)
app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
