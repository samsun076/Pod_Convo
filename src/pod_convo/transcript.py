"""Make the Transcript from the speech-to-text engine's words (spec §6.4). Pure functions, no models.

Built from **words, not segments**: Cohere's segments are 35 s decode windows, Whisper's are rough
sentences, so neither is a good line. Every word keeps its own time.
"""

import re

PARAGRAPH_PAUSE = 1.0  # seconds of quiet after a sentence end that starts a new paragraph
# Tuned on a real 1 h interview: fast talk rarely pauses 1 s (8 paragraphs, one 21 min long). So once a
# paragraph has run LONG_PARAGRAPH s, a SHORT_PAUSE after a sentence end is enough (~35 s paragraphs, max ~80 s).
LONG_PARAGRAPH = 30.0
SHORT_PAUSE = 0.3
SENTENCE_END = re.compile(r"[.?!…][\"'”’)\]]*$")
ONE_SPEAKER = "S1"  # until Find who is speaking runs, everything is one Speaker


def words(raw: dict) -> list[dict]:
    """Every word in the engine's output as `{text, start, end}`, in order.

    Whisper starts each word with a space and splits some in two ("O" + "'Brien"); a piece with no
    leading space is glued onto the word before it.
    """
    found: list[dict] = []
    for segment in raw.get("segments", []):
        for word in segment.get("words") or []:
            said = word.get("word") or word.get("text") or ""
            text = said.strip()
            if not text:
                continue
            if found and not said[:1].isspace() and raw.get("engine") == "whisper":
                found[-1]["text"] += text
                found[-1]["end"] = max(found[-1]["end"], word["end"])
                continue
            found.append({"text": text, "start": float(word["start"]), "end": float(word["end"])})
    return found


def paragraphs(said: list[dict]) -> list[list[dict]]:
    """Words grouped into paragraphs: a new one at a sentence end followed by a 1 s pause, or a 0.3 s
    pause once the paragraph is 30 s long."""
    groups: list[list[dict]] = []
    for word in said:
        if not groups or _ends_paragraph(groups[-1], word):
            groups.append([])
        groups[-1].append(word)
    return groups


def _ends_paragraph(group: list[dict], next_word: dict) -> bool:
    last = group[-1]
    if not SENTENCE_END.search(last["text"]):
        return False
    pause = round(next_word["start"] - last["end"], 3)
    long = next_word["start"] - group[0]["start"] >= LONG_PARAGRAPH
    return pause >= PARAGRAPH_PAUSE or (long and pause >= SHORT_PAUSE)


def build(raw: dict) -> dict:
    """transcript.json: every line (Speaker id, start, end, text, word times) plus the Speaker list."""
    lines = [
        {
            "speaker": ONE_SPEAKER,
            "start": group[0]["start"],
            "end": group[-1]["end"],
            "text": " ".join(word["text"] for word in group),
            "words": group,
        }
        for group in paragraphs(words(raw))
    ]
    return {
        "speakers": [{"id": ONE_SPEAKER, "name": None, "role": None, "confirmed": False}],
        "lines": lines,
    }


def markdown(transcript: dict, video_id: str, title: str) -> str:
    """transcript.md, the people-readable twin. Each turn starts **Name**; each paragraph links to its second."""
    names = {
        speaker["id"]: speaker["name"] or f"Speaker {number}"
        for number, speaker in enumerate(transcript["speakers"], start=1)
    }
    out = [f"# {title}", ""]
    speaker = None
    for line in transcript["lines"]:
        second = int(line["start"])
        link = f"[{_clock(second)}](https://www.youtube.com/watch?v={video_id}&t={second}s)"
        heading = f"**{names[line['speaker']]}** {link}" if line["speaker"] != speaker else link
        speaker = line["speaker"]
        out += [heading, "", line["text"], ""]
    return "\n".join(out)


def _clock(second: int) -> str:
    return f"{second // 3600:02d}:{second // 60 % 60:02d}:{second % 60:02d}"
