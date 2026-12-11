"""Chats about an Episode (spec §8, §9 Chat). Each is saved in the Episode folder as `chats/<start time> <name>.json`
plus a Markdown twin. The AI answering is the one the Chat started with: the user's own `claude` (one helper per open
Chat, see claude.py) or `codex` (one thread each on a shared app-server, see codex.py)."""

import json
import queue
import re
import secrets
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pod_convo import claude, links, summary
from pod_convo.events import EventBus
from pod_convo.library import Library, safe_name

FRESH_AT = 0.8  # a Chat this full (of what its AI can hold) offers Start fresh Chat
RECAP_SECONDS = 120  # longest the AI may take to write a Recap
RECAP_WAIT = 90  # longest a question waits for other Chats' Recaps being written, so its AI sees them
RECAP_INSTRUCTIONS = """You write the Recap of one Chat about a podcast Episode: a few short lines (4 at most) on what \
the user asked and what was found, so a later Chat can pick up from it. Keep the [hh:mm:ss] times of the key moments. \
Plain sentences: no headings, lists or Markdown. Write only the Recap.
"""
CONTINUED_LENGTH = 20_000  # with no Recap, the most of the old Chat (its end) a fresh Chat's AI is given, in characters
IDLE_SECONDS = 10 * 60  # a helper with nothing to do this long is stopped; the next question resumes its session
NAME_LENGTH = 80
AI_NAMES = {"claude": "Claude", "codex": "Codex"}


class NotFound(Exception):
    pass


class NotAnswer(Exception):
    """Only a Chat answer can be kept."""


class Locked(Exception):
    """The Transcript isn't done, so Chat isn't open yet."""


def system_prompt(episode: dict, transcript: dict, made: dict | None = None, topic: dict | None = None,
                  recaps: dict[str, dict] | None = None, earlier: str | None = None,
                  continued: tuple[str, str] | None = None) -> str:
    """What the AI is told before any question: how to answer, the Summary (`made`, if written), then the whole
    Transcript (Speaker names + times), with the Summary's Ad breaks marked so the AI skips them unless asked.
    `topic`: the Chat was started from it (Ask about this), so the AI starts from its stretch.
    `recaps`: the Episode's other Chats (Chat id → {name, recap}). `earlier`: this Chat's own Recap (its session was lost).
    `continued`: (name, what was said in it) of the Chat this one continues (Start fresh Chat): its Recap, or with no
    Recap, the Chat itself (its end, if long)."""
    names = links.speaker_names(transcript)
    ad_breaks = summary.ad_breaks(made, transcript) if made else []
    try:
        written = summary.for_ai(made, transcript) if made else ""
    except (KeyError, TypeError, AttributeError):  # a damaged summary.json: the Chat goes on without it
        written = ""
    date = episode.get("upload_date") or ""
    out = [
        "You answer questions about one podcast Episode, using its Transcript below.",
        "",
        f"Episode: {episode['title']}",
        f"Show: {episode['show']}",
        *([f"Published: {date[:4]}-{date[4:6]}-{date[6:8]}"] if len(date) == 8 else []),
        f"Speakers: {', '.join(_with_role(s, names) for s in transcript['speakers'])}",
        "(If the user renames a Speaker during the Chat, a note at the start of their next message says so. Use the"
        " new name from then on.)",
        "",
        "How to answer:",
        "- Answer from the Transcript only. If it doesn't cover the question, say so plainly.",
        "- Point to the moments you use: add the time of the Transcript line, like [00:12:34]: always hours, minutes"
        " and seconds, as the Transcript writes it. One time, not a range.",
        "- End with a line saying only \"Moments:\", then your 2 to 4 best moments, one per line: the line's time and"
        " a short quote copied word for word from it, like [00:12:34] \"the exact words\". Skip it if nothing fits.",
        "- Write plain, short paragraphs. No headings, tables or Markdown.",
        *([f'- This Chat is about the Topic "{topic["title"]}", from [{links.clock(topic["start"])}] to'
           f" [{links.clock(topic['end'])}]. Answer about that stretch first; the user may move on to other parts."]
          if topic else []),
        *(["- Skip Ad breaks (marked [Ad break starts] … [Ad break ends]: paid ads and the Show plugging itself)."
           " Use them only when the user asks about ads or sponsors."] if ad_breaks else []),
        "",
        *(["This Chat goes on from an earlier session that was lost. What was said in it so far:", earlier, ""]
          if earlier else []),
        *([f'This Chat continues the user\'s Chat "{continued[0]}", which got too long. Pick up from it.',
           *([continued[1]] if continued[1] else []), ""] if continued else []),
        *([_recaps_heading(), *[f'- "{r["name"]}": {r["recap"]}' for r in recaps.values()], ""] if recaps else []),
        *(["The Episode's Summary (written from the Transcript):", "", written, ""] if written else []),
        "Transcript:",
    ]
    in_ad = False
    for line in transcript["lines"]:
        now = summary.inside(ad_breaks, line["start"])
        if now != in_ad:
            out.append("[Ad break starts]" if now else "[Ad break ends]")
            in_ad = now
        out.append(f"[{links.clock(line['start'])}] {names[line['speaker']]}: {line['text']}")
    if in_ad:
        out.append("[Ad break ends]")
    return "\n".join(out) + "\n"


def _renames(heard: dict[str, str], now: dict[str, str]) -> str:
    """The note that starts a message when Speaker names changed since the AI last heard them, else ""."""
    changed = [f'"{old}" is now "{now[id]}"' for id, old in heard.items() if id in now and now[id] != old]
    if not changed:
        return ""
    return (f"(Speaker names changed: {'; '.join(dict.fromkeys(changed))}. The Transcript above still has the old"
            " names; use the new ones from now on.)\n\n")


def _recaps_heading() -> str:
    return ("Recaps of the user's other Chats about this Episode. If the user asks about another Chat, use them; you"
            " may say \"we covered that in <Chat>\":")


def _new_recaps(heard: dict[str, dict], now: dict[str, dict]) -> str:
    """The note that starts a message when other Chats' Recaps (Chat id → {name, recap}) changed since the AI last
    heard them, else ""."""
    new = [r for id, r in now.items() if (heard.get(id) or {}).get("recap") != r["recap"]]
    if not new:
        return ""
    return "\n".join(["(" + _recaps_heading(), *[f'- "{r["name"]}": {r["recap"]}' for r in new]]) + ")\n\n"


def _for_recap(chat: dict, episode: dict) -> str:
    """A Chat as plain text, for the AI writing its Recap."""
    out = [f"Episode: {episode['title']}", f"Chat: {chat['name']}", ""]
    if chat.get("recap"):
        out += [f"Its Recap so far: {chat['recap']}", ""]
    for message in chat["messages"]:
        if message["role"] == "user":
            out.append(f"User: {message['text']}")
        elif message.get("text"):
            out.append(f"AI: {message['text']}")
    return "\n".join(out) + "\n"


def _with_role(speaker: dict, names: dict[str, str]) -> str:
    """"Paul Christiano (guest)", or just "Speaker 3"."""
    return names[speaker["id"]] + (f" ({speaker['role']})" if speaker.get("role") else "")


def _name(question: str) -> str:
    """A Chat's name: its first question, on one line, cut at a word if long."""
    name = re.sub(r"\s+", " ", question).strip()
    return name if len(name) <= NAME_LENGTH else name[:NAME_LENGTH].rsplit(" ", 1)[0] + "…"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def markdown(chat: dict, episode: dict) -> str:
    """The people-readable twin. Times in answers link to YouTube at that second."""
    url = _url(episode)
    ai = AI_NAMES.get(chat["ai"], chat["ai"])

    out = [f"# {chat['name']}", "", f"**Episode:** {episode['title']}  ", f"**AI:** {ai} · your login  ",
           f"**Started:** {chat['started']}", ""]
    if chat.get("continued_from"):
        gone = " _(deleted)_" if chat["continued_from"].get("gone") else ""
        out[-1:] = [f"**Continued from:** {chat['continued_from']['name']}{gone}", ""]
    if chat.get("recap"):
        out += [f"**Recap:** {links.linked(chat['recap'], url)}", ""]
    for message in chat["messages"]:
        if message["role"] == "user":
            out += [f"**You:** {message['text']}", ""]
        elif message.get("error"):
            out += [f"**{ai}:** _{message['error']['message']}_", ""]
        else:
            out += [f"**{ai}:** {links.linked(message['text'], url)}" + (" _(stopped)_" if message.get("stopped") else ""), ""]
    return "\n".join(out)


def kept_markdown(kept: list[dict], episode: dict, names: dict[str, str]) -> str:
    """The people-readable twin of kept.json, newest first. Times link to YouTube at that second."""
    url = _url(episode)
    kept = [_shown(entry, names) for entry in kept]
    out = ["# Kept answers", "", f"**Episode:** {episode['title']}", ""]
    for entry in reversed(kept):
        out += [f"## {entry['question']}", "", links.linked(entry["answer"], url), ""]
        out += [f"- **{m['speaker']}** [{links.clock(m['time'])}]({url}&t={int(m['time'])}s) “{m['quote']}”"
                for m in entry["moments"]]
        out += [*([""] if entry["moments"] else []), f"_Kept {entry['kept'][:10]} · from “{entry['chat_name']}”_", ""]
    return "\n".join(out)


def _url(episode: dict) -> str:
    return episode.get("url") or f"https://www.youtube.com/watch?v={episode['id']}"


class _Open:
    """A Chat with a question in hand or a helper running: its queue, helper and the answer being written."""

    def __init__(self) -> None:
        self.questions: queue.Queue[tuple[str, bool]] = queue.Queue()  # (question, saved in the file yet?)
        self.pending = 0  # questions asked and not yet answered
        self.queued: list[str] = []  # asked while an answer was being written; saved when their turn comes
        self.helper = None  # a claude.Helper or codex.Thread
        self.heard: dict[str, str] | None = None  # the Speaker names the AI knows once the question is asked
        self.draft: dict | None = None  # {status, text} while answering
        self.context: dict | None = None  # {used, size} from the answer just written, saved with it
        self.fresh = False  # the question is the first in a new session
        self.recaps: dict[str, dict] = {}  # the other Chats' Recaps its AI knows once the question is asked


class Chats:
    def __init__(self, library: Callable[[], Library], events: EventBus, room: Path, trash: Callable[[Path], None],
                 ais: dict, idle_seconds: float = IDLE_SECONDS, fresh_at: float = FRESH_AT,
                 model: Callable[[str], str | None] = lambda ai: None) -> None:
        self._library, self._events, self._room = library, events, room
        self._ais = ais  # AI id → claude.Claude or codex.Codex
        self._model = model  # AI id → the Model picked in Settings (None: Recommended), read as each helper starts
        self._trash = trash
        self._idle, self._fresh_at = idle_seconds, fresh_at
        self._lock = threading.Lock()
        self._writing = threading.Lock()  # one read-modify-write of a Chat file at a time
        self._open: dict[tuple[str, str], _Open] = {}  # (Episode id, Chat id) → its state
        self._recapping: dict[tuple[str, str], threading.Event] = {}  # Recaps being written; set when done
        self._asking_ai: set[tuple[str, str]] = set()  # Recaps the AI is writing now (not waiting for an answer)
        self._again: set[tuple[str, str]] = set()  # left again while its Recap was being written: one more after
        self._speakers: dict[Path, tuple[int, dict[str, str]]] = {}  # transcript.json → (when changed, names)

    # ── the API ──

    @contextmanager
    def held(self):
        """While inside, no Chat or Kept answer is written (the Episode folder is moving). Writes wait, then go to
        wherever the Episode is by then."""
        with self._writing:
            yield

    def all(self, id: str) -> list[dict]:
        folder, _ = self._episode(id)
        found = [chat for _, chat in self._files(folder)]
        found.sort(key=_started, reverse=True)
        return [self._out(id, chat) for chat in found]

    def start(self, id: str, text: str, ai: str = "claude", topic: dict | None = None,
              continued_from: str | None = None) -> dict:
        """A new Chat named after its first question, which is asked at once. It keeps the `ai` it starts with.
        `topic` ({title, start, end}: Ask about this): the Chat is named after it, and its AI is told its time range.
        `continued_from` (Start fresh Chat): the Chat it goes on from; its AI starts from that one's Recap, and it
        keeps that one's AI."""
        folder, episode = self._episode(id, open_only=True)
        old = self._find(folder, continued_from)[1] if continued_from else None
        started = datetime.now().astimezone()
        chat = {"id": secrets.token_hex(6), "name": _name(topic["title"] if topic else text),
                "ai": old["ai"] if old else ai, "session_id": None,
                "started": started.isoformat(timespec="milliseconds"),
                "continued_from": {"id": old["id"], "name": old["name"]} if old else None, "recap": None,
                "messages": [], **({"topic": topic} if topic else {})}
        with self._writing:
            folder, episode = self._episode(id, open_only=True)  # where it is now, if the Episode folder just moved
            self._save(_free_path(folder / "chats", f"{started:%Y-%m-%d %H-%M-%S}", chat["name"]), chat, episode)
        return self._ask(id, chat["id"], text)

    def ask(self, id: str, chat_id: str, text: str) -> dict:
        folder, _ = self._episode(id, open_only=True)
        self._find(folder, chat_id)
        return self._ask(id, chat_id, text)

    def rename(self, id: str, chat_id: str, name: str) -> dict:
        """Give a Chat a new name. Its files are renamed to match ("<start time> <name>")."""
        with self._writing:
            folder, episode = self._episode(id)
            path, chat = self._find(folder, chat_id)
            chat["name"] = _name(name)
            new = _free_path(path.parent, path.name[:19], chat["name"], path)
            if new != path and new.exists() and new.samefile(path):  # only the case changed (macOS ignores case)
                for old, renamed in ((path.with_suffix(".md"), new.with_suffix(".md")), (path, new)):
                    if old.exists():
                        old.rename(renamed)
                path = new
            self._save(new, chat, episode)
            if new != path:
                path.unlink(missing_ok=True)
                path.with_suffix(".md").unlink(missing_ok=True)
            kept = self._kept(folder)
            if any(k["chat"] == chat_id for k in kept):  # they say which Chat they came from
                self._save_kept(folder, [k | {"chat_name": chat["name"]} if k["chat"] == chat_id else k
                                         for k in kept], episode)
            followers = self._continuing(folder, episode, chat_id, {"name": chat["name"]})
        out = self._out(id, chat)
        self._events.publish("chat", {"episode": id, "chat": out})
        for follower in followers:
            self._events.publish("chat", {"episode": id, "chat": self._out(id, follower)})
        return out

    def _continuing(self, folder: Path, episode: dict, chat_id: str, change: dict) -> list[dict]:
        """The Chats that continue this one (Start fresh Chat), with `change` made to their `continued_from`."""
        changed = []
        for path, other in self._files(folder):
            if (other.get("continued_from") or {}).get("id") == chat_id:
                other["continued_from"] |= change
                self._save(path, other, episode)
                changed.append(other)
        return changed

    def delete(self, id: str, chat_id: str) -> None:
        """Move a Chat's files to the Trash and stop its helper. Its Kept answers stay (they are copies). Chats that
        continue it say it is gone."""
        with self._writing:
            folder, episode = self._episode(id)
            path, _ = self._find(folder, chat_id)
            self._trash(path)
            if path.with_suffix(".md").exists():
                self._trash(path.with_suffix(".md"))
            followers = self._continuing(folder, episode, chat_id, {"gone": True})
        for follower in followers:
            self._events.publish("chat", {"episode": id, "chat": self._out(id, follower)})
        with self._lock:
            state = self._open.get((id, chat_id))
            helper = state.helper if state else None
        if helper:
            helper.close()
        (self._room / f"{chat_id}.md").unlink(missing_ok=True)
        self._events.publish("chat_gone", {"episode": id, "chat": chat_id})

    def leave(self, id: str, chat_id: str) -> None:
        """The user left this Chat. If it changed since its last Recap, the AI writes a new one (in the background,
        after any answer being written)."""
        folder, _ = self._episode(id)
        self._find(folder, chat_id)
        self._recap_soon(id, chat_id)

    def _recap_soon(self, id: str, chat_id: str, again: bool = True) -> threading.Event:
        """Write the Chat's Recap in the background, if it changed. The event is set when that's done. Asked while
        one is being written (`again`), another is written after it, so the latest messages go in too."""
        with self._lock:
            event = self._recapping.get((id, chat_id))
            if event:
                if again:
                    self._again.add((id, chat_id))
                return event
            event = self._recapping[(id, chat_id)] = threading.Event()

        def write() -> None:
            try:
                while True:
                    while True:  # an answer being written goes in the Recap
                        with self._lock:
                            state = self._open.get((id, chat_id))
                            if not (state and state.pending):
                                break
                        time.sleep(0.2)
                    with self._lock:
                        self._asking_ai.add((id, chat_id))
                    try:
                        self._recap(id, chat_id)
                    except (NotFound, OSError, ValueError, claude.HelperFailed):
                        pass  # no Recap this time; the next leave tries again
                    with self._lock:  # one lock for both, so a leave right now is never lost
                        self._asking_ai.discard((id, chat_id))
                        if (id, chat_id) not in self._again:
                            del self._recapping[(id, chat_id)]
                            break
                        self._again.discard((id, chat_id))
            finally:
                with self._lock:  # if it broke on the way (a new writer may be going by now: leave that one be)
                    if self._recapping.get((id, chat_id)) is event:
                        del self._recapping[(id, chat_id)]
                        self._asking_ai.discard((id, chat_id))
                event.set()

        threading.Thread(target=write, daemon=True).start()
        return event

    def _recap(self, id: str, chat_id: str, upto: int | None = None) -> None:
        """The AI writes the Chat's Recap, if anything was said since the last one. `upto`: of its first messages."""
        folder, episode = self._episode(id)
        _, chat = self._find(folder, chat_id)
        upto = len(chat["messages"]) if upto is None else upto
        chat["messages"] = chat["messages"][:upto]
        ai = self._ais.get(chat["ai"])
        if not (ai and ai.installed()) or upto <= chat.get("recap_upto", 0) or not any(
                m["role"] == "ai" and m.get("text") for m in chat["messages"]):
            return
        reply = ai.ask_once(folder, RECAP_INSTRUCTIONS, _for_recap(chat, episode), threading.Event(), RECAP_SECONDS,
                            model=self._model(ai.id))
        if reply.error or reply.stopped or not reply.text.strip():
            return
        transcript = json.loads((folder / "transcript.json").read_text())
        recap = links.check(re.sub(r"\s+", " ", reply.text).strip(), transcript)[0]  # times on real lines only
        with self._writing:
            path, chat = self._find(folder, chat_id)
            chat["recap"], chat["recap_upto"] = recap, upto
            self._save(path, chat, episode)
        self._events.publish("chat", {"episode": id, "chat": self._out(id, chat)})

    def _recaps(self, id: str, chat_id: str) -> dict[str, dict]:
        """The other Chats' Recaps in this Episode (Chat id → {name, recap}), oldest Chat first. Recaps the AI is
        writing are waited for (a while), so a question asked right after leaving a Chat sees its Recap. One still
        waiting for its Chat's answer isn't: the AI is told of it in a later question."""
        deadline = time.monotonic() + RECAP_WAIT
        with self._lock:
            writing = [event for (episode, chat), event in self._recapping.items()
                       if episode == id and chat != chat_id and (episode, chat) in self._asking_ai]
        for event in writing:
            event.wait(max(0, deadline - time.monotonic()))
        folder, _ = self._episode(id)
        others = sorted((c for _, c in self._files(folder) if c["id"] != chat_id and c.get("recap")), key=_started)
        return {c["id"]: {"name": c["name"], "recap": c["recap"]} for c in others}

    def stop(self, id: str, chat_id: str, force: bool = False) -> None:
        """Stop the answer being written: the CLI's own interrupt, then a kill if it goes on (`force`: kill now).
        Questions asked after it still get answered."""
        folder, _ = self._episode(id)
        self._find(folder, chat_id)
        with self._lock:
            state = self._open.get((id, chat_id))
            helper = state.helper if state and state.draft else None
        if helper:
            helper.stop(force)

    # ── Kept answers ──

    def kept(self, id: str) -> list[dict]:
        """This Episode's Kept answers, newest first. They need nothing from their Chat's file."""
        folder, _ = self._episode(id)
        names = self._names(folder)
        return [_shown(entry, names) for entry in reversed(self._kept(folder))]

    def keep(self, id: str, chat_id: str, index: int) -> tuple[dict, bool]:
        """Keep the answer at `index` in a Chat: a copy of it with its question and links. (entry, newly kept?)"""
        with self._writing:
            folder, episode = self._episode(id)
            _, chat = self._find(folder, chat_id)
            messages = chat["messages"]
            if not 0 <= index < len(messages) or messages[index]["role"] != "ai" or not messages[index]["text"]:
                raise NotAnswer()
            kept = self._kept(folder)
            found = next((k for k in kept if k["chat"] == chat_id and k["message"] == index), None)
            if found:
                return _shown(found, self._names(folder)), False
            answer = messages[index]
            question = next((m["text"] for m in reversed(messages[:index]) if m["role"] == "user"), "")
            entry = {"id": secrets.token_hex(6), "question": question, "answer": answer["text"],
                     "links": answer.get("links", []), "moments": answer.get("moments", []),
                     "chat": chat_id, "chat_name": chat["name"], "message": index, "kept": _now()}
            self._save_kept(folder, [*kept, entry], episode)
        return _shown(entry, self._names(folder)), True

    def let_go(self, id: str, kept_id: str) -> None:
        """Un-keep one Kept answer."""
        with self._writing:
            folder, episode = self._episode(id)
            kept = self._kept(folder)
            if all(k["id"] != kept_id for k in kept):
                raise NotFound()
            self._save_kept(folder, [k for k in kept if k["id"] != kept_id], episode)

    @staticmethod
    def _kept(folder: Path) -> list[dict]:
        try:
            kept = json.loads((folder / "kept.json").read_text())["kept"]
        except (OSError, ValueError, KeyError, TypeError):
            return []
        return kept if isinstance(kept, list) else []

    def _save_kept(self, folder: Path, kept: list[dict], episode: dict) -> None:
        temp = folder / ".kept.json.tmp"
        temp.write_text(json.dumps({"kept": kept}, indent=2, ensure_ascii=False))
        temp.replace(folder / "kept.json")
        names = self._names(folder)
        (folder / "kept.md").write_text(kept_markdown(kept, episode, names))
        self._events.publish("kept", {"episode": episode["id"], "kept": [_shown(k, names) for k in reversed(kept)]})

    def names_changed(self, id: str) -> None:
        """Speaker names changed: kept.md is rewritten, and the web app gets the Kept answers and Chats with the new
        names. (Chat twins hold no Speaker names, so they stay. Each Chat's AI is told of the change at the start of
        its next question.)"""
        with self._writing:
            folder, episode = self._episode(id)
            if (folder / "kept.json").exists():
                self._save_kept(folder, self._kept(folder), episode)
        for chat in self.all(id):
            self._events.publish("chat", {"episode": id, "chat": chat})

    def _names(self, folder: Path) -> dict[str, str]:
        """Speaker id → name as it is now (a rename changes only transcript.json). Read again only when it changes."""
        path = folder / "transcript.json"
        try:
            changed = path.stat().st_mtime_ns
            cached = self._speakers.get(path)
            if not cached or cached[0] != changed:
                cached = self._speakers[path] = (changed, links.speaker_names(json.loads(path.read_text())))
            return cached[1]
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def close(self) -> None:
        """Stop every helper (the server is stopping)."""
        with self._lock:
            helpers = [s.helper for s in self._open.values() if s.helper]
        for helper in helpers:
            helper.close()
        for ai in self._ais.values():
            ai.close()

    # ── answering ──

    def _ask(self, id: str, chat_id: str, text: str) -> dict:
        """Save the question and queue it. Asked while an answer is being written, it waits (no steering): it is
        saved when its turn comes, so every answer stays right after its own question."""
        with self._lock:  # all of it under the lock: questions reach the queue in the order they were asked
            state = self._open.get((id, chat_id))
            waits = bool(state and state.pending)
            chat = self._add(id, chat_id, None if waits else {"role": "user", "text": text, "at": _now()})
            if state is None:
                state = self._open[(id, chat_id)] = _Open()
                threading.Thread(target=self._work, args=(id, chat_id, state), daemon=True).start()
            state.pending += 1
            if waits:
                state.queued.append(text)
            state.questions.put((text, not waits))
        out = self._out(id, chat)
        self._events.publish("chat", {"episode": id, "chat": out})
        return out

    def _add(self, id: str, chat_id: str, message: dict | None, session_id: str | None = None,
             heard: dict[str, str] | None = None, context: dict | None = None,
             recaps: dict[str, dict] | None = None) -> dict:
        """Add a message to a Chat's file (read, change, write, all under one lock) and give back the Chat.
        `heard`: the Speaker names its AI now knows; `recaps`: the other Chats' Recaps it knows. `context`: how full
        its session is now."""
        with self._writing:
            folder, episode = self._episode(id)
            path, chat = self._find(folder, chat_id)
            if message:
                chat["messages"].append(message)
                chat["session_id"] = session_id or chat["session_id"]
                if heard is not None:
                    chat["names"] = heard
                if recaps is not None:
                    chat["recaps_heard"] = recaps
                if context:
                    before = chat.get("context") or {}
                    chat["context"] = ({"start": before["start"]} if "start" in before else {}) | context
                self._save(path, chat, episode)
            return chat

    def _work(self, id: str, chat_id: str, state: _Open) -> None:
        """One Chat's worker: answers its questions in order; after `idle_seconds` with none, stops its helper."""
        while True:
            try:
                text, saved = state.questions.get(timeout=self._idle)
            except queue.Empty:
                with self._lock:
                    if not state.questions.empty():
                        continue
                    del self._open[(id, chat_id)]
                if state.helper:
                    state.helper.close()
                return
            try:
                if not saved:  # its turn has come: the question goes in now, right after the last answer
                    with self._lock:
                        state.queued.remove(text)
                    chat = self._add(id, chat_id, {"role": "user", "text": text, "at": _now()})
                    self._events.publish("chat", {"episode": id, "chat": self._out(id, chat)})
                try:
                    message = self._answer(id, chat_id, state, text)
                except NotFound:
                    raise
                except Exception as error:  # never leave the Chat stuck "answering"
                    message = _broke(f"{self._ai_name(id, chat_id)} couldn't answer.", "Ask again in a moment.",
                                     repr(error))
                session = state.helper.session_id if state.helper else None
                # The names go with the session: its AI heard them in its first system prompt or since.
                chat = self._add(id, chat_id, message, session, state.heard if session else None, state.context,
                                 state.recaps if session else None)
            except NotFound:
                chat = None  # deleted meanwhile
            except OSError:
                chat = None  # the Chat file couldn't be written; the question is dropped, the Chat goes on
            finally:
                with self._lock:
                    state.pending -= 1
                    state.draft = None
            if chat:
                self._events.publish("chat", {"episode": id, "chat": self._out(id, chat)})

    def _ai_name(self, id: str, chat_id: str) -> str:
        try:
            ai = self._find(self._episode(id)[0], chat_id)[1]["ai"]
        except NotFound:
            ai = "claude"
        return AI_NAMES.get(ai, ai)

    def _answer(self, id: str, chat_id: str, state: _Open, text: str) -> dict:
        name = self._ai_name(id, chat_id)

        def show(status: str, said: str = "") -> None:
            state.draft = {"status": status, "text": said}
            self._events.publish("chat_draft", {"episode": id, "chat": chat_id} | state.draft)

        def ask(resume: bool = True, lost: bool = False) -> claude.Reply:
            folder, _ = self._episode(id)
            _, chat = self._find(folder, chat_id)
            names = self._names(folder)
            fresh = not (state.helper and state.helper.alive()) and not (resume and chat["session_id"])
            # A new session's system prompt has the names as they are now. An ongoing or resumed one keeps its first
            # system prompt (`--resume` ignores a new one), so a rename since is told in the message itself.
            told = "" if fresh else _renames(chat.get("names") or names, names)
            state.heard, state.fresh = names, fresh
            with self._lock:
                waits = any(episode == id and other != chat_id for episode, other in self._asking_ai)
            if waits:
                show("Reading your other Chats…")
            recaps = self._recaps(id, chat_id)
            told += "" if fresh else _new_recaps(_heard_recaps(chat), recaps)
            state.recaps = recaps
            if not state.helper or not state.helper.alive():
                show(f"Opening {name}…")
                _drop(state)  # a stopped one still holds Codex's shared app-server until closed
                state.helper = self._start_helper(id, chat_id, recaps, resume, lost)
            show("Reading the Transcript…")
            return state.helper.ask(told + text, lambda said: show("Writing…", links.draft(said)))

        try:
            try:
                reply = ask()
            except claude.ResumeFailed:  # the CLI lost this Chat's session: carry on in a new one
                _drop(state)
                reply = ask(resume=False, lost=True)
        except _NoAI as missing:
            return _broke(f"Pod_Convo couldn't find {name}.", f"Install {name} and sign in, then ask again.",
                          f"No `{missing}` on PATH or in the usual places.")
        except claude.HelperFailed as failed:
            if state.helper:
                state.helper.close()
            state.helper = None
            return _broke(f"{name} stopped before it answered.", "Ask again.", str(failed))
        message = {"role": "ai", "text": reply.text, "at": _now()}
        if reply.text:
            folder, _ = self._episode(id)
            transcript = json.loads((folder / "transcript.json").read_text())
            message["text"], message["links"], message["moments"] = links.check(reply.text, transcript)
        if reply.stopped:
            message["stopped"] = True
        if reply.compacted:
            message["compacted"] = True
        if reply.used and reply.size:
            # `start`: after a new session's first answer, it holds mostly the Transcript (and the Summary)
            state.context = {"used": reply.used, "size": reply.size} | ({"start": reply.used} if state.fresh else {})
        if reply.problem == "signed_out":
            state.helper.close()  # the next question starts a new one, which sees the new login
            state.helper = None
            message |= _broke(f"{name} isn't signed in.", "Sign in, then send again.", reply.error, "signed_out")
        elif reply.problem == "usage_limit":
            when = f" It resets at {_reset_time(reply.resets_at)}." if reply.resets_at else ""
            message |= _broke(f"{name} hit its usage limit.{when}", "Ask again then.", reply.error, "usage_limit")
        elif reply.problem == "too_big":
            message |= _broke(f"This Transcript is too big for {name}.",
                              "Pick a model with more room in Settings › AI, or start a Chat with another AI.",
                              reply.error, "too_big")
        elif reply.error:
            message |= _broke(f"{name} couldn't answer.", "Ask again in a moment.", reply.error)
        return message

    def _start_helper(self, id: str, chat_id: str, recaps: dict[str, dict], resume: bool = True,
                      lost: bool = False):
        """`lost`: the Chat's session is gone, so its new one starts from the Chat's Recap (brought up to date)."""
        folder, episode = self._episode(id)
        _, chat = self._find(folder, chat_id)
        ai = self._ais.get(chat["ai"])
        if not (ai and ai.installed()):
            raise _NoAI(chat["ai"])
        earlier, continued = None, None
        if lost:
            try:
                self._recap(id, chat_id, upto=len(chat["messages"]) - 1)  # all but the question being asked
            except (claude.HelperFailed, OSError):
                pass  # it goes on from the Recap it has, if any
            _, chat = self._find(folder, chat_id)
            earlier = chat.get("recap")
        if chat.get("continued_from"):
            old = chat["continued_from"]
            self._recap_soon(id, old["id"], again=False).wait(RECAP_WAIT)
            found = next((c for _, c in self._files(folder) if c["id"] == old["id"]), None)
            if found and found.get("recap"):
                said = f"Its Recap: {found['recap']}"
            elif found:  # no Recap (it failed or is too slow): the Chat itself
                said = f"No Recap of it yet. The Chat so far:\n{_for_recap(found, episode)[-CONTINUED_LENGTH:]}"
            else:
                said = ""
            continued = (found["name"] if found else old["name"], said)
        transcript = json.loads((folder / "transcript.json").read_text())
        instructions = system_prompt(episode, transcript, summary.load(folder), chat.get("topic"), recaps, earlier,
                                     continued)
        return ai.helper(chat_id, folder, instructions, resume=chat["session_id"] if resume else None,
                         model=self._model(ai.id))

    # ── files ──

    def _episode(self, id: str, open_only: bool = False) -> tuple[Path, dict]:
        found = self._library().find(id)
        if not found:
            raise NotFound()
        if open_only and not found[1].get("transcript_done"):
            raise Locked()
        return found

    @staticmethod
    def _files(folder: Path) -> list[tuple[Path, dict]]:
        found = []
        for path in (folder / "chats").glob("*.json"):
            try:
                chat = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if isinstance(chat, dict) and {"id", "name", "messages", "started"} <= chat.keys():
                found.append((path, chat))
        return found

    def _find(self, folder: Path, chat_id: str) -> tuple[Path, dict]:
        found = next(((p, c) for p, c in self._files(folder) if c["id"] == chat_id), None)
        if not found:
            raise NotFound()
        return found

    @staticmethod
    def _save(path: Path, chat: dict, episode: dict) -> None:
        path.parent.mkdir(exist_ok=True)
        temp = path.with_name(f".{path.name}.tmp")
        temp.write_text(json.dumps(chat, indent=2, ensure_ascii=False))
        temp.replace(path)
        path.with_suffix(".md").write_text(markdown(chat, episode))

    def _out(self, id: str, chat: dict) -> dict:
        """A Chat as the API gives it."""
        with self._lock:
            state = self._open.get((id, chat["id"]))
            answering = bool(state and state.pending)
            draft = dict(state.draft) if state and state.draft else None
            waiting = list(state.queued) if state else []
        found = self._library().find(id)
        names = self._names(found[0]) if found else {}
        return {"id": chat["id"], "name": chat["name"], "ai": chat["ai"], "started": chat["started"],
                "messages": [_shown(m, names) for m in chat["messages"]], "answering": answering, "draft": draft,
                "queued": waiting, "recap": chat.get("recap"), "topic": chat.get("topic"),
                "continued_from": chat.get("continued_from"),
                "context": (chat.get("context") or {"used": 0, "size": None}) | {"fresh_at": self._fresh_at}}


def _free_path(folder: Path, started: str, name: str, own: Path | None = None) -> Path:
    """`<folder>/<started> <name>.json`, with " 2", " 3"… added if another Chat has that file already."""
    base = f"{started} {safe_name(name, NAME_LENGTH)}"
    path, n = folder / f"{base}.json", 1
    while path.exists() and path != own and not (own and own.exists() and path.samefile(own)):
        n += 1
        path = folder / f"{base} {n}.json"
    return path


def _started(chat: dict) -> datetime:
    """When a Chat started, for putting the newest first. A damaged time sorts last."""
    try:
        return datetime.fromisoformat(chat["started"])
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=datetime.now().astimezone().tzinfo)


def _shown(item: dict, names: dict[str, str]) -> dict:
    """An answer or Kept answer as people see it: its links and moments with each Speaker's name as it is now."""
    return item | {key: links.named(item[key], names) for key in ("links", "moments") if key in item}


def _drop(state: _Open) -> None:
    """Close the Chat's helper, if any, and forget it."""
    helper, state.helper = state.helper, None
    if helper:
        helper.close()


def _heard_recaps(chat: dict) -> dict[str, dict]:
    """The other Chats' Recaps this Chat's AI knows (Chat id → {name, recap}). Older files kept them by name."""
    heard = chat.get("recaps_heard") or {}
    return {key: value if isinstance(value, dict) else {"name": key, "recap": value} for key, value in heard.items()}


class _NoAI(Exception):
    """The Chat's AI isn't installed. `str()`: its id."""


def _broke(message: str, advice: str, details: str, kind: str | None = None) -> dict:
    error = {"message": message, "advice": advice, "details": details} | ({"kind": kind} if kind else {})
    return {"role": "ai", "text": "", "at": _now(), "error": error}


def _reset_time(when: float) -> str:
    """"4 pm", "4:30 pm", or "4 pm on Friday" if not today."""
    at = datetime.fromtimestamp(when).astimezone()
    out = f"{at.hour % 12 or 12}{f':{at.minute:02d}' if at.minute else ''} {'am' if at.hour < 12 else 'pm'}"
    return out if at.date() == datetime.now().astimezone().date() else f"{out} on {at:%A}"
