# Which local speech-to-text setup fits 3–4 hour Episodes on Apple Silicon?

**Date:** 2026-12-09
**Ticket:** [#6](https://github.com/samsun076/Pod_Convo/issues/6) (parent map [#1](https://github.com/samsun076/Pod_Convo/issues/1))
**Question:** Compare local transcription options on an Apple Silicon Mac for 3–4 hour English podcasts: speed, accuracy (WER), word-level timestamps, install effort, model download size, licence and long-audio behaviour. Which one should Pod_Convo use?
**Method:** Primary sources only: official READMEs, source code, model cards, release notes, and the Hugging Face Open ASR Leaderboard's own published data. I also ran a small local test on the owner's Mac (M4 Pro, 48 GB): one 11-minute podcast clip, plus that clip repeated 20 times to make a 3 h 40 min file. Anything inferred or unverified is marked **UNVERIFIED** or *(inference)*.

---

## TL;DR

1. **Pick Cohere Transcribe 2 Nano, run through `mlx-audio`.** It's a small (0.9 GB) open model from Cohere under the Apache 2.0 licence. It runs on the Mac's GPU and gives text with punctuation and a timestamp for every word.
2. **It's very fast.** On this Mac it turned 3 h 40 min of audio into text in **about 2 minutes**, roughly 100× faster than real time. The text stayed stable from start to finish, with no drift and no repeated junk. On the 11-minute clip it was as accurate as Whisper, measured against a human-made transcript: about 3% of words wrong.
3. **Whisper (the usual choice) still works, but it makes things up on long files.** In the same test, `mlx-whisper` with the large-v3-turbo model invented about 170 words of looping nonsense ("So the power of the country is the same as…") over the music at the end of the clip, plus a fake "Thank you." That pushed its error rate to 13%. Changing its settings removed the loop but not the fake "Thank you." It's also about 4× slower: 8.4 min for the same 3 h 40 min file. Keep Whisper as the backup engine, not the default.
4. **The catch: it's brand new.** Cohere released the model on 2026-12-04 and `mlx-audio` added Mac support on 2026-12-07. So: pin the versions, put the engine behind one small "transcriber" interface, and keep `mlx-whisper` as a ready fallback. A good third option is NVIDIA Parakeet v3 (CC-BY-4.0), via `parakeet-mlx`.
5. **None of these labels speakers.** "Who is speaking" needs a separate tool (ticket [#7](https://github.com/samsun076/Pod_Convo/issues/7)). WhisperX isn't worth using on a Mac: its speed comes from NVIDIA GPUs, and on macOS its README says to run it on the CPU.

**Recommendation:** default engine = **`CohereLabs/cohere-transcribe-2.0-nano` via `mlx-audio`**, English, `verbatim` mode, word timestamps on. Offer the full **2B** model (4.3 GB) as an optional "best quality" setting. Keep **`mlx-whisper` + `whisper-large-v3-turbo`** as the fallback, with `condition_on_previous_text=False` and `hallucination_silence_threshold` set. Re-check this choice at build time, because the Mac port is only two days old.

---

## 1. Local test on the owner's Mac (M4 Pro, 48 GB, macOS 27)

**Setup.** A fresh `uv` venv (Python 3.12) with `mlx-whisper 0.4.3`, `mlx-audio 0.6.10` and `mlx 0.32.5`. Audio: the 11 min 2 s Lex Clips video ["How the war in Ukraine ends"](https://www.youtube.com/watch?v=FGZPAsmACxg) (two speakers, outro music at the end), converted to 16 kHz mono WAV. Reference text: the human-made transcript on [lexfridman.com](https://lexfridman.com/preston-stewart-michael-kofman-transcript) for the same passage (1,740 words). Its intro says it is human generated and "may have errors" (see that page). WER = word error rate after lower-casing, removing punctuation and dropping "um"/"uh". The reference is lightly edited (no fillers), so treat these numbers as ±1 point.

| Engine / settings | Time for 11 min | Speed (× real time) | WER vs human transcript | Notes |
|---|---:|---:|---:|---|
| `mlx-whisper`, `whisper-large-v3-turbo`, defaults + `word_timestamps=True` | 44.1 s (incl. model load) | ~15× | **12.93 %** | Looping hallucination over the outro music (641–661 s): about a dozen segments of "So the power of the country is the same as…" with `compression_ratio` 5.93, then "Thank you." |
| same, with the trailing loop cut off by hand | — | — | 3.16 % | Shows the loop is the whole difference |
| `mlx-whisper` turbo, `condition_on_previous_text=False`, `hallucination_silence_threshold=2.0` | 29.2 s | ~23× | 4.02 % | Loop gone, but still emits a fake "Thank you." at 643–645 s |
| **Cohere Transcribe 2 Nano** (`mlx-audio`), `verbatim`, word timestamps | **6.2–7.7 s** (+0.3 s load when cached) | **~86–107×** | **3.05 %** | Keeps "um/uh" (12 fillers). Ends correctly at "…did not surrender their empires very easily." |
| Cohere Transcribe 2 Nano, `clean` mode | 6.2 s | ~107× | 2.70 % | Drops fillers **and** some false starts and repeated words (13 non-filler differences vs verbatim) |

**3–4 hour test.** I joined the clip to itself 20 times (3 h 40 min 36 s, 404 MB WAV). This is synthetic, but it tests speed, memory and stability over Episode length without downloading a whole Episode.

| Engine | Wall time for 3 h 40 min | × real time | Peak memory | Stability |
|---|---:|---:|---:|---|
| Cohere Transcribe 2 Nano (`mlx-audio`) | **125 s** | **~106×** | 12.1 GB peak footprint (5.3 GB max RSS) | Each of the 20 copies matched the single-clip transcript at 0.990–0.999 similarity. Last word ends at 13,216 s (audio ends at 13,236 s, after the outro). No drift. |
| `mlx-whisper` turbo (no-cond + silence threshold) | 506 s (8.4 min) | ~26× | 19.9 GB peak footprint (3.2 GB max RSS) | Per-copy similarity 0.972–0.999 (a bit more variation, because the 30 s windows fall differently each time). Only the final fake "Thank you." (13,230 s). No loops this run. |

**Word timestamps.** Matching words between Whisper turbo and Cohere Nano: across 1,679 words, the start times differ by a **median of 0.04 s** (90th percentile 0.33 s; 6.1% of words differ by more than 0.5 s). There is no ground truth for timing here, so this only shows the two broadly agree. That's ample for "click a line, jump to that moment in the video". *(Which engine is right on the outliers is UNVERIFIED.)*

**Install friction seen on this machine.** The `mlx_whisper` already installed globally (pyenv Python 3.10.7) **fails to import**. An old SciPy wheel won't load on this macOS (`dlopen … section '__DATA/__thread_bss' has a zero-fill section type`). A fresh `uv` venv worked first time. Fresh-venv footprints (Python 3.12, measured): `mlx-audio 0.6.10` alone = **470 MB**, 50 packages, no PyTorch. `mlx-whisper 0.4.3` alone = **1.1 GB**, because it pulls in `torch 2.15.0` and `numba`. *(Inference: Pod_Convo should ship its own pinned, `uv`-managed Python env and not rely on whatever Python the user has.)*

Scripts and raw outputs lived in a scratch folder and weren't committed (this ticket is plan-only).

---

## 2. Candidates compared

Speeds marked "Mac" were measured on Apple Silicon. RTFx means "seconds of audio per second of compute" (higher = faster). Leaderboard RTFx values come from NVIDIA H200 GPUs and **don't** carry over to a Mac.

| Option | Runs on Mac GPU/ANE? | Model & download | Licence (code / weights) | Word timestamps | Long audio handling | Install effort |
|---|---|---|---|---|---|---|
| **Cohere Transcribe 2 Nano / 2B via `mlx-audio`** | Yes, MLX (GPU) | 0.45B, **0.91 GB** / 2.15B, **4.29 GB** | MIT / **Apache 2.0** | Yes, 10 ms boundary head | Splits near quiet points into 35 s windows; times are relative to the original file | `pip install -U mlx-audio` (470 MB env, no PyTorch); weights load straight from HF, no conversion |
| **`mlx-whisper`** + whisper-large-v3-turbo | Yes, MLX (GPU) | 809M, **1.61 GB** | MIT / MIT | Yes (cross-attention DTW, `word_timestamps=True`) | Whisper's 30 s sliding window with previous-text conditioning; no built-in VAD | `pip install mlx-whisper` (1.1 GB env, pulls PyTorch) + ffmpeg |
| **`parakeet-mlx`** + Parakeet TDT 0.6B v3 (or v2, English only) | Yes, MLX (GPU) | 0.6B, **2.51 GB** (MLX fp32 safetensors) | Apache 2.0 / **CC-BY-4.0** (attribution required) | Yes (model predicts word timestamps) | Default 120 s chunks with 15 s overlap; optional local attention for no chunking | `uv tool install parakeet-mlx` + ffmpeg |
| **FluidAudio** (Parakeet v3 / Ultra on Core ML) | Yes, **Neural Engine** | ~480–630 MB (Core ML) | Apache 2.0 / CC-BY-4.0 | Yes | 15 s windows with 2 s overlap (batch mode) | **Swift** package/CLI (`swift run fluidaudiocli`): awkward from a Python/Node web app |
| **whisper.cpp** | Yes, Metal (GPU); encoder optionally on ANE via Core ML | turbo: 1.62 GB f16, 0.57 GB q5_0 | MIT / MIT | **"Experimental"** (`-ml 1`) | Silero VAD built in (`--vad`) | `brew install whisper-cpp` (1.9.6); Core ML needs a Python/Xcode model build or a prebuilt `.mlmodelc` |
| **faster-whisper** | CPU only by default; CTranslate2 4.9.0 added **experimental** `device="mps"` | turbo ≈ 1.6 GB | MIT / MIT | Yes | Silero VAD filter; batched pipeline | `pip install faster-whisper`; MPS path **UNVERIFIED** with faster-whisper |
| **WhisperX** | **No** on Mac (README: use `--device cpu` on macOS) | faster-whisper model + wav2vec2 aligner (+ pyannote) | BSD-2 | Yes, wav2vec2 forced alignment | VAD-cut batching | `pip install whisperx`; diarization needs a HF token + accepting pyannote terms |
| WhisperKit (`argmax-oss-swift`) | Yes, Core ML | Whisper variants | MIT | Yes | — | Swift package / CLI (macOS 14+) |
| Qwen3-ASR 0.6B / 1.7B (`mlx-audio`) | Yes, MLX | 1.9 GB / 4.7 GB | Apache 2.0 | Via separate ForcedAligner | — | `mlx-audio` |
| VibeVoice-ASR (`mlx-audio`) | Yes, MLX | 9B, ~19 GB | MIT | Yes + built-in speakers | **Max 60 min** per pass | Too big; doesn't fit 3–4 h in one pass |
| TheWhisper-large-v3-turbo (TheStage AI) | Yes, Core ML | — | CC-BY-4.0 | — | — | Needs a **TheStage AI access token**: an account dependency we don't want for an OSS tool |

Sources for each row are in §3.

### Accuracy (English WER, lower is better)

From the Open ASR Leaderboard data (version 1.18.2, 2026-12-09), read from the Space's published config. The default English set includes conversational and noisy audio. The **long-form** table uses Earnings-21, Earnings-22 and CORAAL (long recordings, the closest proxy for podcasts).

| Model | English short-form avg WER (9 sets) | Long-form avg WER | Long-form: Earnings21 / Earnings22 / CORAAL |
|---|---:|---:|---|
| Cohere Transcribe 2 (2B) | **4.97** | **9.00** | 6.38 / 9.92 / 10.70 |
| Cohere Transcribe 2 Nano (0.45B) | 5.77 | 9.48 | 6.54 / 10.31 / 11.58 |
| Qwen3-ASR-1.7B | 6.15 | — | — |
| Parakeet TDT 0.6B v2 (English) | 6.93 | 13.08 | 10.22 / 12.69 / 16.33 |
| Parakeet TDT 0.6B v3 | 7.04 | 12.60 | 9.72 / 13.61 / 14.47 |
| Whisper large-v3 | 8.24 | 13.10 | 9.20 / 12.58 / 17.52 |
| Whisper large-v3-turbo | 8.75 | 12.82 | 9.28 / 12.64 / 16.54 |
| distil-large-v3.5 | — | 13.31 | 10.12 / 13.48 / 16.33 |

On the leaderboard's held-out "Private (conversational)" set, the closest thing to two people talking, the scores are: Cohere 2 11.61, Nano 12.26, Parakeet v2 13.70, Parakeet v3 13.53, Whisper large-v3 15.66, turbo 15.95.

### Hallucination on non-speech (the main long-file risk)

- Cohere reports **0.00%** of non-speech clips producing any text on its "HushBench" for Transcribe 2, against 48.71% for its own previous model. This is a vendor claim. **UNVERIFIED** independently, but consistent with my test: Nano stayed silent over the outro music where Whisper looped.
- Whisper's long-form decoder feeds the previous text back in as context (`condition_on_previous_text=True` by default in `mlx-whisper`). Repetition guards (`compression_ratio_threshold=2.4`, a temperature fallback) exist but didn't stop the loop in my test. `hallucination_silence_threshold` defaults to `None` (off). `mlx-whisper` has no VAD; its own code comments say "a better segmentation algorithm based on VAD should be able to replace this."
- whisper.cpp's README itself warns that macOS versions before Sonoma "might experience issues with transcription hallucination" with Core ML. It now ships Silero VAD (`--vad`) to skip non-speech.
- WhisperX's README states its VAD preprocessing "reduces hallucination".

---

## 3. Evidence, by option

### Cohere Transcribe 2 / Nano (recommended)

- Open-weight 2B ASR model with word-level timestamps, language detection, and **verbatim or clean** transcripts; the Nano sibling "has 450M parameters and the same features". Licence Apache 2.0. Created on HF 2026-12-04. Sources: [model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0), [Nano card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano), [HF API](https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0-nano) (`model.safetensors` 912,147,414 bytes; 2B: 4,294,823,566 bytes).
- "Two small heads on the encoder time the words", 10 ms resolution in `transformers`. "No speaker diarization… pair it with an external diarization model." Word timing evaluated on English, French and Dutch only. Source: [model card, Limitations](https://huggingface.co/CohereLabs/cohere-transcribe-2.0).
- `clean` mode "leaves [fillers] out". Example: "go go down" becomes "go down" and "uh," is removed. Source: [model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0).
- The card lists `mlx-audio` for "Native inference on Apple silicon (MLX)" and `CrispASR` GGUF builds. Source: [model card, Ecosystem support](https://huggingface.co/CohereLabs/cohere-transcribe-2.0).
- mlx-audio port: both checkpoints "load directly from Hugging Face without conversion"; "Long audio is split near quiet points in 35-second windows. Segment and word times are in seconds relative to the original recording." Greedy decoding only; no batching or beam search. Added in [PR #1281](https://github.com/Neywa-Labs/mlx-audio/pull/1281), shipped in [v0.6.10 (2026-12-07)](https://github.com/Neywa-Labs/mlx-audio/releases/tag/v0.6.10). Source: [port README](https://github.com/Neywa-Labs/mlx-audio/blob/main/mlx_audio/stt/models/cohere_asr_v2/README.md). mlx-audio is MIT-licensed ([repo](https://github.com/Neywa-Labs/mlx-audio); `Blaizzy/mlx-audio` now redirects there).
- `transformers` support needs Python 3.11+ and transformers from git main ("will be in its next release"). Irrelevant if we use mlx-audio. Source: [model card, Usage](https://huggingface.co/CohereLabs/cohere-transcribe-2.0).

### mlx-whisper (fallback)

- `pip install mlx-whisper`, needs ffmpeg, `word_timestamps=True` supported, models auto-download from the `mlx-community` HF org. Source: [README](https://github.com/ml-explore/mlx-examples/blob/main/whisper/README.md).
- Defaults: `condition_on_previous_text=True`, `compression_ratio_threshold=2.4`, temperature fallback `(0.0 … 1.0)`, `hallucination_silence_threshold=None`. Source: [`transcribe.py`](https://github.com/ml-explore/mlx-examples/blob/main/whisper/mlx_whisper/transcribe.py).
- large-v3-turbo = large-v3 with decoder layers "reduced from 32 to 4", 809M params, MIT. Source: [model card](https://huggingface.co/openai/whisper-large-v3-turbo). MLX weights 1.61 GB: [mlx-community/whisper-large-v3-turbo](https://huggingface.co/mlx-community/whisper-large-v3-turbo).
- The mlx-examples repo was last pushed 2026-04-06 (via GitHub API). It's stable but not actively changing.

### Parakeet TDT 0.6B v2 / v3 (`parakeet-mlx`, FluidAudio)

- v2: English, "punctuation, capitalization, and accurate timestamp prediction"; full attention handles "up to 24 minutes in a single pass"; CC-BY-4.0, "ready for commercial/non-commercial use". Source: [v2 card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2).
- v3: 25 European languages; "up to 24 minutes long with full attention (on A100 80GB) or up to 3 hours with local attention". Source: [v3 card](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3).
- `parakeet-mlx` defaults to v3, `--chunk-duration` 120 s, `--overlap-duration` 15 s, optional `--local-attention` "for long audio transcribing without chunking", `--highlight-words` for word timestamps. Apache 2.0. Source: [README](https://github.com/senstella/parakeet-mlx).
- FluidAudio (Core ML / Neural Engine) on an M4 Pro: Parakeet v3, FLEURS English 5.4% WER at 207× RTFx. On an M5 Pro, a 60-minute Earnings-22 file ran at 335× (v3) and 457× (Ultra), with WER of 16.5% and 13.5%. Source: [Benchmarks.md](https://github.com/FluidInference/FluidAudio/blob/main/Documentation/Benchmarks.md). It's a Swift SDK with a CLI (`swift run fluidaudiocli transcribe`): [README](https://github.com/FluidInference/FluidAudio).
- Not tested locally: the MLX weights are 2.5 GB, over this ticket's download budget.

### whisper.cpp

- "Apple Silicon first-class citizen… Metal and Core ML". Core ML encoder on the ANE gives a ">x3 faster" encoder vs CPU, but building it needs `coremltools`, `openai-whisper` and Xcode CLT. Word-level timestamps are labelled "**experimental**" (`-ml 1`). Silero VAD via `--vad`. Source: [README](https://github.com/ggml-org/whisper.cpp/blob/master/README.md). Latest release [v1.9.6, 2026-11-23](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6). Homebrew formula `whisper-cpp` 1.9.6, MIT ([formulae.brew.sh](https://formulae.brew.sh/formula/whisper-cpp)).
- Model files: `ggml-large-v3-turbo.bin` 1.62 GB, `-q5_0` 0.57 GB, prebuilt Core ML encoder zip 1.17 GB. Source: [ggerganov/whisper.cpp on HF](https://huggingface.co/ggerganov/whisper.cpp).

### faster-whisper / WhisperX

- faster-whisper's own benchmarks are CUDA or Intel CPU only; GPU needs NVIDIA CUDA 12 + cuDNN 9. Source: [README](https://github.com/SYSTRAN/faster-whisper).
- CTranslate2 (the faster-whisper engine) added "an experimental Apple Metal (MPS) backend… selected with `device="mps"`" in [v4.9.0 (2026-11-10)](https://github.com/OpenNMT/CTranslate2/releases/tag/v4.9.0); `device="auto"` still picks CPU. Source: [hardware_support.md](https://github.com/OpenNMT/CTranslate2/blob/master/docs/hardware_support.md). faster-whisper's README doesn't mention MPS, and its last release is v1.2.1 (2025-10-31). Whether faster-whisper works end-to-end on `mps` is **UNVERIFIED**.
- WhisperX: "70x realtime with large-v2" on GPU; "To run on CPU instead of GPU (and for running on Mac OS X): `--compute_type int8 --device cpu`". Diarization uses pyannote `speaker-diarization-community-1` and needs a HF token and acceptance of the model's terms. Source: [README](https://github.com/m-bain/whisperX).

### Leaderboard data

- [Open ASR Leaderboard Space](https://huggingface.co/spaces/hf-audio/open_asr_leaderboard). Version history and data revisions are in [`init.py`](https://huggingface.co/spaces/hf-audio/open_asr_leaderboard/blob/main/init.py) (latest entry "09-12-2026", v1.18.2; note that it *removed* `nvidia/canary-qwen-2.5b`). The tables above come from the Space's rendered `/config`. The raw results datasets weren't publicly downloadable.
- The Cohere card's own table also reports "Long-form, 6 sets: 7.77 (2B) / 8.20 (Nano)". Those are Cohere's own runs (vendor numbers).

---

## 4. Why this pick (and what would change it)

- **Speed isn't the bottleneck any more.** All three MLX options finish a 3–4 h Episode in minutes on an M-series Mac, well inside the 15–30 min budget on the map. So pick on **accuracy, hallucination and licence**.
- **Accuracy:** Cohere 2 / Nano lead every independent English table that matters here (conversational, long-form). Parakeet is second. Whisper turbo is last of the three.
- **Long files:** Cohere and Parakeet are non-autoregressive or lightly autoregressive per chunk, with timestamp heads. Neither feeds its previous output back into the model, which is the mechanism behind Whisper's loops. *(Inference from the architectures described in the cards.)* The local test showed exactly this difference.
- **Licence:** Apache 2.0 (Cohere) and MIT (Whisper) are the easiest for an open-source tool. Parakeet's CC-BY-4.0 is fine but needs an attribution notice.
- **Install:** All three MLX routes are `pip`/`uv` installs plus ffmpeg (already needed for yt-dlp). Swift-only options (FluidAudio, WhisperKit) and the CUDA-first ones (faster-whisper, WhisperX) are worse fits for a Python/Node localhost app on a Mac.

**Would change the pick:** the mlx-audio Cohere port turning out buggy (it is two days old). Next choice then would be Parakeet via `parakeet-mlx`, then `mlx-whisper`. Or a future need for languages outside Cohere's 14 (Whisper covers 99).

---

## 5. Facts that affect other tickets

- **Light clean-up (map "Not yet specified"):** Cohere has a built-in `clean` mode that drops fillers and false starts. But it's a separate decode, so its words can differ slightly from `verbatim` (13 non-filler differences in 1,740 words). *(Inference:)* Transcribe in `verbatim` and strip fillers with simple rules, so every kept word keeps its own timestamp. Or keep `clean` as an option if a re-run is acceptable.
- **Speaker labels ([#7](https://github.com/samsun076/Pod_Convo/issues/7)):** None of the recommended engines diarize, so pair the engine with a diarizer and merge on word timestamps. `mlx-audio` also ships Sortformer (≤4 speakers) and Nemotron 3 Diarization (≤8 speakers) on MLX ([README](https://github.com/Neywa-Labs/mlx-audio)). Combined ASR+speaker models exist, but VibeVoice-ASR caps at 60 min and is ~19 GB, and MOSS-Transcribe-Diarize scores below Cohere on the leaderboard. pyannote (WhisperX's diarizer) needs a HF token.
- **Episode files:** Both engines give `segments[] → words[] {word, start, end}` in seconds. That's a natural JSON shape for the timestamped Transcript.
- **Setup experience:** Ship a pinned `uv` environment. The user's existing global `mlx_whisper` was broken on this macOS. First run downloads 0.9 GB (Nano) or 1.6 GB (Whisper fallback) into the HF cache (`~/.cache/huggingface`).
- **yt-dlp ([#9](https://github.com/samsun076/Pod_Convo/issues/9)), single observation:** Homebrew's `yt-dlp 2026.10.26` with `--download-sections` stalled at 1.8 MB. A plain `bestaudio` download with `yt-dlp 2026.12.6` (via `uvx`) took ~10 s for 10 MB.
- **Memory:** On the 3 h 40 min file, peak memory footprint on the 48 GB machine was ~12 GB for Nano and ~20 GB for Whisper turbo. Max RSS was much lower (5.3 GB and 3.2 GB). *(Inference: part of the footprint is MLX's GPU buffer cache and the whole file decoded in memory. Feeding the engine pre-cut ~10-minute pieces would likely cap it for 8–16 GB Macs. UNVERIFIED.)*
