# What does a first-time install of Pod_Convo need on a fresh Mac?

**Date:** 2026-12-10
**Ticket:** [#24](https://github.com/samsun076/Pod_Convo/issues/24) (parent map [#1](https://github.com/samsun076/Pod_Convo/issues/1), blocks [#27](https://github.com/samsun076/Pod_Convo/issues/27))
**Builds on:** [yt-dlp](https://github.com/samsun076/Pod_Convo/blob/research/yt-dlp/docs/research/yt-dlp.md), [speech-to-text](https://github.com/samsun076/Pod_Convo/blob/research/speech-to-text/docs/research/speech-to-text.md), [speaker labels](https://github.com/samsun076/Pod_Convo/blob/research/speaker-labels/docs/research/speaker-labels.md), [ADR 0001](https://github.com/samsun076/Pod_Convo/blob/docs/adr-stack/docs/adr/0001-python-backend-swift-speaker-helper-prebuilt-react.md)
**Method:** Primary sources (official docs, READMEs, source code, PyPI and Hugging Face APIs). Plus a dry run on the owner's Mac (M4 Pro, macOS 27.0.1): a brand-new uv Python, venv, uv cache and Hugging Face cache, all in a scratch folder, so nothing already installed was reused. Lines marked **(observed)** come from that run. Lines marked **(inferred)** are my reasoning.

---

## TL;DR

- **The only thing a user must install by hand is `uv`** (one `curl … | sh` line, a 15 MB download, no admin rights). Everything else can be pulled by uv or by the app itself on first run. **No Homebrew, no Xcode tools, no Node.**
- **uv can fetch nearly everything:** Python 3.12, yt-dlp, the yt-dlp JS solver scripts, **Deno** (Deno's own official PyPI package, and yt-dlp has a `deno` extra for it), and **ffmpeg** (a static binary inside the `imageio-ffmpeg` wheel). In the dry run, `yt-dlp[default,curl-cffi]` + `deno` + `imageio-ffmpeg` + `mlx-audio` installed in **under 5 s** on a fast line and took **~660 MB** on disk. YouTube audio then downloaded with **no warnings**. **(observed)**
- **Models download on first use from Hugging Face, no account or token:** Cohere Transcribe 2 Nano **0.91 GB** (about 30 s on the test line) and Nemotron 3 speaker model **190 MB** (fetched by FluidAudio into `~/Library/Application Support/FluidAudio/Models`). The Whisper fallback (1.6 GB) should only download if it is actually needed.
- **Total first run: about 1.3 GB to download, about 1.8 GB on disk.** On a 100 Mbit/s home line that is roughly 2 minutes of downloading. **(inferred from measured sizes)**
- **The Swift speaker helper is the one tricky piece.** Building it needs Xcode tools, so ship it prebuilt. See §4 for how to avoid Gatekeeper blocking it.
- **The yt-dlp 2026.10.26 warning wasn't about Deno.** Deno was found and ran. The solver *scripts* bundled with that yt-dlp (EJS 0.8.0) couldn't handle a new YouTube player that rolled out on 2026-11-23. yt-dlp 2026.11.23 worked around it the same day, and EJS 0.9.0 added proper support. It **matters, but mildly**: yt-dlp fell back to a client that needs no JS and still got the audio. Next time the fallback might not exist. The fix is always "update yt-dlp", which is why the app must own its yt-dlp and update it.
- **Comparable apps all ship their own runtimes and never ask for Homebrew.** Ollama and LM Studio are signed `.app` bundles. Open WebUI's desktop app downloads its own standalone Python and then uses uv. Pinokio downloads its own conda, uv, node and ffmpeg into `~/pinokio`. All of them let the user pick a model, show its size and download it with progress.

---

## 1. What's needed, and who fetches it

| Piece | Why | How it gets there | Download | On disk |
|---|---|---|---:|---:|
| **uv** | Runs the app; installs Python and packages | User runs `curl -LsSf https://astral.sh/uv/install.sh \| sh` ([uv docs](https://docs.astral.sh/uv/getting-started/installation/)). Installs to `~/.local/bin`, self-updates with `uv self update` | 15 MB ([uv 0.13.14 release](https://github.com/astral-sh/uv/releases/tag/0.13.14)) | ~40 MB |
| **Python 3.12** | Back end | uv downloads it automatically when needed, from Astral's `python-build-standalone` ([uv docs](https://docs.astral.sh/uv/concepts/python-versions/)). Never touches the system Python | small | 49 MB, installed in 1.7 s **(observed)** |
| **FastAPI app + prebuilt React UI** | The app | uv (`uvx`/`uv run`) from a release, see §5 | small | small |
| **mlx-audio** (+ mlx, numpy, scipy, transformers…) | Speech-to-text engine | uv | — | ~470 MB, mostly `mlx` (254 MB) **(observed)** |
| **yt-dlp** `[default,curl-cffi]` | YouTube audio | uv. `default` pulls the matching `yt-dlp-ejs` solver scripts ([pyproject](https://github.com/yt-dlp/yt-dlp/blob/master/pyproject.toml)) | 3 MB wheel | ~25 MB **(observed)** |
| **Deno** | JS runtime for the YouTube challenge solver | uv: the official `deno` PyPI package, published by Deno Land from [denoland/deno_pypi](https://github.com/denoland/deno_pypi). yt-dlp itself defines a `deno = ["deno>=2.9.8"]` extra ([pyproject](https://github.com/yt-dlp/yt-dlp/blob/master/pyproject.toml)) | 40 MB ([PyPI](https://pypi.org/project/deno/)) | 96 MB **(observed)** |
| **ffmpeg** | Decode Opus/WebM for the speech and speaker engines. mlx-audio calls `shutil.which("ffmpeg")` for M4A/Opus/WebM (`mlx_audio/audio_io.py`) | uv: `imageio-ffmpeg` wheel ships a static arm64 ffmpeg 9.0 ([README](https://github.com/imageio/imageio-ffmpeg)). Or PyAV (`av`, 19 MB, BSD) to decode in-process | 23 MB | 50 MB |
| **Cohere Transcribe 2 Nano** | Default speech-to-text model | App downloads from Hugging Face, ungated ([HF API](https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0-nano)) | **912 MB** (~31 s at ~28 MB/s **(observed)**) | 874 MB |
| **Whisper large-v3-turbo (MLX)** | Fallback engine only | App, on demand ([HF](https://huggingface.co/mlx-community/whisper-large-v3-turbo)). mlx-whisper also pulls PyTorch (+~600 MB env) per the speech-to-text research | 1.6 GB | 1.6 GB+ |
| **Speaker helper (Swift, FluidAudio)** | Speaker labels | Ship prebuilt, see §4. FluidAudio needs macOS 14+ ([Package.swift](https://github.com/FluidInference/FluidAudio/blob/main/Package.swift)) | a few MB **(inferred, not built)** | — |
| **Nemotron 3 speaker model** | Speaker labels | The helper downloads one preset on first use via `Nemotron3Models.loadFromHuggingFace`, ungated, to `~/Library/Application Support/FluidAudio/Models` ([Nemotron3.md](https://github.com/FluidInference/FluidAudio/blob/main/Documentation/Diarization/Nemotron3.md), [Nemotron3Models.swift](https://github.com/FluidInference/FluidAudio/blob/main/Sources/FluidAudio/Diarizer/Nemotron3/Nemotron3Models.swift)). The HF repo is 2.2 GB because it holds every preset; only one is downloaded | **190 MB** (`fast32`/`offline`), or 95 MB for the `split-w8a8` presets | 190 MB |
| **Chat: `claude` or `codex` CLI** (or an API key) | Chat | **Detect, don't install.** Both have one-line native installers that need no Node: `curl -fsSL https://claude.ai/install.sh \| bash` ([Claude Code setup](https://code.claude.com/docs/en/setup)), `curl -fsSL https://chatgpt.com/codex/install.sh \| sh` ([Codex README](https://github.com/openai/codex)). The user logs in with their own account | — | — |

**Dry-run numbers (observed):** fresh `uv python install 3.12` took 1.7 s. Then `uv pip install "yt-dlp[default,curl-cffi]" deno imageio-ffmpeg mlx-audio` took 4.5 s with an empty uv cache, and left a 657 MB venv. `yt-dlp -v` then reported `JS runtimes: deno-2.9.9` and `yt_dlp_ejs-0.9.0`, and downloaded a 20 MiB Opus track in about 1 s with no warnings. This line was fast, so allow minutes, not seconds, on a typical home connection.

**What needs Homebrew or Xcode tools: nothing on the user path.**
- `git` and the system `python3` on a fresh Mac are stubs that pop up the Command Line Tools installer ([Apple: Installing the command-line tools](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)). So the install path must **not** start with `git clone` or `python3`. uv and its Python avoid both.
- Only *building* the Swift helper needs Xcode or the Command Line Tools. That is a maintainer (CI) job, not a user job.
- Homebrew is fine for developers but shouldn't be required. The yt-dlp research found Homebrew's yt-dlp trails upstream by days, which is exactly what broke in §3.

**Small gotchas found in the dry run (observed):**
- The `imageio-ffmpeg` binary is named `ffmpeg-macos-aarch64-v9.0`, not `ffmpeg`. mlx-audio looks up `ffmpeg` on `PATH`. So the app should symlink it as `ffmpeg` into an app-owned `bin/` and put that first on `PATH` for child processes. yt-dlp can take it via `--ffmpeg-location`.
- `imageio-ffmpeg` ships **ffmpeg only, no ffprobe**. Its macOS arm64 binary comes from osxexperts.net, and the project's own notes say "nothing published upstream" to verify it against ([ffmpeg-sources.json](https://github.com/imageio/imageio-ffmpeg/blob/main/tools/ffmpeg-sources.json)). It's ad-hoc signed. yt-dlp's own FFmpeg builds have no macOS version ([yt-dlp/FFmpeg-Builds release](https://github.com/yt-dlp/FFmpeg-Builds/releases/latest)). **(inferred)** Good enough for v1. If the provenance worry grows, decode with PyAV in-process instead and drop the ffmpeg binary.
- `deno` from PyPI is the real Deno binary, signed `Developer ID Application: Deno Land Inc.` (`codesign -dvv`). Files installed by uv carry no `com.apple.quarantine` flag, only `com.apple.provenance` (`xattr`). So Gatekeeper doesn't prompt for them.
- Running yt-dlp through the Python API won't find `deno` unless the venv's `bin/` is on `PATH`. Pass it explicitly (`--js-runtimes deno:/path/to/deno`, see the [README](https://github.com/yt-dlp/yt-dlp#general-options)) or set `PATH` for the server process.

## 2. Keeping yt-dlp current

- `yt-dlp -U` doesn't update pip/uv installs. The PyPI wheel sets `VARIANT = 'pip'` and `UPDATE_HINT = 'You installed yt-dlp with pip or using the wheel from PyPi; Use that to update'` (`yt_dlp/version.py`, **observed**). `-U` still reports whether a newer version exists. Update it through uv instead.
- The README recommends the **nightly** channel for regular users. For pip, nightly is `pip install -U --pre "yt-dlp[pin,pin-curl-cffi]"` ([README, update channels](https://github.com/yt-dlp/yt-dlp#update-channels)). The new `pin*` extras pin every dependency, including `yt-dlp-ejs==0.9.0`, to versions the yt-dlp team tested ([pyproject](https://github.com/yt-dlp/yt-dlp/blob/master/pyproject.toml)).
- yt-dlp warns once a build is **more than 90 days old** ([README](https://github.com/yt-dlp/yt-dlp#update-channels)).
- **(inferred) Plan:** keep yt-dlp in its own small uv tool environment (`uv tool install --prerelease allow "yt-dlp[pin,pin-curl-cffi,pin-deno]"`), separate from the pinned app env. Then updating it can never shift mlx or FastAPI versions. Upgrade it at app start (at most daily) and once more, then retry, when a download fails. Log the yt-dlp and EJS versions with each job.

## 3. Why 2026.10.26 said "n challenge solving failed" with Deno installed

- YouTube makes the player run JavaScript "challenges" before media URLs work. yt-dlp solves them by running the `yt-dlp-ejs` scripts in an external runtime such as Deno ([EJS wiki](https://github.com/yt-dlp/yt-dlp/wiki/EJS)).
- On 2026-11-23 YouTube rolled out new player builds. The solver then crashed with `a.addOnDisposeCallback is not a function` ([yt-dlp #18123](https://github.com/yt-dlp/yt-dlp/issues/18123), [ejs #79](https://github.com/yt-dlp/ejs/issues/79)). The ejs report says the bad player "is served only to some accounts" and that the solver's preprocessing dropped an inheritance call. So **Deno was found and ran; the script it ran was out of date.** Homebrew's 2026.10.26 bundles EJS 0.8.0 (from the yt-dlp research).
- **Fix timeline:** reported 14:02 UTC. A maintainer said "Fixed in stable 2026.11.23. Update your yt-dlp." about 80 minutes later (#18123). The stable fix was a yt-dlp-side workaround that truncates the signature timestamp it sends, labelled "temporary" ([PR #18126](https://github.com/yt-dlp/yt-dlp/pull/18126)). The scripts gained proper support for the new `tcl` player variants in EJS 0.9.0 on 2026-12-05 ([release notes](https://github.com/yt-dlp/ejs/releases/tag/0.9.0)).
- **Does it matter?** On the owner's Mac it only degraded: yt-dlp said "Some formats may be missing", fell back to the no-JS `visionos` client, and still got the audio (yt-dlp research). But some reporters got "No video formats found!" and a failed download (#18123). The dry run with yt-dlp 2026.12.06 + EJS 0.9.0 + Deno 2.9.9 gave no warning. **(inferred)** Treat this warning as "update yt-dlp now", not as a Deno problem. The app should surface it, update, and retry.

## 4. The prebuilt Swift helper and Gatekeeper

**Short version: if the app (not the user's browser) downloads the helper, Gatekeeper never looks at it. A free ad-hoc signature is enough. No $99 Apple account is needed.**

- **Gatekeeper only checks quarantined files.** Apple's Quinn: "Gatekeeper usually only kicks in [if] the app is quarantined" and "Most Unix-y tools don't quarantine their downloads, including curl and scp" ([Apple forums](https://developer.apple.com/forums/thread/666452)). An app quarantines what it saves only if it opts in with `LSFileQuarantineEnabled` ([Apple docs](https://developer.apple.com/documentation/bundleresources/information-property-list/lsfilequarantineenabled)). Browsers do. **(observed)** Files saved on this Mac by `curl`, Python `urllib`, `httpx` and uv got only `com.apple.provenance`, never `com.apple.quarantine`.
- **Apple Silicon needs every binary signed, but "a simple ad-hoc signature is sufficient"**, and the linker adds one automatically since Xcode 12. Re-sign with `codesign -s -` only if `strip`/`install_name_tool` change the file afterwards ([Big Sur universal apps release notes](https://developer.apple.com/documentation/macos-release-notes/macos-big-sur-11_0_1-universal-apps-release-notes)). uv itself ships ad-hoc signed only **(observed)**.
- **If a user downloads the helper in a browser**, it is quarantined and blocked. Since macOS Sequoia the Control-click override is gone, and the user must go to System Settings › Privacy & Security › Open Anyway ([Apple news](https://developer.apple.com/news/?id=saqachfa), [Mac help](https://support.apple.com/guide/mac-help/mh40616/mac)). So never tell users to download it by hand.
- **Notarizing a bare binary works** (zip it, `notarytool submit`), but tickets can't be stapled to a bare binary, so the check happens online ([Apple: notarization workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow)). It costs $99/year ([Apple](https://developer.apple.com/support/purchase-activation/)). It's only worth it if Pod_Convo later ships a `.app` or a browser download.
- **Building on the user's Mac** needs the Command Line Tools (`xcode-select --install`, [Apple](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)). They take ~2.5 GB on disk on this Mac **(observed)**. Whether FluidAudio builds with the CLT alone, without full Xcode, is **UNVERIFIED**. Keep it as a developer fallback, not the user path. Core ML models need no Xcode at runtime: FluidAudio downloads already-compiled `.mlmodelc` bundles. MacWhisper warns the first model load "can take up to a few minutes", and Core ML first-load time for Nemotron 3 here is **UNVERIFIED**.
- **Plan (inferred):** CI builds the helper with `swift build -c release` (arm64, macOS 14+), and the release publishes it with a SHA-256. The app fetches it with Python (or ships it inside a macOS arm64 wheel installed by uv), checks the hash, `chmod +x`, and runs it. Homebrew 5 is moving the other way for casks (unsigned casks deprecated, `--no-quarantine` removed; [Homebrew 5.0](https://brew.sh/2025/11/12/homebrew-5.0.0/)), another reason not to distribute through Homebrew.

## 5. How comparable apps handle first run

| App | Install | Runtimes | Models | Updates |
|---|---|---|---|---|
| **Ollama** | DMG (macOS 14+), or a `curl … \| sh` script that unpacks the app into /Applications ([macOS docs](https://docs.ollama.com/macos), [install.sh](https://ollama.com/install.sh)) | Self-contained, no Homebrew/Python | None bundled. The user pulls one, and docs state the size ("about 7.2 GB") ([quickstart](https://docs.ollama.com/quickstart)). Stored in `~/.ollama/models`, movable via `OLLAMA_MODELS` ([FAQ](https://github.com/ollama/ollama/blob/main/docs/faq.mdx)). **Resumable** chunked Range downloads ([download.go](https://github.com/ollama/ollama/blob/main/server/download.go)) | Auto-downloads, then "Restart to update" |
| **LM Studio** | App download, Apple Silicon, macOS 14+ ([requirements](https://lmstudio.ai/docs/app/system-requirements)) | Fetches its own "LM Runtimes" ([offline docs](https://lmstudio.ai/docs/app/offline)) | User picks in Discover, sees quantization and fit advice ([download-model](https://lmstudio.ai/docs/app/basics/download-model)). Models folder can be moved | In-app updater on launch |
| **MacWhisper** | Direct (Gumroad) or Mac App Store build ([docs](https://docs.macwhisper.com/article/40-macwhisper-whisper-transcription-difference)) | Bundled | User picks a model in-app; docs recommend Turbo. First load "can take up to a few minutes" ([docs](https://docs.macwhisper.com/article/29-switching-to-a-whisperkit-model)) | UNVERIFIED |
| **Open WebUI** | Docker, `pip`, or `uvx --python 3.12 open-webui@latest serve` with `DATA_DIR` set ([quick start](https://docs.openwebui.com/getting-started/quick-start/)) | pip install "needs ffmpeg from your system". Docker bundles it. The **desktop app** downloads python-build-standalone (SHA-256 checked, % progress), then uses uv ([desktop source](https://github.com/open-webui/desktop/blob/main/src/main/utils/index.ts)) | Embedding and speech-to-text models from HF. The `:main` image bundles them | Re-run the command; desktop uses electron-updater |
| **Pinokio** | Signed and notarized Electron app ([package.json](https://github.com/pinokiocomputer/pinokio/blob/main/package.json)) | Downloads its own Miniforge conda, uv, node, ffmpeg (and its own Homebrew, after installing Xcode CLT if missing) into `~/pinokio` ([setup.js](https://github.com/pinokiocomputer/pinokiod/blob/main/kernel/bin/setup.js), [brew.js](https://github.com/pinokiocomputer/pinokiod/blob/main/kernel/bin/brew.js)) | Per app script | Asks before downloading updates |

**Lessons (inferred):**
1. Keep every runtime and model in **app-owned folders**, not in whatever Homebrew or Python the user has. The `uvx` Open WebUI docs warn that data otherwise lives in the uv cache and is wiped by `uv cache clean`.
2. Show a **first-run setup screen**: what will download, how big, a progress bar per item, and a retry button. Use resumable downloads. `huggingface_hub` already resumes, and FluidAudio handles its own model downloads.
3. Default to the small, good model (Nano). Offer bigger or fallback models as an explicit choice, with their size shown.
4. Check for ffmpeg and Deno at startup (an Open WebUI pip install breaks silently without ffmpeg). Make update checks skippable so the app still works offline.

## 6. Suggested v1 install shape (inferred)

1. User installs uv (one line), then runs **one command**, e.g. `uvx pod-convo` (if published to PyPI) or a `curl … | sh` script that does the same. No git, no Homebrew, no Xcode.
2. The app's own wheel carries the built React files. A macOS arm64 wheel could also carry the prebuilt Swift helper, the same way the `deno` wheel carries Deno. uv-installed files aren't quarantined, so no Gatekeeper prompt (§4).
3. The server starts on localhost and opens the browser to a **Setup** page. It installs or updates yt-dlp+Deno in its own uv tool env, links ffmpeg, downloads Cohere Nano (0.9 GB) and the Nemotron 3 preset (190 MB) with progress, and checks for `claude`/`codex` or asks for an API key.
4. Data lives in one app folder (e.g. `~/Library/Application Support/Pod_Convo`), with `HF_HOME` pointed inside it, or left at the default HF cache so models are shared.

## Sources

- uv: https://docs.astral.sh/uv/getting-started/installation/ · https://docs.astral.sh/uv/concepts/python-versions/ · https://github.com/astral-sh/uv/releases
- yt-dlp: README https://github.com/yt-dlp/yt-dlp · pyproject https://github.com/yt-dlp/yt-dlp/blob/master/pyproject.toml · EJS wiki https://github.com/yt-dlp/yt-dlp/wiki/EJS · issue #18123 · PR #18126 · ejs issue #79 and release 0.9.0 https://github.com/yt-dlp/ejs/releases · FFmpeg-Builds https://github.com/yt-dlp/FFmpeg-Builds
- Deno on PyPI: https://pypi.org/project/deno/ · https://github.com/denoland/deno_pypi
- imageio-ffmpeg: https://github.com/imageio/imageio-ffmpeg · PyAV: https://pypi.org/project/av/
- Hugging Face model API: https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0-nano · https://huggingface.co/api/models/FluidInference/nemotron-3-diarization-coreml · https://huggingface.co/mlx-community/whisper-large-v3-turbo
- FluidAudio: https://github.com/FluidInference/FluidAudio (README, Package.swift, Documentation/Diarization/Nemotron3.md, Sources/FluidAudio/Shared/MLModelConfigurationUtils.swift)
- Apple Command Line Tools: https://developer.apple.com/documentation/xcode/installing-the-command-line-tools
- Claude Code setup: https://code.claude.com/docs/en/setup · Codex: https://github.com/openai/codex
- Comparable apps: links in §5
- Local dry run: uv 0.9.22, CPython 3.12.12, yt-dlp 2026.12.06, yt-dlp-ejs 0.9.0, deno 2.9.9, imageio-ffmpeg 0.8.2 (ffmpeg 9.0), mlx-audio 0.6.10, huggingface_hub 2.7.0; macOS 27.0.1, M4 Pro; 2026-12-10.
