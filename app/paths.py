"""Where everything lives. All of it is inside the repository folder."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
ENGINE_DIR = ROOT / "engine"
MODELS_DIR = ROOT / "models"
OUTPUTS = ROOT / "outputs"
RUNTIME = ROOT / ".runtime"
ENV_FILE = ROOT / ".env"
CONFIG = ROOT / "config.json"
ENGINE_LOG = ROOT / "engine.log"
MANIFEST = APP / "manifest.json"
