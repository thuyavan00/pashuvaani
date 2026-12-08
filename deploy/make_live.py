"""Build deploy/live/: a ready-to-push repo for the live demo on Render, with a snapshot of the local data.

    uv run python deploy/make_live.py

The snapshot includes the real database, voice notes and photos from data/, so they become visible on
the live demo. API keys are NOT copied: Render asks for them when you create the service.
"""
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deploy" / "live"

OUT.mkdir(parents=True, exist_ok=True)
for p in OUT.iterdir():               # refresh everything except the repo's own .git
    if p.name != ".git":
        shutil.rmtree(p) if p.is_dir() else p.unlink()
ign = shutil.ignore_patterns("__pycache__", "*.pyc")
shutil.copytree(ROOT / "app", OUT / "app", ignore=ign)
shutil.copytree(ROOT / "web", OUT / "web", ignore=ign)
for f in ("pyproject.toml", "uv.lock", "README.md"):
    shutil.copy2(ROOT / f, OUT / f)
shutil.copy2(ROOT / "deploy" / "Dockerfile.live", OUT / "Dockerfile")
shutil.copy2(ROOT / "deploy" / "render.yaml", OUT / "render.yaml")
(OUT / ".dockerignore").write_text(".git\n**/__pycache__\n*.pyc\n")
(OUT / ".gitignore").write_text("__pycache__/\n*.pyc\n.env\n")

# data: a consistent copy of the database (safe while the app is running) + all media
src = ROOT / "data"
(OUT / "data").mkdir()
with sqlite3.connect(src / "pashuvaani.db") as a, sqlite3.connect(OUT / "data" / "pashuvaani.db") as b:
    a.backup(b)
b = sqlite3.connect(OUT / "data" / "pashuvaani.db")
b.execute("PRAGMA journal_mode=DELETE"); b.execute("VACUUM"); b.close()
if (src / "media").exists():
    shutil.copytree(src / "media", OUT / "data" / "media")
if (src / "demo_state.json").exists():
    shutil.copy2(src / "demo_state.json", OUT / "data" / "demo_state.json")

assert not any(p.name == ".env" for p in OUT.rglob("*")), "no .env in the live repo"
files = [p for p in OUT.rglob("*") if p.is_file() and ".git" not in p.parts]
print(f"deploy/live ready: {len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB")
