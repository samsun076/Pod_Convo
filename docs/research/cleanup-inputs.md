# What do speech-to-text and speaker labels give us before clean-up?

**Date:** 2026-12-10
**Ticket:** [#22](https://github.com/samsun076/Pod_Convo/issues/22) (parent map [#1](https://github.com/samsun076/Pod_Convo/issues/1), blocks [#25](https://github.com/samsun076/Pod_Convo/issues/25))
**Builds on:** `docs/research/speech-to-text.md` (branch `research/speech-to-text`) and `docs/research/speaker-labels.md` (branch `research/speaker-labels`).
**Method:** Real runs on the owner's Mac (M4 Pro), plus primary sources: the Cohere model card, the mlx-audio port's README and source code, FluidAudio's docs and CLI, and OpenAI's speech-to-text guide. Anything I inferred is marked *(inference)*. Anything I couldn't check is marked **UNVERIFIED**.

---

## TL;DR

1. **Punctuation and capitals: yes, both engines give them already.** Clean-up does not need a punctuation model.
2. **Fillers: the engines behave in opposite ways.**
   - Cohere `verbatim` (our default) keeps "um" and "uh". It also keeps stutters like "I, I" and "and, and", and writes fillers with commas around them ("of course, uh, joined by").
   - Whisper turbo drops almost every filler and stutter on its own. It also smooths over false starts in crosstalk, which loses some real words.
3. **Word times: yes, both give a start and end time for every word.**
   - Cohere words have `{word, start, end}`, with no confidence score.
   - Whisper words have `{word, start, end, probability}`. They start with a space, about 3% are zero-length, and Whisper splits some words in two ("O" + "'Brien", "ride" + "-along"), so we'd have to glue those back together.
4. **Segments are useless as Transcript lines. Build everything from words.**
   - Cohere "segments" are just its 35-second processing windows. Each window is decoded on its own, so the model adds a **fake full stop and capital letter at the window edges** ("he is likely to wait. To see the outcome…"). That happened at about 1 in 3 edges on the 11-min clip.
   - Whisper segments are roughly sentences, but in a 3-person chat 27% of them still mix two speakers.
5. **Speaker turns line up with sentences in interviews, but not in banter.**
   - On a 2-person interview (Lex), all 7 speaker changes fell at a sentence end. No word overlapped two speakers.
   - On a 3-person comedy podcast (Conan), 23% of words overlapped two speakers (crosstalk). 26% of speaker changes fell mid-sentence with Cohere, and 53% with Whisper.
   - Nemotron 3 ran at ~400–470× real time and found the right number of speakers (2 and 3).
6. **Recommended clean-up is plain rules, no model:**
   - Delete true fillers (`um`, `uh`, `er`, `erm`, `hmm`, `mm`) and fix the commas around them.
   - Optionally collapse comma-marked stutters ("I, I" → "I"), but never "No, no, no".
   - Keep "like", "you know" and "I mean", because they're real words.
   - Mend the false full stops at Cohere's window edges.
   - Start a new paragraph at each speaker change, and inside long turns at sentence ends followed by a pause of ≥ 0.8–1 s (about every 20 s).

   Every kept word keeps its own time.
7. **Cohere's built-in `clean` mode is a good optional shortcut, but it isn't "light".**
   - It's a separate re-transcription, not a filter.
   - It removes "you know" as well as fillers and stutters.
   - On the Lex clip it changed one real phrase: "uh, ceasefire and energy" became "a ceasefire on energy".

---

## 1. What I ran

| Item | Detail |
|---|---|
| Machine | M4 Pro, 48 GB, macOS 27 |
| Speech-to-text | `mlx-audio 0.6.10` (still the latest on PyPI, 2026-12-10) with `CohereLabs/cohere-transcribe-2.0-nano`, `verbatim` and `clean`, `word_timestamps=True`. `mlx-whisper 0.4.3` with `whisper-large-v3-turbo` in three setups: defaults; `condition_on_previous_text=False` + `hallucination_silence_threshold=2.0` (the recommended fallback, "nocond"); and nocond plus a filler-rich `initial_prompt` |
| Speaker labels | FluidAudio CLI built from source (commit `21da845`, 2026-12-09): `fluidaudiocli nemotron3-diarize <wav> --variant offline --output x.rttm` |
| Clip A (new) | Team Coco, ["Sona Mocks Conan For Mispronouncing Common Words"](https://www.youtube.com/watch?v=gPcjyLOKLnk), first 3 min. Three people (Conan, Sona, Matt), lots of laughing and talking over each other |
| Clip B (reused from #6) | Lex Clips, ["How the war in Ukraine ends"](https://www.youtube.com/watch?v=FGZPAsmACxg), 11 min. Two people, an interview with clean turns. Lightly edited by the channel, so it has few fillers |
| Downloads | 4.3 MB of audio and the FluidAudio source and build. The models were already cached |

Speeds on clip A (3 min): Cohere Nano 2.9 s (verbatim) and 2.2 s (clean). Whisper turbo 15.7 s (defaults) and 9.0 s (nocond). Nemotron 3 took 0.44 s (409× real time). On the 11-min clip B, Nemotron took 1.4 s (466×).

Scripts and raw JSON stayed in a scratch folder and weren't committed.

---

## 2. What the speech-to-text output looks like

### 2.1 Shape

| | Cohere Nano via mlx-audio | mlx-whisper turbo |
|---|---|---|
| Top level | `text`, `segments[]` | `text`, `segments[]`, `language` |
| Segment fields | `start`, `end`, `text`, `words` | `id`, `seek`, `start`, `end`, `text`, `tokens`, `temperature`, `avg_logprob`, `compression_ratio`, `no_speech_prob`, `words` |
| What a segment *is* | One 35 s decode window (median 32 s). 6 segments in 3 min | Roughly one sentence (median 3.3 s). 85 segments in 3 min |
| Word fields | `word`, `text`, `start`, `end` (seconds, absolute). **No confidence** | `word` (with a leading space), `start`, `end`, `probability` |
| Punctuation | Attached to the word (`"hour,"`, `"Ukraine?"`) | Attached to the word |
| Word quirks | None seen. Hyphenated words stay whole (`ride-along`) | Splits some words into two "words" (`O` + `'Brien`, `ride` + `-along`, `large` + `-scale`). 16–19 zero-length words per 3 min |

Sources:
- mlx-audio port: "Long audio is split near quiet points in 35-second windows. Segment and word times are in seconds relative to the original recording." ([README](https://github.com/Neywa-Labs/mlx-audio/blob/main/mlx_audio/stt/models/cohere_asr_v2/README.md)). In the code, `generate()` takes 35 s windows, cuts each at the quietest 100 ms in its last 5 s, and decodes each window **from a fresh prompt with no previous text** (`mlx_audio/stt/models/cohere_asr_v2/cohere_asr_v2.py`, v0.6.10).
- The port has no standalone forced-alignment API, even though the model itself is a forced aligner ([model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0)).

### 2.2 Punctuation and capitals

Both engines give full sentence punctuation and capitals. On clip A, Cohere put a trailing punctuation mark on 148 of its 622 words; Whisper defaults did the same on 148 of 631. One difference: Whisper with `condition_on_previous_text=False` capitalises less (100 capitalised words against 137 for Cohere), because each 30 s window starts without context.

**The Cohere window-edge problem.** Each window is decoded as if it were a complete clip, so the model tends to end it with a full stop and start the next with a capital letter. On clip B, 15 of 20 window edges ended in `.?!`, and at least 6 of those were really mid-sentence. Whisper read the same spots as one sentence:

| Cohere (window edge at the bar) | Whisper turbo, same audio |
|---|---|
| "he is likely to wait. \| To see the outcome of two things" | "he is likely to wait to see the outcome of two things" |
| "but a country is not. \| Just the map or the front" | "But a country is not just the map or the front" |
| "or to meaningfully exhaust it. \| Economically." | "or to meaningfully exhaust it economically." |
| "dealing with is one. \| Of Russia's failed imperial transition" | "dealing with is one of Russia's failed imperial transition" |

At one edge Cohere also wrote "If \| If it turns out…" where Whisper has a single "If". The two words don't overlap in time (289.2 s and 289.9 s), so it may be a real stutter that Whisper hides. **UNVERIFIED.**

### 2.3 Fillers, stutters, false starts

| Clip A (3 min, chatty) | Cohere verbatim | Cohere clean | Whisper defaults | Whisper nocond | Whisper + filler prompt |
|---|---:|---:|---:|---:|---:|
| um / uh | 1 / 6 | 0 / 0 | 0 / 1 | 0 / 1 | 1 / 3 |
| "you know" | 4 | 1 | 3 | 3 | 4 |
| Immediate stutters ("I, I", "and, and") | kept | dropped | mostly dropped | mostly dropped | partly kept |
| Total words | 622 | 606 | 631 | 609 | 620 |

On clip B (11 min, edited interview), Cohere verbatim kept 12 um/uh. Whisper nocond and Cohere clean kept none.

- **Cohere** documents this behaviour: `verbatim` "keeps fillers such as 'uh' and repeated words"; `clean` "leaves them out" ([model card](https://huggingface.co/CohereLabs/cohere-transcribe-2.0)). Cohere reports an English disfluency F1 of 84.4% for Nano on the Nyra Verbatim Speech set (vendor number).
- **What `clean` actually removed** (clip A, all 10 changes): 6 um/uh, 2 × "you know", and stutters ("I, I", "I'm, I'm", "and, and"). On clip B it made 23 changes. 22 were fillers or stutters, and one changed real words: "uh, ceasefire **and** energy" became "**a** ceasefire **on** energy". So `clean` is a second transcription pass that can change words, not a filter on the verbatim text.
- **Whisper** drops fillers by default. OpenAI's guide lists "Preserving punctuation, capitalization, and filler words" as a reason to prompt ([OpenAI speech-to-text guide](https://developers.openai.com/api/docs/guides/speech-to-text)). In our test the filler prompt brought back only some of them (4 of 7 um/uh) and cost capitals and commas.
- **Whisper also changes real words in crosstalk.** Against Cohere on clip A there were 47 differences, not counting fillers. For example, Cohere's "We can't. These doors are you can't throw you on the inside" became "I'm gonna throw you out the back." That's not light clean-up we control. Which engine is right in each case is **UNVERIFIED** (no human transcript for clip A). It is one more reason to keep Cohere `verbatim` as the source of truth.

### 2.4 Pauses (for paragraphs)

Cohere word gaps are real pauses (median 0, no overlaps). On clip B (one speaker for long stretches), sentence ends followed by a pause happened this often:

| Pause after a sentence end | Count in 11 min | About one every |
|---|---:|---:|
| ≥ 0.5 s | 61 | 11 s |
| ≥ 0.8 s | 36 | 18 s |
| ≥ 1.0 s | 26 | 25 s |

So "new paragraph at a sentence end with a pause ≥ 0.8–1 s" gives paragraphs of roughly 20–25 s (about 60–80 words), which is about right for reading. *(inference; tune on real Episodes)*

---

## 3. How speaker turns line up

Method: each word gets the speaker with the most time overlap, or the nearest speaker if none overlaps (the WhisperX rule from `speaker-labels.md` §5). Consecutive same-speaker words form a turn.

| | Clip B (2-person interview), Cohere | Clip B, Whisper | Clip A (3-person banter), Cohere | Clip A, Whisper |
|---|---:|---:|---:|---:|
| Speakers found by Nemotron 3 | 2 | 2 | 3 | 3 |
| Words overlapping 2+ speakers | 0% | 0.1% | **23%** | **23%** |
| Words overlapping no speaker (nearest used) | 0.1% | 0.6% | 0% | 3.1% |
| Speaker changes | 7 | 7 | 46 | 60 |
| …that fall at a sentence end | **100%** | **100%** | 74% | 47% |
| Turns of ≤ 2 words ("Yeah.", "Oh.") | 0 | 0 | 9 | 17 |
| STT segments that contain 2+ speakers | 29% | 1% | **100%** | 27% |

Takeaways:
- **Never use STT segments as Transcript lines.** Cohere's windows always mixed speakers in banter. Split by word-level speaker instead.
- **Cohere's word times fit the speaker turns more tightly than Whisper's.** 0% of Cohere words fell outside every turn, against 3.1% for Whisper. Cohere also produced fewer one-word speaker flips (9 against 17). *(Whether those flips are right is UNVERIFIED: no hand-labelled speaker truth for clip A.)*
- **Nemotron's output overlaps in crosstalk.** That's expected: the FluidAudio docs describe "arrival-order speaker channels, 10 ms output resolution" and per-word "most activity" attribution ([Nemotron3.md](https://github.com/FluidInference/FluidAudio/blob/main/Documentation/Diarization/Nemotron3.md)). The max-overlap rule handles it.
- **Mid-sentence speaker changes need a punctuation touch.** Cohere punctuates a whole window without knowing who speaks. In banter, a turn can end without punctuation ("Matt Gorley, | how are you, Matt?"). The light fix: end the turn with "—" or "…" and capitalise the first word of the next turn. No words change.
- **Short backchannels** ("Yeah.", "Oh.", "Wow.") are real words, so keep them. Show them inline or as tiny turns. Don't merge them into the other speaker. That would change who said what.

---

## 4. Options for filler removal and paragraphing

| Option | What it does | Keeps every real word? | Keeps word times? | Verdict |
|---|---|---|---|---|
| **Rules on Cohere `verbatim` words** | Delete tokens in a short filler list. Fix the comma or capital around them. Optionally collapse comma-marked stutters | Yes (only fillers removed) | Yes, every kept word is untouched | **Recommended default** |
| Cohere `transcript_mode="clean"` | Model re-transcribes without fillers or stutters | Mostly. It also drops "you know" and can change words (1 real change in 1,740 words) | Yes, it has its own word times | Optional "extra tidy" setting. Costs one more pass (~2–3 s per 3 min) |
| Whisper defaults | Never outputs most fillers | No. It also smooths over false starts and crosstalk | Yes | Only as the fallback engine. Its output arrives already "cleaned" |
| Small disfluency-tagging models (research) | Tag each word as fluent or disfluent, then delete the tagged words. Examples: [Jamshid Lou & Johnson 2020](https://arxiv.org/abs/2004.05323) (code: [pariajm/joint-disfluency-detector-and-parser](https://github.com/pariajm/joint-disfluency-detector-and-parser), MIT, last push 2021); [Rocholl et al. 2021](https://arxiv.org/abs/2104.10769) (BERT models down to 1.3 MiB) | Yes, delete-only by design | Yes | Not worth it for v1. Both are trained on phone-call transcripts (Switchboard), there's no maintained Mac package, and I found no published Rocholl weights (**UNVERIFIED**). Only reconsider if the rules miss too much |
| LLM rewrite | Rewrites the text | No | No | Ruled out by the "no AI rewrite" decision |

### Proposed light clean-up rules *(inference: built from the data above; thresholds to tune on real Episodes)*

1. **Start from Cohere `verbatim` words** with speaker labels already assigned (§3).
2. **Fillers:** delete words whose letters-only lowercase form is in `{um, uh, uhm, er, erm, hmm, mm, mhm}`. Don't delete `oh`, `ah`, `like`, `you know`, `I mean`, `so` or `right`: they're real words or carry meaning. After a deletion:
   - Drop a comma that would now sit next to another comma, or at the start of a sentence ("of course, uh, joined" → "of course, joined").
   - If the filler started a sentence, capitalise the next word ("Um, and, and that's why" → "And, and that's why").
3. **Stutters (optional, default on):** collapse an immediate repeat of the same short word only when the engine put a comma between them ("I, I", "and, and", "it's, it's"). Keep repeats without a comma, and keep "No, no, no" / "Yeah, yeah". *(Rule: skip the words no/yeah/yes/okay/right.)* The dropped word's time span merges into the kept word.
4. **Window-edge mend:** at each Cohere window edge where the speaker is the same, the pause is < 0.5 s, and the first word of the next window is capitalised but isn't "I", a name or a known proper noun, drop the full stop and lower-case that word. Be conservative and leave it alone when unsure. *(A better fix, inference: feed mlx-audio our own audio pieces cut at speaker changes or long pauses, ≤ 35 s, so window edges land on real boundaries. `generate()` accepts arrays, so this is easy.)*
5. **Turn edges:** a turn that ends without `.?!` gets "—". The first word of every turn gets a capital.
6. **Paragraphs:** new paragraph at every speaker change. Inside a turn, also at a sentence end followed by a pause of ≥ 1.0 s, or if the paragraph passes ~90 s.
7. **Store the raw output too:** keep the raw verbatim words and the raw RTTM in the Episode folder, so the clean-up can be re-run or turned off without transcribing again.

---

## 5. Facts that affect other tickets

- **[#25](https://github.com/samsun076/Pod_Convo/issues/25) (clean-up design):** clean-up is a word-list transform with no model. Every Transcript word carries `{text, start, end, speaker}`. The Transcript view should render from words and turns, never from engine segments.
- **Fallback engine:** if Whisper is used, the clean-up rules mostly do nothing (no fillers to remove), but two extra steps are needed: re-join split words (a token starting with `'` or `-` attaches to the previous word), and give zero-length words a tiny duration. Its output may still differ from the speech in crosstalk.
- **Diarization:** Nemotron 3 via the FluidAudio CLI works with the cached `offline` model and writes RTTM. FluidAudio's own doc now says the Core ML repo is "gated until NVIDIA's public release". It downloaded fine here because the model was already cached, but re-check gating before relying on first-run downloads ([Nemotron3.md](https://github.com/FluidInference/FluidAudio/blob/main/Documentation/Diarization/Nemotron3.md)).
- **Confidence:** Cohere words have no confidence score, so "highlight words the engine was unsure of" isn't possible with the default engine.
