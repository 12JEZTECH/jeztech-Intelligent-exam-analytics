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
from fastapi.responses import HTMLResponse, FileResponse
@app.get("/connection-test", include_in_schema=False)
def connection_test():
    return HTMLResponse("<h1>JEZTECH server reachable</h1><p>HTML response successful.</p>", headers={"Cache-Control":"no-store"})
@app.get("/", include_in_schema=False)
def frontend_index():
    return FileResponse(dist / "index.html", headers={"Cache-Control":"no-store"})
app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
