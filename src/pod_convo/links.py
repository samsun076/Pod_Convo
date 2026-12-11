"""Time links in Chat answers (spec §6.6 Time links, §9). The AI cites a Transcript line by its time, like
[00:12:34], and ends with a short list of its best moments, each with a quote. The app turns every citation into the
time of a real line and checks every quote is really there. A citation that points at nothing is dropped."""

import re

# [hh:mm:ss], [h:mm:ss], [mm:ss] or a stray 4-part [00:hh:mm:ss]; a range ([a–b]) counts as its start
TIME = re.compile(r"\[(\d{1,2}(?::\d{1,2}){0,2}:\d{2})(?:\s*[–-]\s*[\d:]+)?\]")
HOURS = 24  # a short [mm:ss] may be in any hour of an Episode up to this long
# the answer's closing list of moments: "Moments:", then one "[time] "quote"" per line
MOMENTS = re.compile(r"\n[ \t]*[*_]*Moments:?[*_]*[ \t]*(?:\n.*)?\Z", re.S | re.I)
STARTING = re.compile(r"\n[ \t]*M(?:o(?:m(?:e(?:n(?:t(?:s:?)?)?)?)?)?)?[ \t]*\Z")  # "Moments:" half written
QUOTE = re.compile(r"^\s*[-*•]?\s*(\[[^\]]+\])\s*[-–—:]?\s*[\"“”']?(.+?)[\"“”']?\s*$")
EXCERPT = 140  # longest hover quote taken from a line, in characters
FEWEST, MOST = 2, 4  # moment cards under an answer


def seconds(match: re.Match) -> int:
    return times(match)[0]


def times(match: re.Match) -> list[int]:
    """What a cited time may mean, likeliest first. [mm:ss] may be in any hour (the AI sometimes drops the hour);
    a 4-part one is [hh:mm:ss] with a stray part, at the front or (like a video timecode's frames) at the end."""
    parts = [int(part) for part in match.group(1).split(":")]
    if len(parts) == 2:
        return [h * 3600 + parts[0] * 60 + parts[1] for h in range(HOURS)]
    if len(parts) == 4:
        return [parts[1] * 3600 + parts[2] * 60 + parts[3], parts[0] * 3600 + parts[1] * 60 + parts[2]]
    return [parts[0] * 3600 + parts[1] * 60 + parts[2]]


def clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def speaker_names(transcript: dict) -> dict[str, str]:
    """Speaker id → name as it is now. Unnamed: "Speaker 2" for S2, so a number never changes when another Speaker
    is merged away. A merged Speaker's old id gives the name of the one it went into."""
    names = {s["id"]: s.get("name") or unnamed(s["id"], n) for n, s in enumerate(transcript["speakers"], start=1)}
    return names | {old: names[new] for old, new in (transcript.get("merged") or {}).items() if new in names}


def unnamed(id: str, place: int) -> str:
    number = re.fullmatch(r"S(\d+)", id)
    return f"Speaker {number.group(1) if number else place}"


def linked(text: str, url: str) -> str:
    """Every time in `text` as a Markdown link to the video at that second (`url`: the video's watch link)."""
    return TIME.sub(lambda match: f"[{clock(seconds(match))}]({url}&t={seconds(match)}s)", text)


def named(items: list[dict], names: dict[str, str]) -> list[dict]:
    """Links or moments as people see them: each with its Speaker's name as it is now."""
    return [item | {"speaker": names.get(item.get("speaker_id"), item.get("speaker", ""))} for item in items]


def draft(text: str) -> str:
    """The answer so far as the user sees it: without the closing list of moments, even half written."""
    return STARTING.sub("", MOMENTS.sub("", text)).rstrip()


def check(text: str, transcript: dict) -> tuple[str, list[dict], list[dict]]:
    """A finished answer → (its text, its links, its moments). Each link and moment is {time, speaker_id, quote}:
    the Speaker's id, so a rename reaches it (see `named`).
    Every citation in the text becomes the time of the line it points at; one that points at nothing is dropped.
    A moment's quote is looked for in the whole Transcript, so it also puts right a time with a wrong hour.
    Moments are the AI's own whose quotes are really in the Transcript, topped up from the links, 2–4 of them."""
    lines = transcript["lines"]
    ending = MOMENTS.search(text)
    body = text[:ending.start()] if ending else text

    moments: list[dict] = []
    moved: dict[int, int] = {}  # a cited time → the line its quote is really in (the AI may get the hour wrong)
    rows = ending.group(0).splitlines()[2:] if ending else []
    said = [plain_words(line["text"]) for line in lines] if rows else []
    for row in rows:
        quoted = QUOTE.match(row)
        at = TIME.fullmatch(quoted.group(1)) if quoted else None
        index = said_in(lines, said, seconds(at), quoted.group(2)) if at else None
        if index is None:
            continue
        moved[seconds(at)] = index
        if all(m["index"] != index for m in moments):
            moments.append({"index": index, "quote": quoted.group(2).strip()})

    # the times that can only mean one thing (a full [hh:mm:ss], a checked moment): a short or odd time is read as
    # the one nearest them
    sure = [lines[m["index"]]["start"] for m in moments]
    sure += [times(cited)[0] for cited in TIME.finditer(body) if len(times(cited)) == 1]

    def where(cited: re.Match) -> int | None:
        if seconds(cited) in moved:
            return moved[seconds(cited)]
        if len(times(cited)) == 1 and not starts_at(lines, seconds(cited)):
            # A full time no line starts at: the AI copies a line's own time, so it may have got the hour wrong.
            # A line that starts at that minute and second in another hour is the one it meant.
            other = [i for i, line in enumerate(lines)
                     if int(line["start"]) % 3600 == seconds(cited) % 3600 and int(line["start"]) != seconds(cited)]
            if other:
                return min(other, key=lambda i: abs(lines[i]["start"] - seconds(cited)))
        found = [(at, i) for at in times(cited) if (i := line_at(lines, at)) is not None]
        if len(found) > 1 and sure:
            found.sort(key=lambda hit: min(abs(hit[0] - other) for other in sure))
        return found[0][1] if found else None

    links: list[dict] = []

    def point(match: re.Match) -> str:  # a citation and the spaces before it
        cited = TIME.search(match.group(0))
        index = where(cited)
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
        return {"time": line["start"], "speaker_id": line["speaker"], "quote": quotes.get(index) or excerpt(line["text"])}

    return body, [out(link["index"]) for link in links], [out(m["index"]) for m in moments]


def line_at(lines: list[dict], at: int) -> int | None:
    """The line a citation points at: the one starting in that second, else the one being said then."""
    found = None
    for i, line in enumerate(lines):
        if int(line["start"]) == at:
            return i
        if line["start"] <= at:
            found = i
    return found if found is not None and at <= lines[found]["end"] + 1 else None


def starts_at(lines: list[dict], at: int) -> bool:
    """Does a line start in that second (as the Transcript writes its time)?"""
    return any(int(line["start"]) == at for line in lines)


def said_in(lines: list[dict], said: list[str], at: int, quote: str) -> int | None:
    """The line that really holds `quote`, word for word (`said`: each line's words); if more than one does, the one
    nearest the cited time `at`. None: it was never said."""
    wanted = f" {plain_words(quote)} "
    found = [i for i, words in enumerate(said) if wanted.strip() and wanted in f" {words} "]
    return min(found, key=lambda i: abs(lines[i]["start"] - at), default=None)


def plain_words(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", "", text.lower().replace("’", "'")).split())


def excerpt(text: str) -> str:
    """A short quote from a line: its first sentence, cut at a word if long."""
    first = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    return first if len(first) <= EXCERPT else first[:EXCERPT].rsplit(" ", 1)[0] + "…"
