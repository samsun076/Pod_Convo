"""install.sh, run with fakes for the Mac's own tools, curl and uv, in a throwaway HOME."""

import subprocess
from pathlib import Path

import pytest

INSTALL = Path(__file__).parent.parent / "install.sh"


@pytest.fixture
def mac(tmp_path):
    """A pretend Mac: Apple Silicon, macOS 15, no uv yet. Every faked command is logged."""
    home, bin = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bin.mkdir()
    log = tmp_path / "log"

    def fake(name: str, body: str) -> None:
        (bin / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n{body}\n')
        (bin / name).chmod(0o755)

    fake("sysctl", 'echo "$ARM64"')
    fake("sw_vers", 'echo "$MACOS"')
    # The uv installer: puts a fake uv in ~/.local/bin; that uv "installs" a fake pod-convo there too.
    fake("curl", f"""cat <<'EOS'
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/uv" <<'EOF'
#!/bin/sh
echo "uv $*" >> "{log}"
if [ "$1 $2" = "tool dir" ]; then echo "$HOME/.local/bin"; exit 0; fi
printf '#!/bin/sh\\necho "pod-convo $*" >> "{log}"\\n' > "$HOME/.local/bin/pod-convo"
chmod +x "$HOME/.local/bin/pod-convo"
EOF
chmod +x "$HOME/.local/bin/uv"
EOS""")

    def install(arm64="1", macos="15.5"):
        env = {"HOME": str(home), "PATH": f"{bin}:/usr/bin:/bin", "ARM64": arm64, "MACOS": macos,
               "POD_CONVO_SOURCE": "/src/Pod_Convo"}
        result = subprocess.run(["/bin/sh", str(INSTALL)], env=env, capture_output=True, text=True)
        result.log = log.read_text().splitlines() if log.exists() else []
        return result

    return install


def test_installs_uv_then_pod_convo_then_builds_the_launcher(mac):
    result = mac()
    assert result.returncode == 0, result.stderr
    run = [line for line in result.log if not line.startswith(("sysctl", "sw_vers"))]
    assert run[0] == "curl -LsSf https://astral.sh/uv/install.sh"
    assert "uv tool install --force --python 3.12 pod-convo @ /src/Pod_Convo" in run
    assert run[-1] == "pod-convo make-launcher"
    assert "Pod_Convo" in result.stdout


@pytest.mark.parametrize("arm64, macos, says", [
    ("0", "15.5", "Apple Silicon"),
    ("1", "14.7.1", "macOS 15"),
])
def test_an_unsupported_mac_gets_one_sentence_and_nothing_installed(mac, arm64, macos, says):
    result = mac(arm64=arm64, macos=macos)
    assert result.returncode != 0
    message = (result.stdout + result.stderr).strip()
    assert says in message and message.count("\n") == 0
    assert not [line for line in result.log if line.startswith(("curl", "uv", "pod-convo"))]


def test_uv_already_there_is_not_installed_again(mac, tmp_path):
    mac()  # first install brings uv
    again = mac()
    assert again.returncode == 0, again.stderr
    assert [line for line in again.log if line.startswith("curl")] == ["curl -LsSf https://astral.sh/uv/install.sh"]


def test_a_fresh_install_cant_pull_a_breaking_release_of_what_the_server_is_built_on():
    """`uv tool install` ignores uv.lock, so each library the server is built on has an upper bound. yt-dlp has none:
    the app keeps it up to date itself (YouTube changes all the time)."""
    import tomllib
    from packaging.requirements import Requirement

    listed = tomllib.loads((INSTALL.parent / "pyproject.toml").read_text())["project"]["dependencies"]
    found = {req.name: req for req in map(Requirement, listed)}
    assert {"fastapi", "starlette", "pydantic", "uvicorn"} <= found.keys()
    for name, req in found.items():
        if name == "yt-dlp":
            continue
        assert any(spec.operator in ("<", "==", "~=") for spec in req.specifier), f"{name} has no upper bound"
