"""The speaker-labels slot: the app downloads the Swift helper (a fake one, from a local web server standing in
for GitHub), checks its checksum, keeps it in Application Support and runs it."""

import hashlib
import http.server
import io
import subprocess
import tarfile
import threading
import wave

import pytest

from pod_convo import speakers
from pod_convo.speech import EngineFailed


def fake_helper(script: str) -> bytes:
    """A release file like CI makes: a .tar.gz holding `pod-convo-speakers` (here a shell script)."""
    data = script.encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        info = tarfile.TarInfo("pod-convo-speakers")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@pytest.fixture
def github():
    """A local web server for release files. `github.files[path] = bytes`; `github.hits` counts downloads;
    `github.short = True` sends only half of each file, then hangs up."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            server.hits += 1
            body = server.files.get(self.path)
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[:len(body) // 2] if server.short else body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.files, server.hits, server.short = {}, 0, False
    server.base = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def release(github, script="#!/bin/sh\n", sha256=None) -> speakers.Release:
    body = fake_helper(script)
    github.files["/helper-v9.9.9/helper.tar.gz"] = body
    return speakers.Release("9.9.9", f"{github.base}/helper-v9.9.9/helper.tar.gz",
                            sha256 or hashlib.sha256(body).hexdigest())


def test_the_helper_is_downloaded_checked_and_kept_in_application_support(github, settings_dir):
    helper = speakers.helper(settings_dir, release(github))

    assert helper.is_relative_to(settings_dir)
    assert subprocess.run([helper]).returncode == 0  # it runs
    quarantine = subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", helper], capture_output=True)
    assert quarantine.returncode != 0  # not quarantined, so Gatekeeper never asks


def test_a_download_that_isnt_the_pinned_file_is_refused_and_not_kept(github, settings_dir):
    with pytest.raises(speakers.HelperDownloadFailed):
        speakers.helper(settings_dir, release(github, sha256="0" * 64))

    assert not list((settings_dir / "helper").rglob("pod-convo-speakers"))


def test_a_kept_helper_is_not_downloaded_again(github, settings_dir):
    pinned = release(github)
    first = speakers.helper(settings_dir, pinned)

    assert speakers.helper(settings_dir, pinned) == first
    assert github.hits == 1


LABELS = ('{"model": "nemotron-3-offline", "speakers": ["S1", "S2"], "turns": ['
          '{"start": 0.0, "end": 4.2, "speaker": "S1"}, {"start": 4.5, "end": 9.01, "speaker": "S2"}]}')


def answering(text: str, heard=None) -> str:
    """A fake helper script that writes `text` to its --out file (and copies the audio it got to `heard`)."""
    keep = f'cp "$1" "{heard}"\n' if heard else ""
    return ('#!/bin/sh\n' + keep +
            'while [ $# -gt 0 ]; do [ "$1" = --out ] && out="$2"; shift; done\n'
            f"cat > \"$out\" <<'EOF'\n{text}\nEOF\n")


@pytest.fixture
def audio(tmp_path):
    """One second of 44.1 kHz stereo silence, standing in for an Episode's audio."""
    path = tmp_path / "Episode" / "audio.wav"
    path.parent.mkdir()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(44100)
        out.writeframes(b"\0" * 44100 * 4)
    return path


def test_the_helper_turns_the_audio_into_speaker_turns(github, settings_dir, audio, tmp_path):
    heard = tmp_path / "heard.wav"
    engine = speakers.HelperEngine(settings_dir, release(github, answering(LABELS, heard)))

    labels = engine.label(audio)

    assert labels == {
        "model": "nemotron-3-offline",
        "speakers": ["S1", "S2"],
        "turns": [{"start": 0.0, "end": 4.2, "speaker": "S1"}, {"start": 4.5, "end": 9.01, "speaker": "S2"}],
    }
    with wave.open(str(heard)) as given:  # the helper is handed 16 kHz mono audio
        assert (given.getframerate(), given.getnchannels()) == (16000, 1)
    assert [p.name for p in audio.parent.iterdir()] == ["audio.wav"]  # no temp files left


@pytest.mark.parametrize("text", [
    "not json",
    '{"model": "nemotron-3-offline", "speakers": ["S1"]}',
    '{"model": "x", "speakers": ["S1"], "turns": [{"start": 0, "end": 1, "speaker": "S9"}]}',
])
def test_helper_output_that_cant_be_read_is_an_engine_failure(github, settings_dir, audio, text):
    engine = speakers.HelperEngine(settings_dir, release(github, answering(text)))

    with pytest.raises(EngineFailed):
        engine.label(audio)


def test_a_helper_that_fails_is_an_engine_failure_with_its_own_words(github, settings_dir, audio):
    engine = speakers.HelperEngine(settings_dir, release(github, "#!/bin/sh\necho 'Model download failed' >&2\nexit 1\n"))

    with pytest.raises(EngineFailed, match="Model download failed"):
        engine.label(audio)


def test_why_the_helper_fell_back_to_community_1_is_kept():
    said = ('{"model": "community-1", "fallback_reason": "Nemotron 3 model download failed", "speakers": ["S1"],'
            ' "turns": [{"start": 0.0, "end": 1.0, "speaker": "S1"}]}')

    assert speakers.parse(said)["fallback_reason"] == "Nemotron 3 model download failed"


def test_a_download_cut_off_midway_is_a_helper_download_failure(github, settings_dir):
    pinned = release(github)
    github.short = True  # the connection drops before the whole file has come

    with pytest.raises(speakers.HelperDownloadFailed):
        speakers.helper(settings_dir, pinned)
