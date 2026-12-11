"""The repo's licence, and credit for everything Pod_Convo installs or ships."""

import json
import re
import tomllib
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
NOTICES = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def credited(name: str) -> bool:
    """A package is credited when its name appears in the notices in backticks."""
    names = {normalise(n) for n in re.findall(r"`([^`\s]+)`", NOTICES)}
    return normalise(name) in names


def runtime_packages(name: str = "pod-convo", extras=(), seen=None) -> set[str]:
    """Every installed package `pod-convo` needs to run (not test tools)."""
    seen = set() if seen is None else seen
    for line in distribution(name).requires or []:
        req = Requirement(line)
        envs = [{"extra": e} for e in extras] or [{"extra": ""}]
        if req.marker and not any(req.marker.evaluate(env) for env in envs):
            continue
        key = normalise(req.name)
        if key in seen:
            continue
        seen.add(key)
        runtime_packages(req.name, tuple(req.extras), seen)
    return seen


def test_the_repo_and_both_packages_say_mit():
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["license"] == "MIT"
    assert json.loads((ROOT / "web/package.json").read_text())["license"] == "MIT"


def test_every_python_package_pod_convo_installs_is_credited():
    missing = sorted(p for p in runtime_packages() if not credited(p))
    assert missing == []


def test_every_web_app_dependency_is_credited():
    deps = json.loads((ROOT / "web/package.json").read_text())["dependencies"]
    missing = sorted(d for d in deps if not credited(d))
    assert missing == []


def test_every_credited_python_package_names_its_licence():
    rows = re.findall(r"^\| `([^`]+)` \| [^|]+ \|([^|]*)\|$", NOTICES, re.M)
    assert rows
    blank = sorted(name for name, licence in rows if licence.strip() in ("", "None"))
    assert blank == []
