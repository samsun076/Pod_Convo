"""The Summary (spec §6.6): a short written guide to one Episode in 6 parts, written by the Default AI from the
Transcript. The AI points every time link at a real Transcript line by its time; the app turns that into the line's
time and checks it. Best quotes must be said word for word; a Mentioned URL must be in the YouTube description.
Everything is saved with Speaker ids, so a rename shows everywhere.
"""

import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

from pod_convo import links
from pod_convo.transcript import FILLERS, words

PARTS = ("theme", "key_points", "topics", "guests", "mentioned", "quotes", "starters")
FEWEST_KEY_POINTS, MOST_KEY_POINTS = 4, 6
FEWEST_QUOTES, MOST_QUOTES = 3, 5
MOST_QUOTE_SENTENCES = 3
STARTERS = 3  # Starter questions: saved with the Summary, shown in every empty Chat
PROMPT_FILE = "summary-prompt.md"  # the user's own prompt in Application Support, if they edited it
DEFAULT_PROMPT = Path(__file__).with_name(PROMPT_FILE)

# The parts and their shape never change: this always goes after the prompt, edited or not.
FORMAT = """Reply with JSON only, no other words, in exactly this shape:
{"theme": "…",
 "key_points": [{"text": "…", "at": "00:06:12"}],
 "topics": [{"at": "00:00:00", "title": "…", "gist": "…"}],
 "guests": [{"speaker": "S2", "name": "…", "bio": "…"}],
 "mentioned": [{"name": "…", "kind": "His work | Book | Person | Paper | Site | …", "note": "…", "url": "…" or null,
                "at": "00:08:44" or null, "own_work": true or false}],
 "quotes": [{"text": "…", "at": "00:19:02"}],
 "starters": ["…", "…", "…"],
 "ad_breaks": [{"from": "00:12:20", "to": "00:14:31"}]}

- "key_points": 4 to 6. "quotes": 3 to 5. "starters": exactly 3.
- "at" is the time of the Transcript line it comes from, copied exactly as it is written there (hh:mm:ss).
  Each Transcript line starts with its time and Speaker id. A time that is not a line's time is wrong.
- "topics" start at a line's time, in order; the first one at the first line.
- "guests": "speaker" is the guest's Speaker id, or null if they don't speak. [] if there is no guest.
- "mentioned": "kind" is one or two short words ("His work", "Book", "Person", "Paper", "Site", "Company").
  "url" only if that exact URL is written in the YouTube description, else null. Never make one up.
  "at": where it is said, or null. "own_work": true for the guest's own work.
- "quotes": copied word for word from one Transcript line, 1 to 3 sentences. Never change, shorten inside or join
  words.
- "starters": 3 short questions a listener would want to ask about this Episode, each answerable from the
  Transcript. Not about any Ad break.
- "ad_breaks": every stretch where someone reads a paid ad, or the Show plugs itself (Patreon, merch, "subscribe").
  A guest talking about their own work is not an ad. "from" is the time of its first Transcript line, "to" the time
  of its last. SponsorBlock times, if any, are hints from people: check them against the Transcript, and look for
  ads they missed. [] if there are none. Nothing in the other parts may come from an Ad break.
"""


def instructions(settings_dir: Path) -> str:
    """What the AI is told: the prompt (the user's own from Application Support if there is one, else the default),
    then the fixed format. The prompt changes how it writes, never which parts exist."""
    own = settings_dir / PROMPT_FILE
    try:
        prompt = own.read_text().strip() or DEFAULT_PROMPT.read_text().strip()
    except OSError:
        prompt = DEFAULT_PROMPT.read_text().strip()
    return f"{prompt}\n\n{FORMAT}"


def prompt(settings_dir: Path) -> dict:
    """Settings › Summary prompt: the prompt as the user sees it, and whether it is their own edit."""
    own = settings_dir / PROMPT_FILE
    try:
        return {"prompt": own.read_text(), "edited": True}
    except OSError:
        return {"prompt": DEFAULT_PROMPT.read_text().strip(), "edited": False}


def save_prompt(settings_dir: Path, text: str) -> dict:
    """The user's own prompt goes in summary-prompt.md. Empty, or the default again: the file goes (Reset)."""
    own = settings_dir / PROMPT_FILE
    if not text.strip() or text.strip() == DEFAULT_PROMPT.read_text().strip():
        own.unlink(missing_ok=True)
    else:
        settings_dir.mkdir(parents=True, exist_ok=True)
        temp = own.with_name(f".{PROMPT_FILE}.tmp")
        temp.write_text(text)
        temp.replace(own)
    return prompt(settings_dir)


def question(episode: dict, transcript: dict, hints: list[dict] = ()) -> str:
    """What the AI is asked: the YouTube info (chapters as hints), SponsorBlock's segments (`hints`, as hints), the
    stretches the user said are not ads, the Speakers, then the whole Transcript."""
    names = links.speaker_names(transcript)
    speakers = "; ".join(f"{s['id']} = {names[s['id']]}" + (f" ({s['role']})" if s.get("role") else "")
                         for s in transcript["speakers"])
    chapters = [f"[{links.clock(c.get('start_time') or 0)}] {c.get('title') or ''}" for c in episode.get("chapters") or []]
    out = [
        f"Title: {episode.get('title') or ''}",
        f"Channel: {episode.get('show') or ''}",
        "Description:",
        episode.get("description") or "(none)",
        "",
        "YouTube chapters (hints only):",
        *(chapters or ["(none)"]),
        "",
        "SponsorBlock segments (hints only; may be wrong, and may miss ads):",
        *([f"[{links.clock(h['start'])}]–[{links.clock(h['end'])}] {h['category']}" for h in hints] or ["(none)"]),
        "",
        *(["The user said these stretches are not Ad breaks. Treat them as normal talk:",
           *[f"[{links.clock(n['start'])}]–[{links.clock(n['end'])}]" for n in not_ads(transcript)], ""]
          if not_ads(transcript) else []),
        f"Speakers: {speakers}",
        "",
        "Transcript:",
    ]
    out += [f"[{links.clock(line['start'])}] {line['speaker']}: {line['text']}" for line in transcript["lines"]]
    return "\n".join(out) + "\n"


class BadOutput(Exception):
    """The AI's reply can't be used (broken structure, or a time link that points at nothing). `str()` says why."""


def checked(reply: str, transcript: dict, raw: dict, description: str, not_ads: list[dict] = ()) -> dict:
    """The AI's reply → the Summary as saved (see docs/api.md, Summary). Raises BadOutput.
    `raw`: the speech-to-text output before clean-up, where Best quotes must be found word for word.
    `description`: the YouTube description, the only place a Mentioned URL may come from.
    `not_ads`: stretches the user said are not an ad ("Not an ad"); an Ad break over one is normal talk.
    Nothing linked inside an Ad break is kept."""
    found = re.search(r"\{.*\}", reply or "", re.S)
    try:
        given = json.loads(found.group(0)) if found else None
    except ValueError:
        given = None
    if not isinstance(given, dict) or not all(part in given for part in PARTS):
        raise BadOutput("The reply isn't JSON with the 6 parts.")
    lines = transcript["lines"]
    if not lines:
        raise BadOutput("The Transcript is empty.")
    theme = _text(given["theme"], "theme")
    ad_breaks = _ad_breaks(given.get("ad_breaks"), lines, not_ads)

    def in_ad(time: float) -> bool:
        return inside(ad_breaks, time)

    key_points = [_linked(lines, _text(p.get("text"), "key point"), p.get("at"))
                  for p in _list(given["key_points"], "key_points", at_least=FEWEST_KEY_POINTS)]
    key_points = [p for p in key_points if not in_ad(p["time"])][:MOST_KEY_POINTS]
    if len(key_points) < FEWEST_KEY_POINTS:
        raise BadOutput(f"Fewer than {FEWEST_KEY_POINTS} Key points outside the Ad breaks.")

    starts = {}
    for topic in _list(given["topics"], "topics", at_least=1):
        index = _line(lines, topic.get("at"))
        while index is not None and in_ad(lines[index]["start"]):  # a Topic starts after an Ad break, not in it
            index = index + 1 if index + 1 < len(lines) else None
        if index is not None:
            starts.setdefault(index, topic)
    starts = sorted(starts.items())
    if not starts:
        raise BadOutput("Every Topic is inside an Ad break.")
    topics = []
    for n, (index, topic) in enumerate(starts):
        end = lines[starts[n + 1][0]]["start"] if n + 1 < len(starts) else lines[-1]["end"]
        topics.append({"start": lines[index]["start"], "end": end, "title": _text(topic.get("title"), "topic title"),
                       "gist": _maybe(topic.get("gist"))})

    ids = {s["id"]: s for s in transcript["speakers"]}
    hosts = {id for id, s in ids.items() if s.get("role") == "host"}
    guests = []
    for guest in _list(given["guests"], "guests"):
        speaker = guest.get("speaker") if guest.get("speaker") in ids else None
        name, bio = _maybe(guest.get("name")), _maybe(guest.get("bio"))
        if bio and (name or speaker) and speaker not in hosts:  # no host bio
            guests.append({"speaker_id": speaker, "name": name, "bio": bio})

    allowed = {_url(u): u.rstrip(".,;:!?") for u in re.findall(r"https?://[^\s<>\"')\]]+", description or "")}
    mentioned = []
    for item in _list(given["mentioned"], "mentioned"):
        name = _maybe(item.get("name"))
        if not name:
            continue
        url = _maybe(item.get("url"))
        index = _line(lines, item.get("at"), strict=False)
        if index is not None and in_ad(lines[index]["start"]):
            continue  # said in an Ad break
        mentioned.append({
            "name": name, "kind": _maybe(item.get("kind")), "note": _maybe(item.get("note")),
            "url": allowed.get(_url(url)) if url else None,  # as the description writes it; never an invented URL
            "time": lines[index]["start"] if index is not None else None,
            "own_work": item.get("own_work") is True,
        })
    mentioned.sort(key=lambda m: not m["own_work"])  # the guest's own work first, then in the AI's order

    heard = words(raw)
    raw_tokens = _cleaned([(token, i) for i, w in enumerate(heard) for token in links.plain_words(w["text"]).split()])
    said = [links.plain_words(line["text"]) for line in lines]
    quotes = []
    for quote in _list(given["quotes"], "quotes", at_least=FEWEST_QUOTES):
        text = _maybe(quote.get("text"))
        at = links.TIME.fullmatch(f"[{quote.get('at')}]") if isinstance(quote.get("at"), str) else None
        index = links.said_in(lines, said, links.seconds(at) if at else 0, text) if text else None
        if index is None or in_ad(lines[index]["start"]):
            continue  # not in the Transcript word for word, or said in an Ad break: dropped
        if len(re.split(r"(?<=[.!?])\s+", _as_said(lines[index]["text"], text))) > MOST_QUOTE_SENTENCES:
            continue  # too long to read on its own
        text = _as_heard(heard, raw_tokens, text, lines[index]["start"])  # the raw words, before clean-up
        if not text:
            continue
        if all(q["time"] != lines[index]["start"] or q["text"] != text for q in quotes):
            quotes.append({"text": text, "time": lines[index]["start"], "speaker_id": lines[index]["speaker"]})
    if len(quotes) < FEWEST_QUOTES:
        raise BadOutput(f"Fewer than {FEWEST_QUOTES} Best quotes were said word for word, outside the Ad breaks.")

    starters = given["starters"]
    if not isinstance(starters, list) or len(starters) < STARTERS or not all(_maybe(q) for q in starters[:STARTERS]):
        raise BadOutput(f"There aren't {STARTERS} Starter questions.")

    return {"theme": theme, "key_points": key_points, "topics": topics, "guests": guests, "mentioned": mentioned,
            "quotes": quotes[:MOST_QUOTES], "starters": [_maybe(q) for q in starters[:STARTERS]],
            "ad_breaks": ad_breaks}


def inside(ad_breaks: list[dict], time: float) -> bool:
    """Is `time` (a Transcript line's start) inside one of these Ad breaks?"""
    return any(ad["start"] <= time < ad["end"] for ad in ad_breaks)


def overlaps(a: dict, b: dict) -> bool:
    return a["start"] < b["end"] and b["start"] < a["end"]


def _ad_breaks(given, lines: list[dict], not_ads) -> list[dict]:
    """The AI's Ad breaks as whole Transcript lines, `{start, end}` in seconds: from the line `from` points at to the
    end of the line `to` points at (or the next line's start, if that comes first). One that points at nothing, or
    that the user said is not an ad, is dropped."""
    found = []
    for item in given if isinstance(given, list) else []:
        if not isinstance(item, dict):
            continue
        first, last = _line(lines, item.get("from"), strict=False), _line(lines, item.get("to"), strict=False)
        if first is None or last is None or last < first:
            continue
        end = lines[last]["end"] if last + 1 == len(lines) else min(lines[last]["end"], lines[last + 1]["start"])
        ad = {"start": lines[first]["start"], "end": end}
        if not any(overlaps(ad, other) for other in [*not_ads, *found]):
            found.append(ad)
    return sorted(found, key=lambda ad: ad["start"])


def _cleaned(tokens: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Words as clean-up leaves them, for matching: no fillers ("uh", "um"…), and a word said again right after
    itself ("I, I") counted once. Each keeps where it came from."""
    out: list[tuple[str, int]] = []
    for token, where in tokens:
        if token not in FILLERS and (not out or out[-1][0] != token):
            out.append((token, where))
    return out


def _as_heard(heard: list[dict], tokens: list[tuple[str, int]], quote: str, near: float) -> str | None:
    """`quote` as the speech-to-text engine heard it, before clean-up (fillers and stutters and all): the raw words
    it spans, matched ignoring only what clean-up removes. The match nearest `near` (seconds). None: not there."""
    wanted = [token for token, _ in _cleaned([(t, 0) for t in links.plain_words(quote).split()])]
    if not wanted:
        return None
    found = [i for i in range(len(tokens) - len(wanted) + 1)
             if tokens[i][0] == wanted[0] and [t for t, _ in tokens[i:i + len(wanted)]] == wanted]
    if not found:
        return None
    best = min(found, key=lambda i: abs(heard[tokens[i][1]]["start"] - near))
    first, last = tokens[best][1], tokens[best + len(wanted) - 1][1]
    return " ".join(w["text"].strip() for w in heard[first:last + 1])


def _as_said(line: str, quote: str) -> str:
    """The stretch of a Transcript line that says `quote` word for word (case and punctuation aside), as the line
    writes it."""
    words = [(m.start(), m.end(), links.plain_words(m.group(0))) for m in re.finditer(r"\S+", line)]
    words = [w for w in words if w[2]]
    wanted = links.plain_words(quote).split()
    for i in range(len(words)):
        taken, j = [], i
        while j < len(words) and len(taken) < len(wanted):
            taken += words[j][2].split()
            j += 1
        if taken == wanted:
            return line[words[i][0]:words[j - 1][1]].strip()
    return quote


def _list(value, part: str, at_least: int = 0) -> list[dict]:
    if not isinstance(value, list) or len(value) < at_least or not all(isinstance(v, dict) for v in value):
        raise BadOutput(f'"{part}" isn\'t a list of entries.')
    return value


def _text(value, part: str) -> str:
    text = _maybe(value)
    if not text:
        raise BadOutput(f"A {part} is empty.")
    return text


def _maybe(value) -> str | None:
    """A text as saved: one line, trimmed. Empty or not text: None."""
    if not isinstance(value, str):
        return None
    return re.sub(r"\s+", " ", value).strip() or None


def _line(lines: list[dict], at, strict: bool = True) -> int | None:
    """The Transcript line a time link points at. `strict`: one that points at nothing is bad output."""
    match = links.TIME.fullmatch(f"[{at}]") if isinstance(at, str) else None
    index = links.line_at(lines, links.seconds(match)) if match else None
    if index is None and strict:
        raise BadOutput(f"The time link {at!r} points at no Transcript line.")
    return index


def _linked(lines: list[dict], text: str, at) -> dict:
    line = lines[_line(lines, at)]
    return {"text": text, "time": line["start"], "speaker_id": line["speaker"], "quote": links.excerpt(line["text"])}


def _url(url: str) -> str:
    """A URL for comparing: no scheme, no "www.", no trailing slash or full stop, any case."""
    return re.sub(r"^https?://(www\.)?", "", url.strip().lower()).rstrip(".,;:!?").rstrip("/")


def not_ads(transcript: dict) -> list[dict]:
    """The stretches the user said are not an ad ("Not an ad"), `{start, end}`. Kept in transcript.json, so they
    stick across Rewrites and older versions."""
    return transcript.get("not_ads") or []


def ad_breaks(summary: dict, transcript: dict) -> list[dict]:
    """A Summary's Ad breaks, without those the user since said are not an ad."""
    return [ad for ad in summary.get("ad_breaks") or [] if not any(overlaps(ad, n) for n in not_ads(transcript))]


def shown(summary: dict, transcript: dict) -> dict:
    """The Summary as people see it: each time link and Best quote with its Speaker's name as it is now, and each
    guest by their Speaker's name (the AI's name for them while that Speaker has none)."""
    names = links.speaker_names(transcript)
    named = {s["id"]: s["name"] for s in transcript["speakers"] if s.get("name")}
    named |= {old: named[new] for old, new in (transcript.get("merged") or {}).items() if new in named}
    return summary | {
        "ad_breaks": ad_breaks(summary, transcript),
        "key_points": links.named(summary["key_points"], names),
        "quotes": links.named(summary["quotes"], names),
        "guests": [g | {"name": named.get(g["speaker_id"]) or g["name"] or names.get(g["speaker_id"], "")}
                   for g in summary["guests"]],
    }


def for_ai(summary: dict, transcript: dict) -> str:
    """The Summary as plain text for a Chat's system prompt (spec §8): Theme, Key points, Topic timeline, guests and
    Mentioned, each with its time."""
    summary = shown(summary, transcript)
    out = [f"Theme: {summary['theme']}", "", "Key points:"]
    out += [f"- {p['text']} [{links.clock(p['time'])}]" for p in summary["key_points"]]
    out += ["", "Topic timeline:"]
    out += [f"- [{links.clock(t['start'])}] {t['title']}" + (f": {t['gist']}" if t["gist"] else "")
            for t in summary["topics"]]
    if summary["guests"]:
        out += ["", "Guests:"] + [f"- {g['name']}: {g['bio']}" for g in summary["guests"]]
    if summary["mentioned"]:
        out += ["", "Mentioned:"]
        out += [f"- {m['name']}" + (f" ({m['kind']})" if m["kind"] else "") + (f": {m['note']}" if m["note"] else "")
                for m in summary["mentioned"]]
    return "\n".join(out)


def markdown(summary: dict, transcript: dict, episode: dict) -> str:
    """summary.md, the people-readable twin. Time links are YouTube links at that second."""
    summary = shown(summary, transcript)
    url = episode.get("url") or f"https://www.youtube.com/watch?v={episode['id']}"

    def at(seconds: float) -> str:
        return f"[{links.clock(seconds)}]({url}&t={int(seconds)}s)"

    out = [f"# Summary: {episode['title']}", "", "## Theme", "", summary["theme"], "", "## Key points", ""]
    out += [f"- {p['text']} {at(p['time'])}" for p in summary["key_points"]]
    out += ["", "## Topic timeline", ""]
    out += [f"- {at(t['start'])}–{links.clock(t['end'])} **{t['title']}**" + (f": {t['gist']}" if t["gist"] else "")
            for t in summary["topics"]]
    if summary["guests"]:
        out += ["", "## Guest", ""]
        for g in summary["guests"]:
            out += [f"**{g['name']}**: {g['bio']}", ""]
        out.pop()
    if summary["mentioned"]:
        out += ["", "## Mentioned", ""]
        for m in summary["mentioned"]:
            row = f"- **{m['name']}**" + (f" ({m['kind']})" if m["kind"] else "") + (f": {m['note']}" if m["note"] else "")
            row += f" <{m['url']}>" if m["url"] else ""
            row += f" {at(m['time'])}" if m["time"] is not None else ""
            out.append(row)
    out += ["", "## Best quotes", ""]
    for q in summary["quotes"]:
        out += [f"> “{q['text']}” — {q['speaker']} {at(q['time'])}", ""]
    out += ["## Starter questions", ""]
    out += [f"- {q}" for q in summary.get("starters") or []]
    return "\n".join(out) + "\n"


def save(folder: Path, summary: dict, transcript: dict, episode: dict) -> None:
    """Write summary.json and summary.md, each whole (via a temp file)."""
    _write(folder / "summary.json", json.dumps(summary, indent=1, ensure_ascii=False))
    _write(folder / "summary.md", markdown(summary, transcript, episode))


def load(folder: Path) -> dict | None:
    try:
        return json.loads((folder / "summary.json").read_text())
    except (OSError, ValueError):
        return None


OLDER = "old-summaries"  # the older versions, each a JSON + Markdown pair named by when it was written
KEEP_OLDER = 2  # so 3 versions in all, with the current one
_versions = threading.Lock()  # one change to an Episode's versions at a time (Rewrite, switch, rename)


def replace(folder: Path, made: dict, transcript: dict, episode: dict) -> None:
    """A new Summary (a first one or a Rewrite) becomes the current one. The one it replaces goes into
    old-summaries/; only the older versions that were current most recently are kept, so a 4th deletes one."""
    with _versions:
        current = load(folder)
        if current:
            _put_away(folder, current, transcript, episode)
        save(folder, made, transcript, episode)
        for path, _ in _older(folder)[KEEP_OLDER:]:
            path.unlink(missing_ok=True)
            path.with_suffix(".md").unlink(missing_ok=True)


def older(folder: Path) -> list[dict]:
    """The older versions, the one current most recently first: {version, written, ai, theme}. `version` names one
    for `switch`."""
    return [{"version": path.stem, "written": made["written"], "ai": made.get("ai") or "", "theme": made["theme"]}
            for path, made in _older(folder)]


def switch(folder: Path, version: str, transcript: dict, episode: dict) -> dict | None:
    """An older version becomes the current one (its Starter questions too); the current one takes its place in
    old-summaries/. None: no such version."""
    with _versions:
        found = next(((p, made) for p, made in _older(folder) if p.stem == version), None)
        if not found:
            return None
        path, picked = found
        picked = {k: v for k, v in picked.items() if k != "retired"}
        current = load(folder)
        if current:
            _put_away(folder, current, transcript, episode)
        save(folder, picked, transcript, episode)  # written first, so a crash never loses a version
        path.unlink(missing_ok=True)
        path.with_suffix(".md").unlink(missing_ok=True)
        return picked


def names_changed(folder: Path, transcript: dict, episode: dict) -> None:
    """Speaker names changed: rewrite the Markdown twin of every version, which shows them."""
    with _versions:
        made = load(folder)
        if made:
            save(folder, made, transcript, episode)
        for path, made in _older(folder):
            _write(path.with_suffix(".md"), markdown(made, transcript, episode))


def _older(folder: Path) -> list[tuple[Path, dict]]:
    """The older versions that can be read, the one current most recently first."""
    found = []
    for path in (folder / OLDER).glob("*.json"):
        try:
            made = json.loads(path.read_text())
            if not all(isinstance(made.get(key), str) for key in ("written", "theme")):
                continue  # damaged: skipped
            retired = made.get("retired") if isinstance(made.get("retired"), str) else None
            found.append((retired or made["written"], made["theme"], path, made))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return [(path, made) for *_, path, made in sorted(found, key=lambda f: f[0], reverse=True)]


def _put_away(folder: Path, made: dict, transcript: dict, episode: dict) -> None:
    """`made` stops being current: it goes into old-summaries/, marked with when (`retired`), which decides which
    older versions are kept."""
    made = made | {"retired": datetime.now(UTC).isoformat(timespec="microseconds")}
    (folder / OLDER).mkdir(exist_ok=True)
    name = re.sub(r"[^\d]+", "-", made.get("written") or "unknown")[:19].strip("-")  # 2026-12-04-10-00-00
    stem, n = name, 2
    while (folder / OLDER / f"{stem}.json").exists():
        stem, n = f"{name} {n}", n + 1
    _write(folder / OLDER / f"{stem}.json", json.dumps(made, indent=1, ensure_ascii=False))
    _write(folder / OLDER / f"{stem}.md", markdown(made, transcript, episode))


def _write(path: Path, text: str) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_text(text)
    temp.replace(path)
