"""Time links in Chat answers (spec §6.6 Time links, §9). The AI cites a Transcript line by its time, like
[00:12:34], and ends with a short list of its best moments, each with a quote. The app turns every citation into the
time of a real line and checks every quote is really there. A citation that points at nothing is dropped."""

import re

# [hh:mm:ss], [h:mm:ss] or [mm:ss]; a range ([a–b]) counts as its start
TIME = re.compile(r"\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:\s*[–-]\s*[\d:]+)?\]")
# the answer's closing list of moments: "Moments:", then one "[time] "quote"" per line
MOMENTS = re.compile(r"\n[ \t]*[*_]*Moments:?[*_]*[ \t]*(?:\n.*)?\Z", re.S | re.I)
STARTING = re.compile(r"\n[ \t]*M(?:o(?:m(?:e(?:n(?:t(?:s:?)?)?)?)?)?)?[ \t]*\Z")  # "Moments:" half written
QUOTE = re.compile(r"^\s*[-*•]?\s*(\[[^\]]+\])\s*[-–—:]?\s*[\"“”']?(.+?)[\"“”']?\s*$")
EXCERPT = 140  # longest hover quote taken from a line, in characters
FEWEST, MOST = 2, 4  # moment cards under an answer


def seconds(match: re.Match) -> int:
    h, m, s = match.groups()
    return int(h or 0) * 3600 + int(m) * 60 + int(s)


def clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def speaker_names(transcript: dict) -> dict[str, str]:
    """Speaker id → name, or "Speaker 1", "Speaker 2"… in list order."""
    return {s["id"]: s.get("name") or f"Speaker {n}" for n, s in enumerate(transcript["speakers"], start=1)}


def linked(text: str, url: str) -> str:
    """Every time in `text` as a Markdown link to the video at that second (`url`: the video's watch link)."""
    return TIME.sub(lambda match: f"[{clock(seconds(match))}]({url}&t={seconds(match)}s)", text)


def draft(text: str) -> str:
    """The answer so far as the user sees it: without the closing list of moments, even half written."""
    return STARTING.sub("", MOMENTS.sub("", text)).rstrip()


def check(text: str, transcript: dict) -> tuple[str, list[dict], list[dict]]:
    """A finished answer → (its text, its links, its moments). Each link and moment is {time, speaker, quote}.
    Every citation in the text becomes the time of the line it points at; one that points at nothing is dropped.
    Moments are the AI's own whose quotes are really in the Transcript, topped up from the links, 2–4 of them."""
    lines, names = transcript["lines"], speaker_names(transcript)
    ending = MOMENTS.search(text)
    body = text[:ending.start()] if ending else text

    moments: list[dict] = []
    for row in (ending.group(0).splitlines()[2:] if ending else []):
        quoted = QUOTE.match(row)
        at = TIME.fullmatch(quoted.group(1)) if quoted else None
        index = _said(lines, _line(lines, seconds(at)), quoted.group(2)) if at else None
        if index is not None and all(m["index"] != index for m in moments):
            moments.append({"index": index, "quote": quoted.group(2).strip()})

    links: list[dict] = []

    def point(match: re.Match) -> str:  # a citation and the spaces before it
        cited = TIME.search(match.group(0))
        index = _line(lines, seconds(cited))
        if index is None:
            return ""
        if all(link["index"] != index for link in links):
            links.append({"index": index})
        return f"{match.group(0)[:cited.start()]}[{clock(lines[index]['start'])}]"

    body = re.sub(r"[ \t]*" + TIME.pattern, point, body).strip()
    moments = moments[:MOST]
    for link in links:
        if len(moments) >= FEWEST:
            break
        if all(m["index"] != link["index"] for m in moments):
            moments.append({"index": link["index"]})

    quotes = {m["index"]: m["quote"] for m in moments if "quote" in m}

    def out(index: int) -> dict:
        line = lines[index]
        return {"time": line["start"], "speaker": names[line["speaker"]],
                "quote": quotes.get(index) or _excerpt(line["text"])}

    return body, [out(link["index"]) for link in links], [out(m["index"]) for m in moments]


def _line(lines: list[dict], at: int) -> int | None:
    """The line a citation points at: the one starting in that second, else the one being said then."""
    found = None
    for i, line in enumerate(lines):
        if int(line["start"]) == at:
            return i
        if line["start"] <= at:
            found = i
    return found if found is not None and at <= lines[found]["end"] + 1 else None


def _said(lines: list[dict], index: int | None, quote: str) -> int | None:
    """The line (the cited one, or one next to it) that really holds `quote`, word for word."""
    wanted = _words(quote)
    if index is None or not wanted:
        return None
    for near in (index, index - 1, index + 1):
        if 0 <= near < len(lines) and f" {wanted} " in f" {_words(lines[near]['text'])} ":
            return near
    return None


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", "", text.lower().replace("’", "'")).split())


def _excerpt(text: str) -> str:
    """A short quote from a line: its first sentence, cut at a word if long."""
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    return first if len(first) <= EXCERPT else first[:EXCERPT].rsplit(" ", 1)[0] + "…"
