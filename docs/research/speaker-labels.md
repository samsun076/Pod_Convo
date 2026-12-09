# How do we label who is speaking, locally, and how well does it work?

**Date:** 2026-12-09
**Ticket:** [#7](https://github.com/samsun076/Pod_Convo/issues/7) (blocks [#11](https://github.com/samsun076/Pod_Convo/issues/11), the stack choice)
**Question:** Which local speaker-diarization options run on Apple Silicon in late 2026? For each: accuracy on 2–3 person podcasts, speed on 3–4 h audio, Mac GPU / Neural Engine (ANE) use, install friction (gated Hugging Face models), and licences for both code and weights. Then: how do speaker turns get merged with Whisper word timestamps, and how does "Speaker 1" become a real name?
**Method:** Primary sources only: official repos (read at the commits in [Appendix A](#appendix-a-source-snapshots)), model cards, the Hugging Face model API (for gating and licence tags), author papers, and author-run benchmarks. Anything I inferred or couldn't verify is marked **INFERRED** or **UNVERIFIED**. I downloaded no models and no audio, and ran nothing.

---

## TL;DR

1. **There's one clear default model: pyannote "community-1".** It's the open model that most other tools wrap. WhisperX, Argmax SpeakerKit and FluidAudio all use it. Its weights are CC-BY-4.0, so they're free to use and share as long as you give credit.
2. **Run it as a Core ML port, not the original Python version.** On a Mac, the Core ML builds (FluidAudio, Argmax SpeakerKit) use the Neural Engine. They need roughly **1–2 minutes for a 4-hour Episode**, against roughly 10+ minutes for PyTorch on the Mac GPU and hours on the CPU. Their copies of the model download **without a Hugging Face account or token**. The original Python download is gated, and it sends usage data home unless you switch that off.
3. **Accuracy is good but not perfect.** On YouTube-style conversation audio (VoxConverse), community-1 gets about **11% of speaking time wrong**. A newer NVIDIA model, **Nemotron 3 Diarization** (Sept 2026, permissive licence, max 8 speakers), scores better on most benchmarks (VoxConverse ≈ 8%). It does worse on long recordings like earnings calls, so it's worth a bake-off on real Episodes. Neither has a published score on 2–3 person podcasts specifically.
4. **Merging speakers with words is a solved, simple step.** Take the "one speaker at a time" (*exclusive*) diarization. Give each word the speaker who talks most during that word, and fill gaps with the nearest speaker. That is exactly what WhisperX does. Then group consecutive same-speaker words into Transcript turns.
5. **For names, have the AI read the Episode's YouTube title and description plus how people introduce themselves**, and propose "Speaker 1 = Lex Fridman". Show the evidence and let the user fix it with one click. Later, remember the hosts' voices per Show so they're named automatically. Don't let the AI move turn boundaries: research shows general-purpose LLMs make speaker errors *worse*.

### Recommendation

- **Default diarizer:** pyannote **community-1**, run through **FluidAudio's offline Core ML pipeline** (Apache-2.0 code; ungated CC-BY-4.0 Core ML weights). Use exclusive segments for merging with words.
- **Candidate to test before locking:** **Nemotron 3 Diarization** (OpenMDW-1.1, ungated, also in FluidAudio). Run both on 2–3 of the owner's real Episodes and keep whichever is right more often. ~1 hour of work.
- **If [#11](https://github.com/samsun076/Pod_Convo/issues/11) picks a Python stack:** call a small prebuilt FluidAudio command-line helper (a "sidecar") and read its JSON. Only fall back to `pyannote.audio` on MPS if that's not practical. In that case set `PYANNOTE_METRICS_ENABLED=0` and either ask users for a Hugging Face token or mirror the CC-BY-4.0 weights (**INFERRED** to be allowed; check before public release).
- **Avoid for an open-source app:** NVIDIA Sortformer v1 (non-commercial), DiariZen and Rev's reverb-diarization weights (non-commercial), Picovoice Falcon (needs an account key and online checks), WhisperX's diarization (just pyannote behind an HF token, CPU-only on Mac).
- **Names:** an LLM pass over YouTube metadata plus self-introductions, a one-click rename in the Hub, and later per-Show voice enrolment.

---

## 1. Options at a glance

"Gated" means Hugging Face makes you log in, accept terms and use a token before downloading. Gating was checked through `https://huggingface.co/api/models/<id>` on 2026-12-09.

| Option | What it is | Mac hardware | Code licence | Weights licence / gated? | Install friction for an open-source app |
|---|---|---|---|---|---|
| **pyannote.audio 4.2 + community-1** | The reference Python pipeline: powerset segmentation → WeSpeaker embeddings → VBx clustering | PyTorch CPU or MPS (Mac GPU). No ANE | MIT ([pyproject](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/pyproject.toml)) | CC-BY-4.0, **gated (`auto`)**: HF account + accept + token ([model card](https://huggingface.co/pyannote/speaker-diarization-community-1)) | High: HF account per user, Python ≥ 3.11, torch ≥ 2.11. Telemetry **on by default** (§4) |
| pyannote 3.1 (legacy) | Older pipeline | Same | MIT | MIT, **gated** (and needs gated `segmentation-3.0`) ([card](https://huggingface.co/pyannote/speaker-diarization-3.1)) | High. Superseded by community-1 |
| **FluidAudio** (FluidInference) | Swift / Core ML ports: offline community-1 (VBx), Nemotron 3, Sortformer, LS-EEND | **ANE** + CPU/GPU via Core ML ([README](https://github.com/FluidInference/FluidAudio)) | Apache-2.0 | Community-1 Core ML: "scoped" CC-BY-4.0, **not gated** ([HF](https://huggingface.co/FluidInference/speaker-diarization-coreml)). Nemotron 3 Core ML: OpenMDW-1.1, **not gated** ([HF](https://huggingface.co/FluidInference/nemotron-3-diarization-coreml)) | Low for users if we ship a prebuilt helper. No Homebrew bottle. The CLI is built with `swift run` (needs Xcode/CLT) ([CLI.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/CLI.md)). macOS 14+ (§3.2 crash note) |
| **Argmax SpeakerKit** (argmax-oss-swift) | Swift / Core ML port of community-1, merges with WhisperKit | Core ML | MIT ([README](https://github.com/argmaxinc/argmax-oss-swift)) | CC-BY-4.0, **not gated** ([HF](https://huggingface.co/argmaxinc/speakerkit-coreml)) | Same as FluidAudio. `argmax-cli diarize` / `transcribe --diarization` via `swift run`. Homebrew only has `whisperkit-cli` 1.1.1 (**UNVERIFIED** whether it includes diarization) ([brew](https://formulae.brew.sh/api/formula/whisperkit-cli.json)) |
| **NVIDIA Nemotron 3 Diarization** | Sortformer successor, end-to-end, ≤ 8 speakers, released 2026-09-23 | NeMo/PyTorch (CUDA-first). On Mac via FluidAudio Core ML (`offline` preset is GPU-only; others ANE) ([FluidAudio doc](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/Nemotron3.md)) | NeMo Apache-2.0 | **OpenMDW-1.1** (permissive), **not gated** ([card](https://huggingface.co/nvidia/Nemotron-3-Diarization), [licence](https://openmdw.ai/license/1-1)) | Low via FluidAudio. NeMo itself is heavy and CUDA-oriented |
| NVIDIA Streaming Sortformer v2 / v2.1 | End-to-end, **≤ 4 speakers** | As above | Apache-2.0 | v2: CC-BY-4.0. v2.1: NVIDIA Open Model License. Both ungated ([v2](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2), [NOML](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/)) | Low via FluidAudio. Weaker than Nemotron 3 on the benchmarks below |
| NVIDIA Sortformer v1 | Offline, ≤ 4 speakers, ~12 min max on a 48 GB GPU | — | — | **CC-BY-NC-4.0** ([card](https://huggingface.co/nvidia/diar_sortformer_4spk-v1)) | **Excluded**: non-commercial |
| **sherpa-onnx** (k2-fsa) | C++/ONNX runtime with Python/Swift/etc. APIs: pyannote segmentation-3.0 ONNX + 3D-Speaker or NeMo TitaNet embeddings + clustering | CPU, or `provider=coreml` ([source](https://github.com/k2-fsa/sherpa-onnx/blob/db3f67ad53a27f3ac1996c7bb16b947d1f5f674a/sherpa-onnx/csrc/offline-speaker-segmentation-model-config.cc)) | Apache-2.0 | Models on **GitHub Releases, no token** ([models](https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html)). Segmentation-3.0 upstream is MIT. Per-embedding licences not stated on that page (**UNVERIFIED**) | Lowest: `pip install sherpa-onnx`, small files. But it's the older 3.0-era segmentation with no VBx, and **no published DER** from the authors |
| **Senko** | Python: pyannote seg-3.0 (Core ML) + CAM++ embeddings (Core ML) + spectral clustering; borrows FluidAudio's segmentation | **ANE** + CPU ([README](https://github.com/narcotic-sh/senko)) | MIT | Models are bundled in the repo. CAM++ / 3D-Speaker are Apache-2.0 ([THIRD_PARTY_LICENSES](https://github.com/narcotic-sh/senko/blob/1bcb09041bfa170b4a5a4b0af92f66eff76204d5/THIRD_PARTY_LICENSES)) | Low (`uv pip install`, no token). Single-maintainer project. Clearly less accurate than community-1 (§2) |
| WhisperX 3.8.6 | Whisper + wav2vec2 alignment + **pyannote community-1** + word→speaker merge | Mac = CPU (`--device cpu`) per [README](https://github.com/m-bain/whisperX) | BSD-2-Clause | Uses gated community-1 → **HF token required** | High. Its value for us is the merge algorithm (§5), not the diarizer |
| whisper-diarization (MahmoudAshraf97) | Whisper + Demucs + NeMo MarbleNet/TitaNet + punctuation realignment | CUDA-oriented, no Mac guidance ([README](https://github.com/MahmoudAshraf97/whisper-diarization)) | BSD-2-Clause | NeMo models | Medium/high. "Overlapping speakers are not yet addressed" |
| DiariZen (BUT) | pyannote + WavLM, strong in papers | PyTorch | MIT | **CC-BY-NC-4.0** ([HF API](https://huggingface.co/api/models/BUT-FIT/diarizen-wavlm-large-s80-md)) | **Excluded**: non-commercial |
| Rev reverb-diarization-v1 | Segmentation model (also in sherpa-onnx) | — | — | **Non-commercial** ([sherpa-onnx models page](https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html)) | **Excluded** |
| Picovoice Falcon | Proprietary on-device engine | CPU | Apache-2.0 SDK | Needs an AccessKey; "internet connectivity to validate your AccessKey" ([README](https://github.com/Picovoice/falcon)) | **Excluded**: account plus online licence check |

---

## 2. Accuracy (DER = share of speaking time labelled wrong; lower is better)

**Nobody publishes DER on 2–3 person podcasts.** The closest proxies:
- **VoxConverse**: English YouTube "interviews, debates, and talk shows".
- **CALLHOME**: 2–4 person phone calls.
- **Earnings-21**: hour-long calls, a test of long-form stability.

Dataset descriptions are from [OpenBench BENCHMARKS.md](https://github.com/argmaxinc/OpenBench/blob/e13108070b9693f2646e4a3e22e4b2d0130d779f/BENCHMARKS.md). Results from different scorers or collars **aren't comparable**, so each source is listed separately.

### 2.1 Same harness, same scoring: Argmax OpenBench (M2 Ultra, run 2026-09-22, collar 0, overlap scored)

Source: [OpenBench BENCHMARKS.md](https://github.com/argmaxinc/OpenBench/blob/e13108070b9693f2646e4a3e22e4b2d0130d779f/BENCHMARKS.md). This is a vendor benchmark (Argmax sells SpeakerKit Pro), but its code is open.

| Dataset | community-1 (SpeakerKit) | Nemotron 3 | Sortformer v2(.1) | pyannoteAI precision-3 (paid cloud, for reference) |
|---|---|---|---|---|
| VoxConverse (YouTube talk) | 0.11 | **0.08** | 0.22 | 0.09 |
| CallHome (2–4 person calls) | 0.30 | **0.15** | 0.19 | 0.15 |
| Earnings-21 (long calls) | **0.10** | 0.20 | 0.45 | 0.10 |
| DIHARD-III | 0.22 | **0.13** | 0.21 | 0.14 |
| AMI-IHM (forced-alignment labels) | 0.36 | **0.09** | 0.18 | 0.30 |
| Average (11 sets) | 0.28 | **0.19** | 0.31 | 0.20 |
| **Speaker-count accuracy**, CallHome / VoxConverse | 42% / 44% | 92% / 53% | 82% / 28% | 82% / 44% |
| **Speed factor** (avg, × real time) | **558×** | 242× | 162× | 50× |

How to read this:
- **Nemotron 3** is better on short and medium conversations and far better at *counting* speakers.
- **community-1** is better on the one long-form set (Earnings-21) and about 2× faster.
- **community-1 often miscounts speakers on its own**, so it helps to pass a speaker count or range when we know it.

### 2.2 pyannote's own numbers (pyannote scorer, no collar, overlap scored)

From the [community-1 model card](https://huggingface.co/pyannote/speaker-diarization-community-1):

| | 3.1 (legacy) | community-1 | precision-2 (paid) |
|---|---|---|---|
| VoxConverse v0.3 | 11.2% | 11.2% | 8.5% |
| CALLHOME part 2 | 28.5% | 26.7% | 16.6% |
| AMI IHM | 18.8% | 17.0% | 12.9% |
| DIHARD 3 | 21.4% | 20.2% | 14.7% |

The paid cloud models (precision-2/3) are clearly better, but they upload audio and need an API key. That rules them out for a local, keyless app.

### 2.3 Nemotron 3 (NVIDIA's own numbers, collar 0, 30.4 s "offline-style" setting)

From the [model card](https://huggingface.co/nvidia/Nemotron-3-Diarization): DIHARD III 12.73%, CALLHOME-part2 9.10% (0.25 s collar), AMI SDM 11.14%. That's down from 19.09% / 10.32% / 21.42% for Sortformer v2.1. It's limited to **8 speakers**. "Podcasts" are listed as an intended use. Long-form use has "no maximum duration" via chunking, but **nobody has published results on a 3–4 h file** (**UNVERIFIED** for our case).

### 2.4 Mac ports vs the Python original

- **FluidAudio offline community-1** reports 20.3% DER on AMI-IHM with CLI defaults, against pyannote's published 17.0%. Tuned settings (step 0.1, min segment 0) give 18.3%. That's on an M5 Pro, 2026-10-30 ([Benchmarks.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Benchmarks.md)). So the Core ML port costs **about 1–3 DER points** at defaults.
- The same file shows an inconsistent "post-#801" 9.4%, which I don't rely on (**UNVERIFIED**).
- **Senko on Apple M3** (OpenBench harness): VoxConverse 0.139, AMI-IHM 0.275, Earnings-21 0.211 ([evaluation/README](https://github.com/narcotic-sh/senko/blob/1bcb09041bfa170b4a5a4b0af92f66eff76204d5/evaluation/README.md)). That's worse than community-1 on all three. It also outputs no overlap ([README](https://github.com/narcotic-sh/senko)).
- **sherpa-onnx** publishes speed (RTF) but no DER ([models page](https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html)). **UNVERIFIED** accuracy. I'd expect it to be near pyannote 3.x quality, since it uses the same segmentation-3.0 without VBx (**INFERRED**).

### 2.5 What this means for a 2–3 person podcast (INFERRED)

- With 2–3 distinct, well-mic'd voices, expect errors mostly at **turn edges, short interjections ("yeah", "right"), crosstalk, and ad reads or clips** that may become an extra "speaker".
- That's roughly VoxConverse-level, ~8–11% of speaking time.
- Most of the error sits in the timing of boundaries, not whole paragraphs on the wrong person. That's acceptable for a reading Transcript, as long as the user can rename speakers.
- Same-sex, similar-sounding co-hosts are the known worst case. Senko's README states "very similar voices can be merged into one speaker". The same physics applies to all embedding-based systems (**INFERRED**).

---

## 3. Speed on a 3–4 h Episode, and Mac hardware

| Pipeline | Reported speed | Source | ≈ 4 h Episode (**INFERRED** by division) |
|---|---|---|---|
| FluidAudio offline community-1 (Core ML, ANE) | RTFx 323 (AMI-SDM, M5 Pro). 122 / 65 (VoxConverse, two settings, hw not stated). 150× on M2 MacBook Air | [Benchmarks.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Benchmarks.md), [GettingStarted](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/GettingStarted.md) | ~45 s – 4 min |
| Argmax SpeakerKit community-1 | 558× average, M2 Ultra | [OpenBench](https://github.com/argmaxinc/OpenBench/blob/e13108070b9693f2646e4a3e22e4b2d0130d779f/BENCHMARKS.md) | ~30 s on M2 Ultra (slower on base chips) |
| Nemotron 3 (Argmax / Core ML) | 242× average, M2 Ultra | same | ~1 min |
| Senko | "1 hour in 7.7 seconds" on M3 | [README](https://github.com/narcotic-sh/senko) | ~30 s |
| pyannote community-1, PyTorch **MPS** | "about 20–25 RTFx on `mps`" (FluidAudio's measurement) | [Benchmarks.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Benchmarks.md) | ~10–12 min |
| pyannote community-1, PyTorch **CPU** | "about 1.5–2 RTFx on CPU" (same source) | same | **~2–2.7 h**: too slow |
| pyannote community-1, H100 (for reference) | 31 s per hour of audio | [pyannote README](https://github.com/pyannote/pyannote-audio) | — |
| sherpa-onnx | RTF 0.11–0.30 on one 57 s clip, hardware not stated | [models page](https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html) | ~26–72 min (**UNVERIFIED**: a tiny sample; clustering cost grows with length) |

The Argmax SDBench paper (Interspeech 2025) independently found that a Core ML pyannote pipeline can be **9.6× faster than pyannote v3 on PyTorch MPS** "while achieving comparable error rates", on an M2 Ultra ([arXiv 2507.16136](https://arxiv.org/abs/2507.16136)).

### 3.1 GPU or Neural Engine?

- **PyTorch / pyannote:** Mac GPU through MPS only. pyannote 4.1.0 added "compute WeSpeaker fbank features on MPS instead of falling back to CPU" ([CHANGELOG](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/CHANGELOG.md)). PyTorch cannot use the ANE.
- **Core ML ports (FluidAudio, SpeakerKit, Senko):** use the ANE plus CPU/GPU. FluidAudio: "inference offloaded to the Apple Neural Engine (ANE)" ([README](https://github.com/FluidInference/FluidAudio)). Nemotron 3's `offline` preset is "GPU-only (ANE compiler limit)". Its other presets are ANE ([Nemotron3.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/Nemotron3.md)).
- **sherpa-onnx:** CPU by default, with an optional `coreml` provider through onnxruntime.

### 3.2 Gotcha: macOS 14

FluidAudio documents an Apple BNNS bug on **macOS 14** that crashes Core ML predictions in the offline pipeline. It was fixed in macOS 15: "updating the OS is the confirmed remedy" ([GettingStarted](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/GettingStarted.md)). **Pod_Convo should require macOS 15+ if it uses this path.**

---

## 4. Install friction and licences (the open-source question)

### Gated downloads

The pyannote-hosted repos (`speaker-diarization-community-1`, `-3.1`, `segmentation-3.0`) report `gated: auto` from the HF API. Each user would have to create an HF account, accept the terms and paste a token. The 3.1 card says the gate exists so maintainers can learn their user base and "may email users about premium pipelines and paid services" ([3.1 card](https://huggingface.co/pyannote/speaker-diarization-3.1)). WhisperX inherits this ("Hugging Face access token (read)", [README](https://github.com/m-bain/whisperX)).

### Ungated copies of the same model already exist

- FluidAudio's Core ML community-1 bundle and Argmax's `speakerkit-coreml` are both `gated: False`, CC-BY-4.0.
- Nemotron 3, Sortformer v2/v2.1 and sherpa-onnx's GitHub-hosted models are ungated too.
- This is legal because **CC-BY-4.0 allows redistribution with attribution**, and the community-1 card says it "will always remain freely accessible". The HF gate is a download form, not a licence term (**INFERRED**; check with a lawyer before a public release).

### Telemetry

`pyannote.audio` 4.x ships `metrics_enabled: true` in its telemetry config ([config.yaml](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/src/pyannote/audio/telemetry/config.yaml)). It sends model origin, file duration and speaker-count arguments to `otel.pyannote.ai`. It can be switched off with `PYANNOTE_METRICS_ENABLED=0` ([README](https://github.com/pyannote/pyannote-audio)). The README calls it "optional", but by default it's on. A local, privacy-first app must turn it off.

### Licences that are safe to ship

| | Code | Weights |
|---|---|---|
| community-1 (via FluidAudio / SpeakerKit) | Apache-2.0 / MIT | CC-BY-4.0: keep an attribution NOTICE |
| Nemotron 3 | Apache-2.0 (FluidAudio) | OpenMDW-1.1: broad grant "to deal in the Model Materials without restriction"; keep a copy of the agreement and its notices; rights end if you sue over the model ([OpenMDW-1.1](https://openmdw.ai/license/1-1)) |
| Sortformer v2.1 | — | NVIDIA Open Model License: commercial OK; needs a "Licensed by NVIDIA Corporation…" notice and has a guardrail/litigation termination clause ([NOML](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/)) |
| Not safe | — | Sortformer v1, DiariZen, reverb-diarization (all non-commercial). Falcon (account key) |

**Note:** FluidAudio's README says Sortformer is under the "NVIDIA Open Model License", but its Core ML repo is tagged CC-BY-4.0 and NVIDIA's v2 card says CC-BY-4.0. The likely explanation is that v2 is CC-BY and v2.1 is NOML (**INFERRED**). It doesn't matter for us if we don't ship Sortformer.

---

## 5. Merging speaker turns with Whisper word timestamps

### What existing tools do (all verified in source or docs)

- **WhisperX** (`assign_word_speakers`, [diarize.py L185–253](https://github.com/m-bain/whisperX/blob/8d8e43bf3698dd1df4b011c0f1a8dd1d468ae365/whisperx/diarize.py#L185-L253)): for each word, it finds every diarization turn that overlaps the word. It sums the overlap per speaker and picks the speaker with the most overlap. With `fill_nearest=True`, a word that overlaps nobody gets the nearest speaker in time. The same is then done per segment. It uses pyannote's regular, possibly overlapping output.
- **pyannote community-1** also returns an **exclusive** diarization, where only one speaker is active at any moment. It exists to "simplif[y] the reconciliation between fine-grained speaker diarization timestamps and (sometimes not so precise) transcription timestamps" ([CHANGELOG 4.0.0](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/CHANGELOG.md)). FluidAudio exposes the same thing as `exclusiveSegments` / `--exclusive-segments`: "Set it to `true` when you need one speaker at a time, for example to attribute ASR words" ([GettingStarted](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/GettingStarted.md)).
- **Argmax SpeakerKit** has `addSpeakerInfo(to:)`. Its default `.subsegment` strategy splits Whisper segments at word gaps before assigning speakers ([README](https://github.com/argmaxinc/argmax-oss-swift)).
- **Nemotron 3 in FluidAudio:** "per word, the speaker slot with the most activity over the word's span" ([Nemotron3.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/Nemotron3.md)).
- **whisper-diarization** first fixes word times with CTC forced alignment, then nudges speaker boundaries to the nearest sentence punctuation ([README](https://github.com/MahmoudAshraf97/whisper-diarization)).

### Proposed Pod_Convo merge (INFERRED design, built only from the techniques above)

1. Run diarization with **exclusive** output.
2. For each Transcript word (with start and end), pick the speaker with the most overlap. If nobody overlaps, use the nearest speaker (WhisperX logic).
3. **Smooth:** if a run of ≤ 2 words or < ~0.5 s is sandwiched between the same other speaker, absorb it into that speaker, unless it's a whole sentence. Move turn boundaries to the nearest sentence end when they fall within ~1 s of it. The thresholds are guesses to tune on real Episodes.
4. Group consecutive same-speaker words into **turns**. Each turn stores `speaker_id`, `start` and `end`, which feed the "jump to this moment in the video" links.
5. Keep the raw diarization (RTTM or JSON) in the Episode folder, so names or the merge can be redone without re-running models.

**Dependency on [#6](https://github.com/samsun076/Pod_Convo/issues/6):** the merge is only as good as the word timestamps. WhisperX adds wav2vec2 forced alignment because Whisper's own word times are imprecise ([README](https://github.com/m-bain/whisperX)). Whatever speech-to-text #6 picks must output **reliable per-word start/end times**.

---

## 6. Turning "Speaker 1/2" into real names

### 6.1 LLM naming pass (v1)

**Inputs** (all local):
- yt-dlp metadata: `title`, `description`, `channel`, `uploader`, `tags` ([yt-dlp output template fields](https://github.com/yt-dlp/yt-dlp#output-template)).
- For each speaker: the total talk time and their first few turns. Hosts usually say "I'm X, and today my guest is Y".

**Ask the AI** (the user's own `claude` / `codex`, per [#2](https://github.com/samsun076/Pod_Convo/issues/2)) to return JSON such as `{"SPEAKER_00": {"name": "…", "role": "host|guest|other", "confidence": …, "evidence": "<quote + timestamp>"}}`. Allow "unknown".

**In the Hub:** show the proposed names with their evidence, and give each name a one-click rename. Store the result in the Episode folder (e.g. `speakers.json`) so the Transcript, Summary and Chat all use it.

**This is INFERRED design.** I found no primary-source benchmark of LLM *naming* accuracy.

### 6.2 Don't let the LLM re-cut the turns

Google's DiarizationLM paper ([arXiv 2401.03506](https://arxiv.org/abs/2401.03506)) found that zero- and one-shot PaLM 2 made word-level speaker errors **worse** than the baseline. For example, Fisher WDER went from 5.32% to 11.36–16.58%. Only a *fine-tuned* model helped (−55.5% relative). These are 2023-era models, but the lesson holds: use the LLM for **names, not boundaries**.

### 6.3 Voice enrolment per Show (later, v1.1+)

- Both stacks give one voice-print vector per speaker:
  - pyannote: `DiarizeOutput.speaker_embeddings` ([source](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/src/pyannote/audio/pipelines/speaker_diarization.py)). WhisperX exposes it as `return_embeddings`.
  - FluidAudio: `speakerDatabase` (256-d WeSpeaker) and `embedSpans`, and it supports "Known Speaker Recognition" with pre-loaded profiles ([GettingStarted](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/Diarization/GettingStarted.md)).
- **Plan (INFERRED):** once the user confirms "SPEAKER_00 = Lex Fridman", save that speaker's embedding in the **Show** folder. On later Episodes of the same Show, compare embeddings (cosine similarity) and auto-label strong matches as the recurring host. Guests still go through §6.1.
- The match threshold needs tuning (**UNVERIFIED**).
- Voice prints are biometric-ish data, so keep them local and deletable.

### 6.4 Speaker count as a hint

pyannote accepts `num_speakers` or `min_speakers` / `max_speakers` ([source](https://github.com/pyannote/pyannote-audio/blob/8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d/src/pyannote/audio/pipelines/speaker_diarization.py)). Given community-1's weak speaker counting (§2.1), a range taken from metadata could help, e.g. `min=2, max=named+2` (**INFERRED**). I didn't find a speaker-count option in FluidAudio's offline config docs; it has a clustering threshold instead (**UNVERIFIED**).

---

## 7. Facts that affect other tickets

- **[#11 stack](https://github.com/samsun076/Pod_Convo/issues/11):** the fast, token-free path is Swift / Core ML (FluidAudio, SpeakerKit). A Python stack can still use it through a prebuilt command-line helper that emits JSON. Senko shows Python using FluidAudio's Core ML models. Pure-Python pyannote is ~10× slower on MPS and needs an HF token per user.
- **[#6 speech-to-text](https://github.com/samsun076/Pod_Convo/issues/6):** two libraries bundle STT and diarization:
  - FluidAudio also does Parakeet speech-to-text on the ANE, with word timings in JSON ("~190x real time on M4 Pro") ([README](https://github.com/FluidInference/FluidAudio), [CLI.md](https://github.com/FluidInference/FluidAudio/blob/752caf5e20e48a576f131a50edc7c15db1cde424/Documentation/CLI.md)).
  - Argmax OSS bundles WhisperKit with SpeakerKit and an `argmax-cli transcribe --diarization` merge.

  Whichever STT is picked must give accurate word times.
- **Setup experience ([#1](https://github.com/samsun076/Pod_Convo/issues/1) "not yet specified"):**
  - Require macOS 15+ (§3.2).
  - Models are ~100–190 MB, downloaded on first run from ungated HF repos, or bundled.
  - No account needed.
- **Episode folder:** add raw diarization output plus `speakers.json` (names, evidence, confirmed flag).

---

## Appendix A: Source snapshots

| Source | Version / commit read |
|---|---|
| pyannote/pyannote-audio | `8edacbbfe59c081a444ea86af2c3bf70ba4a8e1d` (after v4.2.0, released 2026-12-03) |
| m-bain/whisperX | `8d8e43bf3698dd1df4b011c0f1a8dd1d468ae365` (latest release v3.8.6) |
| FluidInference/FluidAudio | `752caf5e20e48a576f131a50edc7c15db1cde424` (latest release v0.18.6, 2026-12-08) |
| argmaxinc/argmax-oss-swift | `131999b83529ececab6b0255c374e55ca9684e6f` |
| argmaxinc/OpenBench | `e13108070b9693f2646e4a3e22e4b2d0130d779f` (diarization runs dated 2026-09-22) |
| narcotic-sh/senko | `1bcb09041bfa170b4a5a4b0af92f66eff76204d5` |
| k2-fsa/sherpa-onnx | `db3f67ad53a27f3ac1996c7bb16b947d1f5f674a` (latest release v2.0.4) |
| Hugging Face gating / licence tags | `https://huggingface.co/api/models/<id>`, queried 2026-12-09 |

## Appendix B: What I did not verify

- **No local runs.** All speed and DER figures are the authors' or vendors' own. Nobody publishes a DER on a 2–3 person, 3–4 h podcast. The §Recommendation bake-off fills that gap.
- **Some sources are vendors.** OpenBench is run by Argmax, which sells a Pro SDK. The FluidAudio numbers come from FluidInference.
- **Legal reading.** Mirroring CC-BY-4.0 weights is fine despite the HF gate (**INFERRED**, not legal advice).
- **Homebrew.** Whether Homebrew's `whisperkit-cli` 1.1.1 includes diarization is unchecked.
