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
