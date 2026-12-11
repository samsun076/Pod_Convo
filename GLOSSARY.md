# Pod_Convo

Turns long-form video podcasts into something you can read and talk to, so you get the substance without (or in addition to) hours of listening.

## Language

**Show**:
A podcast as a whole, made of many Episodes (e.g. the Lex Fridman Podcast).
_Avoid_: Channel, series, podcast (when you mean the whole show)

**Episode**:
One recorded conversation from a Show, identified by its video link.
_Avoid_: Video, podcast (when you mean one episode)

**Transcript**:
Our own cleaned text of everything said in an Episode, labelled by speaker, always made from the Episode's audio (never copied from the platform's captions or the publisher's transcript).
_Avoid_: Captions, subtitles (those are the platform's, not ours)

**Speaker**:
One person talking in an Episode. The AI guesses each Speaker's name; the user can rename them, and two Speakers given the same name become one. An unnamed one shows as "Speaker 1", "Speaker 2"…
_Avoid_: Voice, participant

**Summary**:
A short written guide to one Episode, made from its Transcript: its Theme, Key points, Topic timeline, a short bio of each guest, what's Mentioned, and Best quotes.
_Avoid_: Overview, recap, notes

**Topic**:
One stretch of an Episode about a single subject, with a start and end time. The Summary's Topic timeline is the list of them.
_Avoid_: Chapter (that's YouTube's own list), section

**Mentioned**:
The Summary's list of things the Episode points to: the guest's own work first, then books, people, sites and the like, most important first.
_Avoid_: Sources (that's the chips on Chat answers), links, resources

**Ad break**:
A stretch of an Episode where someone reads a paid ad, or the Show plugs itself (Patreon, merch, "subscribe"). A guest talking about their own work is not an Ad break. Nothing in the Summary is taken from it. The user can turn one back into normal talk with "Not an ad".
_Avoid_: Sponsor segment, promo

**Best quote**:
A line said in the Episode, copied word for word from the Transcript, worth reading on its own.
_Avoid_: Highlight, key quote

**Chat**:
A conversation between the user and an AI about one Episode, grounded in its Transcript.
_Avoid_: Convo, Q&A, session

**Recap**:
A few lines the AI writes about what was said in one Chat. Other Chats about the same Episode can see it, and a fresh Chat starts from it.
_Avoid_: Memory, summary (that's the Episode's), digest

**Starter question**:
One of three questions the AI writes for an Episode along with its Summary, shown in every empty Chat. Clicking one asks it.
_Avoid_: Suggested prompt, example question

**Kept answer**:
A Chat answer the user chose to keep, copied with its question and its links back to the moment. It stays even if its Chat is deleted.
_Avoid_: Note, highlight, bookmark

**AI**:
Whatever answers in a Chat and writes the Summary: the user's own Claude or Codex login, or an API key they pasted in. Each Chat keeps the AI it started with.
_Avoid_: Backend, model, provider, LLM

**Default AI**:
The AI the user picked in Settings. It writes every Summary and is the one each new Chat starts with.
_Avoid_: Main AI, primary provider

**Hub**:
An Episode's home in the app, gathering its Transcript, Summary and Chat.
_Avoid_: Page, dashboard, workspace
