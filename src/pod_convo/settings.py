"""settings.json: everything small. Lives in ~/Library/Application Support/Pod_Convo/."""

import json
import threading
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


_saving = threading.Lock()  # background downloads and requests may save at once


def save(settings_dir: Path, **changes) -> None:
    """Change some keys in settings.json, keeping the rest."""
    with _saving:
        settings_dir.mkdir(parents=True, exist_ok=True)
        temp = settings_dir / ".settings.json.tmp"
        temp.write_text(json.dumps(read(settings_dir) | changes, indent=2))
        temp.replace(settings_dir / "settings.json")


LOOKS = ("system", "light", "dark")  # Settings › Look
QUALITIES = ("fast", "best")  # Settings › Transcript
# The four AIs (spec §8), in the order Settings shows them. Only "claude" is built so far.
AIS = {"claude": "Claude (my login)", "codex": "Codex (my login)",
       "claude_api": "Claude (API key)", "openai_api": "OpenAI (API key)"}
RECOMMENDED = {"id": "recommended", "name": "Recommended"}  # the AI's own default: no model is passed
# Model choices per AI, "Recommended" first. For Claude the ids are what `claude --model` takes.
MODELS = {"claude": [RECOMMENDED, {"id": "opus", "name": "Opus"}, {"id": "sonnet", "name": "Sonnet"},
                     {"id": "haiku", "name": "Haiku"}]}


def models(ai: str) -> list[dict]:
    return MODELS.get(ai, [RECOMMENDED])


def model(settings_dir: Path, ai: str) -> str:
    """The model picked for an AI ("recommended" unless the user picked another one it has)."""
    picked = (read(settings_dir).get("models") or {}).get(ai)
    return picked if any(m["id"] == picked for m in models(ai)) else RECOMMENDED["id"]
