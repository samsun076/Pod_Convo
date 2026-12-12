"""The Mac speech-to-text worker, run as its own process by `speech.WorkerEngine`.

    python -m pod_convo.speech_worker '{"engine": …, "repo": …, "revision": …, "audio": …, "out": …}'

It downloads the model on first use, decodes the audio, transcribes it, and writes the engine's own
output to `out` (`{"fetch_only": true, "repo": …, "revision": …}` only downloads the model).
Progress goes to stdout as JSON lines: `{"download": 0–100}`, then `{"progress": 0–100}`
(Cohere adds `"segments"`: what it heard in that window, so the Transcript fills in as it goes).
Errors go to stderr with a non-zero exit.
"""

import json
import subprocess
import sys
import threading
from importlib.metadata import version
from pathlib import Path

SAMPLE_RATE = 16_000
WINDOW_SECONDS = 35  # Cohere's own window; cut at the quietest 100 ms in its last 5 s, as mlx-audio does
SEARCH_SECONDS = 5
QUIET_STEP = 1600
SKIP = ["tests/*", "assets/*", "README.md", ".gitattributes"]  # files in the model repos we don't need


def say(**what) -> None:
    print(json.dumps(what, default=float, ensure_ascii=False), flush=True)


def fetch(repo: str, revision: str) -> Path:
    """The model's local folder. Downloads it first if needed (resuming), reporting % of bytes."""
    from huggingface_hub import HfApi, snapshot_download

    try:
        return Path(snapshot_download(repo, revision=revision, local_files_only=True, ignore_patterns=SKIP))
    except Exception:  # not (all) here yet
        pass
    import fnmatch

    from huggingface_hub.constants import HF_HUB_CACHE

    info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    total = sum(f.size or 0 for f in info.siblings
                if not any(fnmatch.fnmatch(f.rfilename, pattern) for pattern in SKIP)) or 1
    blobs = Path(HF_HUB_CACHE) / f"models--{repo.replace('/', '--')}" / "blobs"
    done = threading.Event()

    def watch() -> None:
        last = None
        while not done.wait(0.5):
            have = sum(p.stat().st_size for p in blobs.glob("*") if p.is_file()) if blobs.exists() else 0
            pct = min(99, int(100 * have / total))
            if pct != last:
                last = pct
                say(download=pct)

    say(download=0)
    threading.Thread(target=watch, daemon=True).start()
    try:
        path = snapshot_download(repo, revision=revision, ignore_patterns=SKIP)
    finally:
        done.set()
    say(download=100)
    return Path(path)


def to_16k_mono(audio, *output) -> subprocess.CompletedProcess:
    """The app's own ffmpeg (imageio-ffmpeg) turning the audio into 16 kHz mono, written to `output`
    (ffmpeg's own output arguments). Raises RuntimeError if ffmpeg can't read it."""
    import imageio_ffmpeg

    done = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-y", "-i", audio,
         "-ac", "1", "-ar", str(SAMPLE_RATE), *output],
        capture_output=True, check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(f"ffmpeg couldn't read the audio: {done.stderr.decode(errors='replace').strip()[-4000:]}")
    return done


def decode(audio: str):
    """The audio as 16 kHz mono float32."""
    import numpy as np

    return np.frombuffer(to_16k_mono(audio, "-f", "f32le", "-").stdout, dtype=np.float32)


def cohere(path: Path, audio) -> dict:
    """Cohere Transcribe 2 via mlx-audio, verbatim, word times. Fed one 35 s window at a time (the
    same cuts mlx-audio makes itself) so we can report progress."""
    import numpy as np
    from mlx_audio.stt import load

    model = load(str(path))
    total, position, segments = len(audio), 0, []
    window, search = WINDOW_SECONDS * SAMPLE_RATE, SEARCH_SECONDS * SAMPLE_RATE
    say(progress=0)
    while position < total:
        end = min(position + window, total)
        if end < total:
            end = min(range(end - search, end - QUIET_STEP, QUIET_STEP),
                      key=lambda i: float(np.mean(audio[i:i + QUIET_STEP] ** 2)))
        result = model.generate(audio[position:end], language="en", transcript_mode="verbatim",
                                word_timestamps=True)
        offset = position / SAMPLE_RATE
        heard = []
        for segment in result.segments:
            segment["start"] += offset
            segment["end"] += offset
            for word in segment.get("words") or []:
                word["start"] = round(word["start"] + offset, 3)
                word["end"] = round(word["end"] + offset, 3)
            heard.append(segment)
        segments += heard
        position = end
        say(progress=int(100 * position / total), segments=heard)
    return {"package": f"mlx-audio {version('mlx-audio')}", "mode": "verbatim", "segments": segments}


class _Bar:
    """Stands in for mlx-whisper's tqdm bar, so its progress reaches the card."""

    def __init__(self, total=None, **_) -> None:
        self.total, self.n = total or 1, 0

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        pass

    def update(self, n) -> None:
        self.n += n
        say(progress=int(100 * self.n / self.total))


def whisper(path: Path, audio) -> dict:
    """The hidden fallback: mlx-whisper large-v3-turbo, without feeding previous text back in (that is
    what makes Whisper loop on long files) and skipping hallucinations in long silences."""
    import types

    import mlx_whisper

    # The module, not the function: mlx_whisper re-exports a function under the same name.
    sys.modules["mlx_whisper.transcribe"].tqdm = types.SimpleNamespace(tqdm=_Bar)
    say(progress=0)
    result = mlx_whisper.transcribe(
        audio, path_or_hf_repo=str(path), language="en", word_timestamps=True, verbose=False,
        condition_on_previous_text=False, hallucination_silence_threshold=2.0,
    )
    return {"package": f"mlx-whisper {version('mlx-whisper')}",
            "settings": {"condition_on_previous_text": False, "hallucination_silence_threshold": 2.0},
            "segments": result["segments"]}


def main() -> None:
    job = json.loads(sys.argv[1])
    path = fetch(job["repo"], job["revision"])
    if job.get("fetch_only"):  # Settings › Transcript: just download the model
        return
    audio = decode(job["audio"])
    run = {"cohere": cohere, "whisper": whisper}[job["engine"]]
    raw = {"engine": job["engine"], "model": job["repo"], "revision": job["revision"]} | run(path, audio)
    out = Path(job["out"])
    out.write_text(json.dumps(raw, default=float, ensure_ascii=False))


if __name__ == "__main__":
    main()
