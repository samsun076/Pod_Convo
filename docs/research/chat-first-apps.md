# What do the best chat-first apps look like today?

Research for issue #16, feeding #3 ("What should Pod_Convo look and feel like?"). Dated **2026-12-09**.

**How this was done.** I looked at 12 real products. I used logged-out pages, marketing pages, help-centre articles and launch blog posts. I did not log in to anything. Screenshots are in [`chat-first-apps/`](chat-first-apps/). Some I captured myself in Chrome on 2026-12-09, logged out, at 1440×900. Others are images the companies published, credited as such.

**Labels.** **(observed)** means I saw it in a screenshot. **(source)** means a first-party page says it, and the link follows. **(inferred)** is my own reading and is not stated anywhere. Colours are described by eye. I did not measure hex values.

**Limits.** Most chat screens need a login. ChatGPT is the one app whose real answer screen I could use logged out. Perplexity's public Discover articles use the same answer layout and citation chips. For Claude, Granola, NotebookLM, Dia, Raycast, Snipd and Readwise, I relied on the companies' own screenshots and docs. Those are polished marketing images, so treat them as each company's ideal view.

---

## TL;DR

**Shared patterns (what makes them feel modern):**

1. **One calm centre column.** The conversation sits in a single centred reading column. Everything else is a sidebar or rail that can fold away.
2. **The first screen is one question and one box.** A short heading ("Where should we begin?", "What do you want to know?") sits above a big input. After the first message, the input moves down and stays at the bottom.
3. **The input box is the most designed thing on screen.** It is a large rounded pill or card with a quiet "Ask anything" placeholder. Small controls sit inside it (model, mode, attach, mic), with one accent-coloured send button.
4. **Your message is a small bubble. The answer is not.** The user's message is a small tinted bubble on the right. The AI's answer has no bubble and reads like a document, with headings and bold text.
5. **Neutral colours plus one accent.** Dark modes are near-black or charcoal, not navy. Light modes are off-white or warm paper. There are few borders. Space and soft surfaces separate things instead.
6. **Sources are small chips that open on hover.** Citations are tiny inline pills or links. Hovering opens a small source card. A row of source cards often sits under the answer.
7. **Suggested questions appear as chips**, often tailored to the content.
8. **Saving an answer is one small button under it.** Saved items show up as compact cards: a title and a two-line preview.
9. **"Working" is shown as quiet one-line steps** ("Searched the web…", "Checked new bugs in Linear 3"). There are no spinners or progress bars.
10. **Sans-serif for the interface, serif for reading.** Perplexity, Claude, Granola, Dia, Snipd's transcript and Readwise all use a serif for headlines or long text.

**Standout moves worth stealing for Pod_Convo:** see [§3](#3-standout-moves-worth-stealing-for-pod_convo).

1. An Episode "ask" screen: cover art and title, one big box, and tappable question chips written for this Episode.
2. Perplexity-style **timestamp chips**: a tiny inline `▶ 12:34` pill. Hover shows the speaker and quote. Click jumps the video there.
3. A row of **moment cards** under each answer (speaker, timestamp, two-line quote).
4. A one-click **Keep** pill under each answer. Kept notes become small cards in a rail that folds away, and the chips inside them still work.
5. A Granola-style **floating bottom bar**: the Ask box sits next to a small "now playing" video pill.
6. A Snipd-style **transcript**: serif text, a speaker tag with the time, the current line bright and the rest dimmed. Selecting text shows an "Ask about this" pill.
7. **Quiet status lines** while it works ("Reading transcript…", "Found 3 moments").
8. A **near-black evening palette with one bright accent**, kept for chips and the send button.

**Avoid:** metaphors as the main UI. Bubbles around AI answers. Big `[1]` footnote numbers. Three equal panels always open. Blue-grey "dev tool" dark mode with borders everywhere. Gradients or glows behind the text you read. Every control visible at once. Details in [§4](#4-what-to-avoid).

---

## 1. App by app

### ChatGPT (chatgpt.com, logged out)

![ChatGPT empty state, dark](chat-first-apps/chatgpt-empty-dark.jpg)
![ChatGPT empty state, light](chat-first-apps/chatgpt-empty-light.jpg)

- **Layout (observed):** A slim left sidebar (New chat, Images, Plugins…). It shrinks to an icon rail once a chat starts, leaving one centred column of about 770 px.
- **First screen (observed):** The heading "Where should we begin?" sits in the vertical centre. Under it is a pill-shaped input ("Ask ChatGPT") with `+`, a mic, and a round blue voice button. On some loads a short list of example prompts with trend-arrow icons replaced the single "What can you do?" chip.
- **Colour (observed):** Dark mode is pure black. The input is a dark grey pill. Light mode is near-white with a hairline-bordered pill. The only accent is the blue voice/send button.
- **Messages (observed):** The user message is a right-aligned rounded bubble. It was deep navy in the logged-out dark theme. The answer has no bubble. It is a plain document column with bold lead sentences, numbered headings and bullets.

![ChatGPT answer](chat-first-apps/chatgpt-answer.jpg)
![ChatGPT citations, logged out](chat-first-apps/chatgpt-citations.jpg)
![ChatGPT end of answer](chat-first-apps/chatgpt-answer-end.jpg)

- **Sources (observed, logged out):** Sources show as underlined inline link text with a small `↗` ("Source: Snipd official website ↗ and feature overview ↗"). Image results show in a rounded gallery with a small domain label ("snipd.com") and a "+12" count badge. Logged-in ChatGPT may show different citation pills. I couldn't check that.
- **Under the answer (observed):** Just two small icons (copy, share), then the muted line "ChatGPT is AI and can make mistakes."
- **Input after the first message (observed):** A floating pill docked at the bottom of the column with `+`, an "Ask ChatGPT" placeholder, a mic and a round send button.

### Perplexity (perplexity.ai)

![Perplexity empty state](chat-first-apps/perplexity-empty.jpg)

- **Layout (observed):** Left sidebar (New session, Automations, Artifacts…) with a centred main column.
- **First screen (observed):** A small logo glyph, then "What do you want to know?", then a large rounded-rectangle input ("Ask anything…"). Inside it are a `Search | Computer` segmented toggle, "Model ▾", a mic and a round voice button. Two promo cards sit below.
- **Colour (observed):** Charcoal (not pure black), soft grey text, teal accents.
- **Asking a new question logged out** brought up a sign-in wall (observed), so I used a public Discover article. It has the same answer layout, citation chips and "Ask follow-up" input.

![Perplexity answer page with inline citation chip and source cards](chat-first-apps/perplexity-answer.jpg)
![Perplexity citation hover card](chat-first-apps/perplexity-citation-hover.jpg)

- **Type (observed):** A serif headline and **serif body text** on the answer page. The interface itself is sans-serif.
- **Citations (observed), the closest match to our timestamp chips:** A tiny inline pill sits at the end of a sentence: a shield icon, the source name in small monospace-like lowercase ("reuters"), and "+3" in grey. **Hovering** opens a small dark card. It has a `‹ 1/4 ›` pager, a stack of source logos with "4 sources", the source name and title, a date line, and a "Trusted" note. Under the paragraph is a row of four **source cards**: logo, domain, and a two-line title.
- **(source)** "Each answer includes numbered citations linking to the original sources." — https://www.perplexity.ai/help-center/en/articles/10352895-how-does-perplexity-work
- **Input (observed):** Docked at the bottom as "Ask follow-up", with the same mode toggles.

### NotebookLM (now branded "Gemini Notebook")

- **(observed)** notebooklm.google now redirects to notebook.google, branded "Gemini Notebook".
- **(source)** The Dec 2024 redesign organises the app into three areas. "Sources" manages your material. "Chat" lets you "discuss your sources through a conversational AI interface with citations". "Studio" lets you "create new things from your sources with a single click". — https://blog.google/technology/google-labs/notebooklm-new-features-december-2024/
- The screenshots below are frames from Google's own GIF in that post. Today's UI may differ in detail.

![NotebookLM empty state](chat-first-apps/notebooklm-empty.jpg)
![NotebookLM answer with Save new note](chat-first-apps/notebooklm-answer-save-note.jpg)
![NotebookLM note opened in Studio](chat-first-apps/notebooklm-note-open.jpg)

- **Layout (observed):** Three white rounded cards on a pale lavender-grey background: Sources | **Chat (widest, centre)** | Studio. The side panels can fold to icon rails. Opening a note turns the Studio panel into a full note editor.
- **First screen (observed):** A notebook emoji, a large title, an auto-written summary of the sources, and a "Save new note" pill. Three big action tiles follow: Add note, Audio Overview, Briefing doc.
- **Input (observed):** A rounded box ("Ask a question or make a request…") with a **"7 sources" counter** and a round blue send button. Under it, **suggested questions** run in a horizontally scrolling row of chips.
- **Saving answers (observed):** Under every answer is a "**Save new note**" pill, then regenerate, copy, and thumbs up/down. In Studio, notes are listed as small cards: a coloured icon, a bold title and a two-line grey preview.
- **(source)** Hovering a citation shows the full quote. Clicking it "takes you to the quote in its source". "Save to note" pins a response to the noteboard and keeps "tables and clickable inline citations". — https://support.google.com/notebooklm/answer/16179559

### Granola (granola.ai)

![Granola Chat](chat-first-apps/granola-chat.jpg)
![Granola note with floating Ask bar](chat-first-apps/granola-ask-bar.jpg)

*(Company screenshots from https://www.granola.ai/blog/granola-chat-just-got-smarter and https://www.granola.ai/blog/a-new-look-for-granola)*

- **Layout (observed):** A warm off-white window with a left sidebar (Search ⌘K, Home, Shared with me, Chat, Spaces) and a centred chat column.
- **Messages (observed):** User messages are light-grey rounded bubbles on the right. An **attached-context card** ("User interview · Today at 12:43pm") sits above the question it belongs to. Answers are plain text with no bubble. The agent's steps appear as **muted one-line rows with icons**: "Looked deeper into notes", "Searched the web for 'AllFound company news'".
- **Input (observed):** A large white pill ("Ask anything") with attach, "Auto ▾" and a round mic button. **Inside a note**, the input is a **floating bottom bar** made of two pills: a recording pill (green sound bars and a stop square), and the Ask pill with a **recipe chip** ("/ What did I miss").
- **Type and colour (source):** The display font is "Quadrant", a "slightly mechanical slab serif". The interface font is "Melange". Brand green has "a proper system". The design aim is "Calm, but with energy underneath." — https://www.granola.ai/blog/a-new-look-for-granola. **(observed)** Note titles ("Team Stand-up", "Q3 GTM sync") use the serif. Everything else is sans.
- **Citations (source):** Chat now has inline citations that let you "double-click into the detail". The post doesn't show how they look. — https://www.granola.ai/blog/granola-chat-just-got-smarter
- **Recipes (source):** "saved, shareable prompts you can use in Granola Chat", written with a leading slash (/Prep my day). — same post

### Dia (The Browser Company; Arc's successor)

![Dia empty state](chat-first-apps/dia-empty.jpg)
![Dia answer with source cards](chat-first-apps/dia-answer.jpg)

- **First screen (observed, marketing mock-up):** Warm cream and butter-yellow. A tiny half-sun mascot sits above an "Ask anything…" box with "+ Add tabs or files", a mic and a send button. There's a left tab sidebar.
- **Answer (observed):** At the top is a **cluster of source cards** with app logos (Slack, Gmail, Drive, Notion) and two-line descriptions. Then a status line with the mascot: "I'll dig into your work tools to find…". The input is docked at the bottom ("Ask another question…") with a gold round stop button.
- **Type (observed):** Large serif headlines on the marketing site ("Dia reads between the tabs").
- **(source)** Citations: an old release note fixed citations that were "appearing as plain text" so they became working hyperlinks. — https://diabrowser.com/changelog/0-47-0. **(third-party, not first-party)** You can @-mention tabs or tab groups to add them as context. — https://coldiq.com/university/dia/how-to-use-dia

### Raycast AI (raycast.com)

![Raycast AI chat](chat-first-apps/raycast-chat.jpg)

- **Layout (observed, marketing mock-up):** A native-feeling Mac window. A darker sidebar holds project folders and recent chats. The chat header shows the chat title and, below it in small grey, the model ("Claude Opus 5 High").
- **Messages (observed):** User messages are dark pill bubbles on the right with **inline mention chips** (a small Linear logo and "Linear"). The tool step reads "Checked new bugs in Linear" with a small **count badge** "3". The answer starts with a **bold key line** ("WEB-476: Mobile navigation stays open…").
- **Input (observed):** A slim full-width pill: "Ask anything, @ tools, or / for commands…". Under the window, **suggestion chips with app icons** ("Find and fix bugs", "Capture action items"…).
- **Colour (observed):** Near-black with a red/blue glow on the marketing background only. The window itself is flat dark grey.

### Snipd (snipd.com), the closest product to Pod_Convo

![Snipd Chat with Episode](chat-first-apps/snipd-chat-empty.jpg)
![Snipd transcript](chat-first-apps/snipd-transcript.jpg)

*(Company images from https://www.snipd.com/blog/chat-with-episode-release and https://www.snipd.com/blog/new-snip-design-release)*

- **Chat first screen (observed):** The episode cover and title at the top. Three rows of **sideways-scrolling suggestion chips** with emoji: "What are the key takeaways?", "Give me the 5 best quotes", "What insight did I not snip?", "Write a social post…". Below them is an "Ask anything" pill with a sparkle icon. Dark theme.
- **(source)** Answers include timestamps and quotes, and you can ask where something was mentioned and "jump straight there". The post doesn't show how timestamps look. — https://www.snipd.com/blog/chat-with-episode-release
- **Transcript (observed):** **Serif text** on near-black. Each block has a small grey timestamp ("01:22:44"). When the speaker changes, a **speaker chip** ("Daniel Ek") appears before the time. **The current passage is bright white and the rest is dimmed grey.** A floating white pill reads "**Create snip**". A mini player (art, title, progress line, pause) sits at the bottom.
- **Saved highlights (source):** A snip is now "a single, flexible text field". The AI fills it with a takeaway, "usually two short bullet points". Snips show speaker names. — https://www.snipd.com/blog/new-snip-design-release

### Readwise Reader (Ghostreader)

![Readwise Reader right panel with Chat tab](chat-first-apps/readwise-chat-panel.jpg)
![Readwise save response to note](chat-first-apps/readwise-save-to-note.jpg)

*(Images from Readwise docs: https://docs.readwise.io/reader/guides/ghostreader/chat)*

- **Layout (source + observed):** On desktop, chat lives in a **Chat tab in the right sidebar**, next to Info and Notebook. The document stays the main view, in a large serif. This is a sidebar chat, the opposite of what Pod_Convo wants.
- **Saving (source):** "Save a response to the document's note field by clicking the notebook icon below it". It then syncs with your other notes. **(observed)** The icon is a small notebook glyph next to copy, right-aligned under the answer.
- **Asking about a passage (source):** Select text and choose "Chat about this" (or press `G`). The chat opens "with that highlight attached". Global Ghostreader answers "with citations that link to the source". — https://docs.readwise.io/reader/guides/ghostreader/overview
- **Input (observed):** "Ask anything…" with "Prompts ▾" and "Fast ▾" dropdowns inside the box.

### Claude (claude.ai / claude.com)

![Claude composer on marketing page](chat-first-apps/claude-composer.jpg)
![Claude login](chat-first-apps/claude-login.jpg)

- The chat screen needs a login, so **I didn't see the real answer screen.**
- **Input (observed, marketing):** A white floating card with the prompt text, `+`, "Opus High ▾" and a small **terracotta** square send button. It sits on a pastel textured panel.
- **Type and colour (observed):** Serif display type ("Question what's next", "Keep up with meetings all day") on warm dark greys, with a terracotta accent.
- **(source)** "Every response includes citations", with "Relevant quotes when appropriate". — https://support.claude.com/en/articles/10684626-enabling-and-using-web-search. The page doesn't say how they look.

### Gemini (gemini.google.com, logged out)

![Gemini empty state](chat-first-apps/gemini-empty.jpg)

- **(observed)** Dark, with a left sidebar. One large pill input ("Ask Gemini") with `+`, "Auto ▾" and a mic. Under it is a small `Chat | Task` toggle. A **deep-blue radial glow** sits behind the input, on the empty screen only. A promo image fills the top of the screen.

### T3 Chat (t3.chat, logged out)

![T3 Chat empty state](chat-first-apps/t3chat-empty.jpg)

- **(observed)** A dark plum/mauve theme. The sidebar has a filled "New Chat" button and a "Search your threads…" field. The empty screen has a large muted heading "How can I help you?", category tabs (Create, Explore, Code, Learn), and four example prompts as a plain text list. The input is docked at the bottom with chips inside it: model "GPT-6 Luna ▾", "Instant", "Search", "Attach".

### Tried but not used

- **Le Chat (chat.mistral.ai)** showed a terms modal over everything (now branded "Vibe"). I didn't accept it.
- **ChatGPT Atlas (chatgpt.com/atlas)** redirected to login.

---

## 2. Shared patterns, in more detail

| Pattern | Seen in |
|---|---|
| Conversation in one centred column; side panels fold to rails | ChatGPT, Perplexity, Gemini, T3, Granola, Raycast, NotebookLM |
| Empty state: one heading and one big input in the vertical centre; the input then docks to the bottom | ChatGPT, Perplexity, Gemini, T3, Dia |
| Input is a large pill or rounded card; controls are chips inside it; one coloured send button | All 12 |
| User message is a small right-aligned bubble; the answer has no bubble | ChatGPT, Granola, Raycast, NotebookLM |
| Suggested prompts as chips (often specific to the content) | Snipd, NotebookLM, Raycast, Granola (recipe chip), T3 |
| Citations are tiny inline chips or links; hover opens a card; a row of source cards sits under the text | Perplexity (chip, hover card, cards), NotebookLM (hover quote, click to jump), Dia (cards), ChatGPT (links, domain label) |
| One small "save" button under each answer; saved items become compact cards | NotebookLM ("Save new note"), Readwise (notebook icon) |
| Agent work shown as muted one-line steps with icon and count | Granola, Raycast, Dia |
| Neutral palette plus one accent; dark = black/charcoal; light = off-white/warm | All |
| Serif for headlines or reading text; sans for the interface | Perplexity, Claude, Granola, Dia, Snipd transcript, Readwise |

**(inferred) Why this reads as "modern, sleek":** There's very little chrome around the text. Every surface is a soft rounded shape, and there are almost no borders. One accent colour is used rarely, so it stands out. Type does the hierarchy work: big quiet heading, document-style answers, tiny grey metadata. Small things (chips, hover cards, status lines) carry the detail, so the main screen stays calm.

---

## 3. Standout moves worth stealing for Pod_Convo

1. **An Episode "ask" screen as the first view (Snipd, NotebookLM, ChatGPT).** Show the Episode's cover art and title, one big Ask box, and 4–6 question chips written for this Episode ("What's the main argument?", "Best 5 quotes", "Where do they disagree?"). After the first question, the box docks to the bottom.
2. **Timestamp chips modelled on Perplexity's citation pill.** Put a tiny inline pill at the end of the sentence it supports, e.g. `▶ 12:34` (and `+2` if several moments back it). Hovering opens a small card: speaker, a 1–2 line quote, and a play button. Clicking jumps the video to that moment. NotebookLM's "hover shows the quote, click jumps to it" is the same idea.
3. **Moment cards under an answer (Perplexity source-card row).** A row of 2–4 small cards, each with speaker tag, timestamp and a two-line quote. This gives a quick visual "here's the evidence".
4. **One-click "Keep" (NotebookLM "Save new note", Readwise notebook icon).** Put a small pill under each answer. Kept notes appear as compact cards in a right rail that folds away: title, two-line preview, timestamp chip. Like NotebookLM, the note **keeps its working timestamp chips**.
5. **Granola's floating bottom bar.** Two pills side by side at the bottom: a small "now playing" video/progress pill and the Ask pill, with a `/` recipe chip ("/ Summarise", "/ Quotes"). This keeps the video close without giving it a panel.
6. **Snipd-style transcript.** Serif body text, a small speaker tag, grey monospace timestamps, the **current line bright and the rest dimmed**. When the user selects text, a floating "Ask about this" pill appears (Readwise "Chat about this", Snipd "Create snip").
7. **Quiet working lines (Granola, Raycast).** While the answer is coming, show muted one-line steps with an icon and a count badge: "Read transcript", "Found 3 moments". Use these instead of a spinner.
8. **Evening palette: near-black with one bright accent (ChatGPT, Raycast, Perplexity, Snipd).** Use a charcoal/black background and soft grey secondary text. Save one accent colour for timestamp chips and the send button. Optionally use a serif for the Episode title and transcript only (Granola, Perplexity).

---

## 4. What to avoid

- **Metaphors as the main UI.** None of the 12 apps does this. They all make the conversation the screen. (The film-strip and star-map boards were rejected for being confusing.)
- **Bubbles around AI answers.** Every app keeps answers as plain document text. Bubbles are only for the user's short message. (inferred: bubbles everywhere is the "bubbly friendly" look already rejected)
- **Big `[1]`-style footnote numbers or long reference lists** as the main way to show sources. Current apps use small chips that open on hover. (inferred from Perplexity, NotebookLM and ChatGPT)
- **Three equal panels always open.** NotebookLM does this, but its side panels fold to rails, and Pod_Convo's brief says chat is the main part of the screen. (inferred) Keep the Transcript and Kept notes in rails that fold away.
- **Blue-grey "pro tool" dark mode with borders everywhere.** The apps here use black/charcoal and soft surfaces, with very few borders. (inferred; the "dark three-pane pro tool" board was rejected)
- **Gradients or glows behind the reading area.** Gemini, Raycast and Dia keep glows and colour fields on the empty screen or marketing background, never behind answer text. (observed)
- **Every control visible at once.** Model, mode and attach live as small chips inside the input. Copy, save and retry sit in a small row under each answer. (observed across apps)

---

## Sources

First-party pages and help docs:
- Perplexity help — https://www.perplexity.ai/help-center/en/articles/10352895-how-does-perplexity-work
- NotebookLM / Gemini Notebook help — https://support.google.com/notebooklm/answer/16179559
- NotebookLM redesign (Dec 2024) — https://blog.google/technology/google-labs/notebooklm-new-features-december-2024/
- NotebookLM chat upgrade — https://blog.google/technology/google-labs/notebooklm-custom-personas-engine-upgrade/
- Granola Chat — https://www.granola.ai/blog/granola-chat-just-got-smarter
- Granola new look — https://www.granola.ai/blog/a-new-look-for-granola
- Snipd Chat with Episodes — https://www.snipd.com/blog/chat-with-episode-release
- Snipd snip redesign — https://www.snipd.com/blog/new-snip-design-release
- Snipd features — https://www.snipd.com/all-features
- Readwise Ghostreader overview — https://docs.readwise.io/reader/guides/ghostreader/overview
- Readwise Ghostreader chat — https://docs.readwise.io/reader/guides/ghostreader/chat
- Claude web search help — https://support.claude.com/en/articles/10684626-enabling-and-using-web-search
- Dia changelog 0.47.0 — https://diabrowser.com/changelog/0-47-0

Pages screenshotted (logged out, 2026-12-09): chatgpt.com, perplexity.ai, perplexity.ai/discover (one article), notebooklm.google, granola.ai, diabrowser.com, raycast.com/core-features/ai, snipd.com, readwise.io/read, claude.com/product/overview, claude.ai/login, gemini.google.com, t3.chat.

Third-party (used once, labelled): https://coldiq.com/university/dia/how-to-use-dia
