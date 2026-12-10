# Python back end, Swift speaker-label helper, prebuilt React front end

Pod_Convo's back end is Python (FastAPI, run with `uv`) because the speech-to-text engine (mlx-audio), its fallbacks and yt-dlp all live in Python. Speaker labels run in a separate small prebuilt Swift program (FluidAudio, Core ML) that returns JSON, because that path is ~5–10× faster than PyTorch on the Mac and needs no Hugging Face token. The front end is React + Vite + TypeScript, built ahead of time and served as static files by the Python server, so people installing the app never need Node.

## Consequences

- Speech-to-text and speaker labels each sit behind a swappable engine interface. The Mac engines are Apple-only; supporting another OS later means plugging in other engines, not changing the rest of the app.
- The front end talks to the back end only through a documented HTTP API (live updates over SSE), so the whole UI can be replaced without touching the back end. All colors, fonts and spacing live in one theme file.

## Considered Options

- TypeScript back end calling Python for audio: rejected, two runtimes to install and keep in step for no gain.
- Speaker labels in Python (pyannote on PyTorch/MPS): rejected, much slower and every user needs a Hugging Face token.
