from pathlib import Path
import sys

_ROOT_DIR = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _ROOT_DIR / "backend"
_BACKEND_APP_DIR = _BACKEND_DIR / "app"

if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

if str(_BACKEND_APP_DIR) not in __path__:
    __path__.append(str(_BACKEND_APP_DIR))

from app.main import app  # noqa: E402,F401
