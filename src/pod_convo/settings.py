"""settings.json: everything small. Lives in ~/Library/Application Support/Pod_Convo/."""

import json
from pathlib import Path

DEFAULT_DIR = Path.home() / "Library" / "Application Support" / "Pod_Convo"
DEFAULT_EPISODE_FOLDER = Path.home() / "Pod_Convo"


def episode_folder(settings_dir: Path) -> Path:
    """The root folder that holds every Show's Episodes (`episode_folder` in settings.json)."""
    try:
        settings = json.loads((settings_dir / "settings.json").read_text())
    except (OSError, ValueError):
        settings = {}
    folder = settings.get("episode_folder")
    return Path(folder).expanduser() if folder else DEFAULT_EPISODE_FOLDER


def read(settings_dir: Path) -> dict:
    try:
        settings = json.loads((settings_dir / "settings.json").read_text())
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def save(settings_dir: Path, **changes) -> None:
    """Change some keys in settings.json, keeping the rest."""
    settings_dir.mkdir(parents=True, exist_ok=True)
    temp = settings_dir / ".settings.json.tmp"
    temp.write_text(json.dumps(read(settings_dir) | changes, indent=2))
    temp.replace(settings_dir / "settings.json")
