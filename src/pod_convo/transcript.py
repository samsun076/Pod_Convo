"""Make the Transcript from the speech-to-text engine's words and the speaker labels (spec §6.3, §6.4).
Pure functions, no models.

Built from **words, not segments**: Cohere's segments are 35 s decode windows, Whisper's are rough
sentences, so neither is a good line. Every word keeps its own time.
"""

import re
from bisect import bisect_right

PARAGRAPH_PAUSE = 1.0  # seconds of quiet after a sentence end that starts a new paragraph
# Tuned on a real 1 h interview: fast talk rarely pauses 1 s (8 paragraphs, one 21 min long). So once a
# paragraph has run LONG_PARAGRAPH s, a SHORT_PAUSE after a sentence end is enough (~35 s paragraphs, max ~80 s).
LONG_PARAGRAPH = 30.0
SHORT_PAUSE = 0.3
SENTENCE_END = re.compile(r"[.?!…][\"'”’)\]]*$")
ONE_SPEAKER = "S1"  # until Find who is speaking runs, everything is one Speaker
MAX_SPEAKERS = 8
MIN_TALK = 60.0  # seconds: a Speaker with less talk than this is merged into the nearest one…
MIN_TALK_SHARE = 0.05  # …or less than this share of all talk, so a short clip keeps its real Speakers
FLIP_WORDS = 2  # at most this many words given to another Speaker mid-sentence is a tiny flip, smoothed away
FILLERS = {"um", "uh", "uhm", "er", "erm", "hmm", "mm", "mhm"}  # only these; "like", "you know", "so"… are real words
# Words people repeat on purpose ("no, no", "very, very"): a double of these is kept.
ON_PURPOSE = {"no", "yes", "yeah", "yep", "very", "really", "okay", "ok", "right", "bye", "ha", "hey", "more", "much",
              "many", "far", "long", "too", "never"}
GRAMMAR_DOUBLES = {"that", "had"}  # "I think that that is", "we had had": real when there's no comma between
# Words that go on a sentence rather than start one: a full stop just before one at a window edge is fake.
GOES_ON = {"of", "on", "to", "in", "into", "onto", "for", "with", "from", "at", "by", "than", "including", "about",
           "between", "through", "toward", "towards", "via", "whom", "whose", "is", "are", "was", "were", "be", "been",
           "has", "have", "had"}
PUNCTUATION = re.compile(r"^(.*?)([^\w'’]*)$", re.S)  # a word's text → (the word, the punctuation after it)


def words(raw: dict) -> list[dict]:
    """Every word in the engine's output as `{text, start, end}`, in order.

    Whisper starts each word with a space and splits some in two ("O" + "'Brien"); a piece with no
    leading space is glued onto the word before it.
    """
    return _words(raw)[0]


def _words(raw: dict) -> tuple[list[dict], set[int]]:
    """The words, plus where Cohere's 35 s windows start (the index of each window's first word but the first)."""
    found: list[dict] = []
    edges: set[int] = set()
    for segment in raw.get("segments", []):
        if found and raw.get("engine") == "cohere":
            edges.add(len(found))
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
    return found, {edge for edge in edges if edge < len(found)}


def assign(said: list[dict], turns: list[dict]) -> list[str]:
    """The Speaker of each word: the one who talks most during it; a word in no turn takes the nearest turn's.
    `turns` are exclusive (one Speaker at a time) and sorted by start."""
    starts = [turn["start"] for turn in turns]
    found = []
    for word in said:
        talk: dict[str, float] = {}
        before = bisect_right(starts, word["end"]) - 1  # the last turn that starts before the word ends
        k = before
        while k >= 0 and turns[k]["end"] > word["start"]:
            overlap = min(word["end"], turns[k]["end"]) - max(word["start"], turns[k]["start"])
            if overlap > 0:
                talk[turns[k]["speaker"]] = talk.get(turns[k]["speaker"], 0) + overlap
            k -= 1
        if talk:
            found.append(max(talk, key=talk.__getitem__))
            continue
        gap_before = word["start"] - turns[before]["end"] if before >= 0 else float("inf")
        gap_after = turns[before + 1]["start"] - word["end"] if before + 1 < len(turns) else float("inf")
        found.append(turns[before]["speaker"] if gap_before <= gap_after else turns[before + 1]["speaker"])
    return found


def keep_speakers(turns: list[dict]) -> list[dict]:
    """Only the turns of Speakers worth showing: at most 8, none with under ~1 min of talk. The words of the
    others then fall in gaps and go to the nearest Speaker kept (merged). The Speaker who talks most always stays."""
    talk: dict[str, float] = {}
    for turn in turns:
        talk[turn["speaker"]] = talk.get(turn["speaker"], 0) + turn["end"] - turn["start"]
    enough = min(MIN_TALK, MIN_TALK_SHARE * sum(talk.values()))
    ranked = sorted(talk, key=talk.__getitem__, reverse=True)
    kept = {s for i, s in enumerate(ranked[:MAX_SPEAKERS]) if i == 0 or talk[s] >= enough}
    return [turn for turn in turns if turn["speaker"] in kept]


def smooth(said: list[dict], speakers: list[str]) -> list[str]:
    """Tiny flips smoothed: 1–2 words given to another Speaker in the middle of one Speaker's sentence go back
    to that Speaker. A short reply that is a sentence of its own ("Yeah.") is real and stays."""
    speakers = list(speakers)
    i = 0
    while i < len(said):
        j = i
        while j + 1 < len(said) and speakers[j + 1] == speakers[i]:
            j += 1
        inside = 0 < i and j + 1 < len(said) and speakers[i - 1] == speakers[j + 1] != speakers[i]
        if (inside and j - i + 1 <= FLIP_WORDS and not SENTENCE_END.search(said[i - 1]["text"])
                and not SENTENCE_END.search(said[j]["text"])):
            speakers[i:j + 1] = [speakers[i - 1]] * (j - i + 1)
        i = j + 1
    return speakers


def mend_window_edges(said: list[dict], speakers: list[str], edges: set[int]) -> None:
    """Cohere reads each 35 s window as a whole clip, so it may end one with a fake full stop and start the next with
    a fake capital ("likely to wait. | To see the outcome"). At each window edge inside one Speaker's talk:
    - the full stop goes when the next word is lower case, goes on a sentence ("to", "of"…) or repeats the last word;
    - a capital goes when there's no sentence end before it and the word is seen in lower case elsewhere (so it isn't
      a name). When unsure, it's left alone."""
    lower = {_bare(word["text"]) for word in said if word["text"][:1].islower()}
    for i in sorted(edges):
        before, after = said[i - 1], said[i]
        if speakers[i - 1] != speakers[i]:
            continue
        bare, text = _bare(after["text"]), after["text"]
        if before["text"].endswith(".") and not before["text"].endswith(".."):
            if text[:1].islower() or bare in GOES_ON or bare == _bare(before["text"]):
                before["text"] = before["text"][:-1]
                after["text"] = text[:1].lower() + text[1:] if bare in lower or bare in GOES_ON else text
        elif not SENTENCE_END.search(before["text"]) and text[:1].isupper() and bare in lower:
            after["text"] = text[:1].lower() + text[1:]


def drop_fillers(said: list[dict], speakers: list[str]) -> tuple[list[dict], list[str]]:
    """Fillers dropped, with the commas and capitals around them fixed:
    "a model, um, broke out" → "a model broke out"; "Um, what's that?" → "What's that?"; "and then, uh." → "and then."
    """
    kept: list[dict] = []
    kept_speakers: list[str] = []
    capital = False  # the next word starts a sentence, because the filler did
    for word, speaker in zip(said, speakers):
        if capital and kept_speakers and kept_speakers[-1] != speaker:
            capital = False
        if _bare(word["text"]) not in FILLERS:
            if capital:
                word["text"] = _capitalised(word["text"])
                capital = False
            kept.append(word)
            kept_speakers.append(speaker)
            continue
        before = kept[-1] if kept and kept_speakers[-1] == speaker else None
        if before is None or SENTENCE_END.search(before["text"]):
            capital = True
            continue
        end = _punctuation(word["text"])
        stem, before_end = PUNCTUATION.match(before["text"]).groups()
        if re.search(r"[.?!…]", end):
            before["text"] = stem + end.strip(",;: ")  # the sentence ended on the filler: end it on the word before
        elif "," in end and before_end == ",":
            before["text"] = stem  # ", uh," – both commas were the filler's
    return kept, kept_speakers


def merge_stutters(said: list[dict], speakers: list[str]) -> tuple[list[dict], list[str]]:
    """A word said exactly twice in a row is merged ("I, I think" → "I think"). Kept when said 3+ times, or when it
    is an on-purpose repeat ("no, no", "very, very"). The word kept is the second, with its own time."""
    def same(i: int, j: int) -> bool:
        return (0 <= i < len(said) and 0 <= j < len(said) and speakers[i] == speakers[j]
                and _bare(said[i]["text"]) == _bare(said[j]["text"]) != "")

    drop = set()
    for i in range(len(said) - 1):
        first, bare = said[i]["text"], _bare(said[i]["text"])
        if (not same(i, i + 1) or same(i - 1, i) or same(i + 1, i + 2) or bare in ON_PURPOSE
                or SENTENCE_END.search(first) or (bare in GRAMMAR_DOUBLES and not _punctuation(first))):
            continue
        drop.add(i)
        if first[:1].isupper():
            said[i + 1]["text"] = _capitalised(said[i + 1]["text"])
    return ([w for i, w in enumerate(said) if i not in drop], [s for i, s in enumerate(speakers) if i not in drop])


def mark_cut_offs(said: list[dict], speakers: list[str]) -> None:
    """At each Speaker change: a line that stops mid-sentence ends with "—", and the next Speaker's first word
    gets a capital."""
    for i in range(1, len(said)):
        if speakers[i] == speakers[i - 1]:
            continue
        before = said[i - 1]
        if not SENTENCE_END.search(before["text"]):
            before["text"] = PUNCTUATION.match(before["text"]).group(1) + "—"
        said[i]["text"] = _capitalised(said[i]["text"])


def _bare(text: str) -> str:
    return re.sub(r"[^a-z']", "", text.lower())


def _punctuation(text: str) -> str:
    return PUNCTUATION.match(text).group(2)


def _capitalised(text: str) -> str:
    return text[:1].upper() + text[1:]


def paragraphs(said: list[dict], speakers: list[str] | None = None) -> list[list[dict]]:
    """Words grouped into paragraphs: a new one at every Speaker change, and inside a turn at a sentence end
    followed by a 1 s pause, or a 0.3 s pause once the paragraph is 30 s long."""
    speakers = speakers or [ONE_SPEAKER] * len(said)
    groups: list[list[dict]] = []
    for i, word in enumerate(said):
        if not groups or speakers[i] != speakers[i - 1] or _ends_paragraph(groups[-1], word):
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


def build(raw: dict, labels: dict | None = None) -> dict:
    """transcript.json: every line (Speaker id, start, end, text, word times) plus the Speaker list.

    `labels` is the speaker-label helper's output; without it (before Find who is speaking) all is one Speaker.
    """
    said, edges = _words(raw)
    turns = keep_speakers(sorted(labels["turns"], key=lambda turn: turn["start"])) if labels else []
    speakers = smooth(said, assign(said, turns)) if turns else [ONE_SPEAKER] * len(said)
    mend_window_edges(said, speakers, edges)
    said, speakers = drop_fillers(said, speakers)
    said, speakers = merge_stutters(said, speakers)
    mark_cut_offs(said, speakers)
    # Speakers are numbered S1, S2… in the order they first speak in the Transcript.
    ids = {raw_id: f"S{n}" for n, raw_id in enumerate(dict.fromkeys(speakers), start=1)} or {ONE_SPEAKER: ONE_SPEAKER}
    speakers = [ids[s] for s in speakers]
    lines, first = [], 0
    for group in paragraphs(said, speakers):
        lines.append({
            "speaker": speakers[first],
            "start": group[0]["start"],
            "end": group[-1]["end"],
            "text": " ".join(word["text"] for word in group),
            "words": group,
        })
        first += len(group)
    return {
        "speakers": [{"id": id, "name": None, "role": None, "confirmed": False} for id in ids.values()],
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
