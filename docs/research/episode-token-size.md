# How big is an Episode for the AI, and what happens when a Chat fills up?

**Date:** 2026-12-09
**Question:** [Issue #8](https://github.com/samsun076/Pod_Convo/issues/8). How many tokens is a 3–4 h Episode Transcript? How much room is left for a Chat in the context windows that `claude` and `codex` use? What do the two CLIs do when a Chat fills up? How do we keep long Chats accurate?
**Method:**
- Measured three real Lex Fridman Podcast Episodes (3.7 h, 4.4 h, 5.3 h). Captions came from `yt-dlp --skip-download --write-auto-subs --sub-langs en` and the show's official transcript pages. No video or audio was downloaded.
- Counted GPT tokens exactly with `tiktoken` (`o200k_base`). No Anthropic API key is configured, so Claude tokens are **estimated** from Anthropic's published words-to-tokens ratio. The script is in [Appendix A](#appendix-a-how-the-numbers-were-made).
- Limits and behaviour come from primary sources only: Anthropic and OpenAI docs, plus the Codex source code at the tag matching the installed `codex-cli 0.172.0` (commit [`3d86e43`](https://github.com/openai/codex/tree/3d86e43b075adeba2193ec5c22ac92f55afd82e6)). Installed `claude` is 2.1.333.
- Anything not stated by a source is marked **(inferred)**.

---

## TL;DR

1. **A 3–4 hour Episode is about 60–95k tokens for the AI, including speaker names and timestamps.** That's roughly 41–45k spoken words. GPT counts about 60–63k tokens. Claude's newer tokenizer is estimated at about 85–95k. A 5-hour Episode is about 80k (GPT) to 115k (Claude, estimated).
2. **The whole Episode fits easily.** The default Claude model (Opus 5.5) has a 1M-token window. Codex's recommended model (GPT-6.2 Sol) gets 500k by default in Codex. The Transcript takes about a tenth to a fifth of that. With the Transcript loaded, there's still room for roughly 100+ normal questions and answers before anything has to be squeezed **(inferred)**.
3. **When a Chat fills up, both CLIs summarise ("compact") the old conversation automatically.** Claude Code does this near 367k tokens by default (not at 1M). Codex does it at 90% of the window, so about 450k on GPT-6.2 Sol. **A big Transcript that was only read or pasted in earlier doesn't survive this summary word-for-word.** Claude brings back files over 5,000 tokens as just a file path. Codex keeps only about 20k tokens of recent user messages.
4. **Two places keep the Transcript safe:**
   - The system prompt (`claude --append-system-prompt-file`) or Codex's developer instructions. Both are re-applied after compaction.
   - The file on disk, which the AI can search and re-read at any time.

   One trap: Claude's Read tool won't read a whole file over 256 KB, and a 4 h+ Transcript is 280–320 KB. Codex cuts every shell output to about 10k tokens.
5. **Recommendation:** keep the AI-facing Transcript as compact Markdown and split it into roughly 1-hour part files.
   - Put the whole Transcript in the system prompt so the AI "knows the whole Episode". Let it grep and read the part files for exact quotes and timestamps.
   - Pod_Convo keeps its own copy of each Chat. When a Chat gets long, offer to start a new one seeded with the Summary and a short recap, instead of relying on the CLI's auto-compaction.
   - Never feed the AI word-level JSON. One Episode in that form is about 450k tokens.

---

## 1. How big is an Episode? (measured)

### 1.1 The three Episodes

| Episode | YouTube ID | Length |
|---|---|---|
| #506 Daniel Kokotajlo, "Threat of Superintelligent AI" | `69lmLakvDdE` | 3 h 40 min |
| #490 "State of AI in 2026" (3 speakers) | `EV7WhVT270Q` | 4 h 25 min |
| #501 DHH, "Future of Programming" | `NYFGCESmikA` | 5 h 16 min |

Lengths come from `yt-dlp --flat-playlist` on [youtube.com/@lexfridman/videos](https://www.youtube.com/@lexfridman/videos).

### 1.2 Results

"Labelled" means the likely Transcript format: one paragraph per caption segment, each starting with a timestamp and speaker. In the official transcripts that's about one segment per 20 s.

```
**[00:00:52] Lex Fridman:** It's important to be honest and rigorous in our analysis...
```

| Episode | Words | Speaker turns | GPT tokens, plain | GPT tokens, labelled | Labelled file size | Claude tokens, plain (est.) | Claude tokens, labelled (est.) |
|---|---|---|---|---|---|---|---|
| #506 (3.7 h) | 41,033 | 469 | 50,737 | **59,703** | 254 KB | 73,900 | **87,000** |
| #490 (4.4 h) | 45,236 | 440 | 54,952 | **62,534** | 277 KB | 81,500 | **92,800** |
| #501 (5.3 h) | 53,010 | 840 | 66,013 | **78,763** | 319 KB | 95,500 | **114,000** |
| **Per hour** | ~10–11k | ~100–160 | ~12.5–14k | **~14–16k** | ~60–70 KB | ~18–20k | **~21–24k** |

How to read this:
- **Words.** Speech runs at 170–190 words per minute. The word count is from the official transcript pages ([example](https://lexfridman.com/daniel-kokotajlo-transcript)). The YouTube captions agree within about 3%. For #506, YouTube's uploaded English captions have 41,600 words and YouTube's auto-generated (ASR) captions have 42,117.
- **GPT tokens** are an exact count with `tiktoken` `o200k_base`, about 1.2 tokens per word. That's OpenAI's published GPT-4o/GPT-5-era tokenizer. **(inferred)** that GPT-6.x in Codex tokenizes English about the same; OpenAI doesn't publish the GPT-6.x tokenizer.
- **Claude tokens are an estimate:** words × (1,000,000 / 555,000) ≈ 1.8 tokens per word. Anthropic's models page says: "1M tokens is roughly 555k words or 2.5M Unicode characters on the current tokenizer (introduced with Claude Opus 4.7); models before it fit about 750k words in 1M tokens" ([models overview](https://platform.claude.com/docs/en/about-claude/models/overview)). The pricing page says the newer tokenizer "produces approximately 30% more tokens for the same text" ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
  - The exact count needs the [token counting API](https://platform.claude.com/docs/en/build-with-claude/token-counting) with a key. Run it once a key exists.
  - **(inferred)** This is probably a little high for plain conversational English, so treat it as a safe planning number.
- **Labelling overhead** (speaker plus `[hh:mm:ss]` per paragraph) adds **+12% to +19%**. A turn-heavy Episode like DHH, with 840 turns, is at the top of that range. Putting a timestamp on every *sentence* instead would add +34% to +42%.

### 1.3 Formats that do NOT fit

| Same Episode (#506) as… | GPT tokens |
|---|---|
| Plain text | 50,737 |
| Markdown, timestamp + speaker per paragraph | 59,703 |
| JSON array, `{start, speaker, text}` per segment (pretty-printed) | 68,976 |
| **Word-level JSON** (`{"t":12.34,"w":"word"}` per word, from YouTube ASR) | **453,416** |

Word-level timing JSON is about 8× bigger. It wouldn't even fit Codex's default 272k window on GPT-6.2 Astra. Keep word-level timing for the app (click a word to jump in the video), but **never hand it to the AI**.

### 1.4 Side findings (useful for #14)

- **Lex Fridman publishes official transcripts with speaker names and timestamps** at `lexfridman.com/<slug>-transcript`. Each segment links to `youtube.com/watch?v=<id>&t=<seconds>`. The HTML is simple: `div.ts-segment` › `span.ts-name`, `span.ts-timestamp`, `span.ts-text` (observed).
- **Lex's YouTube channel also has uploaded, human-made English captions.** In those, `- ` marks a speaker change: 435 markers in #506 against 469 turns on the official page (observed). YouTube's auto-captions are punctuated but have **no speaker info** (observed).
- So for some Shows, a good Transcript already exists without running Whisper. That's relevant to [#14](https://github.com/samsun076/Pod_Convo/issues/14).

---

## 2. Context windows and output limits (late 2026)

### 2.1 Claude (`claude` CLI)

| Fact | Value | Source |
|---|---|---|
| Default model on Pro, Max, Ultra, Team, Enterprise and API | **Opus 5.5** | "Pro, Max, Ultra, Team, Enterprise, and Anthropic API: defaults to Opus 5.5" ([model config](https://code.claude.com/docs/en/model-config)) |
| Opus 5.5 / Sonnet 5.5 context window | **1M tokens** | [models overview](https://platform.claude.com/docs/en/about-claude/models/overview) |
| Max output per response | **128K tokens** | [models overview](https://platform.claude.com/docs/en/about-claude/models/overview) |
| 1M without a `[1m]` suffix | Yes, for current models | "Fable models, Sonnet 5 and later, Haiku 5.5, and Opus 4.7 and later run with the 1M window by default, with no `[1m]` suffix needed." ([model config](https://code.claude.com/docs/en/model-config)) |
| Long-context surcharge | None on the API | "the 1M context window uses standard model pricing with no premium for tokens beyond 200K, except on Haiku 5.5" ([model config](https://code.claude.com/docs/en/model-config)) |
| **Where Claude Code actually compacts** | **~367K by default** | "On `auto` at 400K, compaction runs at about 367K tokens." `/autocompact 1M` moves it to "about 967K tokens" ([model config, Compaction near 400K](https://code.claude.com/docs/en/model-config)) |

### 2.2 Codex (`codex` CLI, ChatGPT sign-in)

| Fact | Value | Source |
|---|---|---|
| Default model | "a recommended model", not named in the docs | "If you don't specify a model, the ChatGPT desktop app, Codex CLI, or IDE extension uses a recommended model." ([Codex models](https://developers.openai.com/codex/models)) |
| Likely default | **GPT-6.2 Sol (inferred)** | It's priority 1 in the model catalog Codex downloaded to `~/.codex/models_cache.json` on this Mac (fetched 2026-12-09) |
| GPT-6.2 Sol context in Codex | **500,000** by default | "Default context in Codex: 500,000 tokens" ([Codex models](https://developers.openai.com/codex/models)) |
| GPT-6.2 Astra context in Codex | **272,000** by default | same page |
| Raising the window | Possible via `model_context_window` | "GPT-6.2 Astra and GPT-6.2 Sol each support a context window of up to 1 million tokens." Set with `model_context_window` ([Codex models](https://developers.openai.com/codex/models)) |
| Cap on that override (local catalog) | 872,000 | The catalog lists `max_context_window: 872000`. The source calls this field the "Maximum context window allowed for config overrides" ([source](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/protocol/src/openai_models.rs#L480-L482)). **(inferred)** In practice Codex caps an override below the 1M the docs mention. |
| GPT-6.2 Sol / Astra on the API | 1,050,000 context, **128,000 max output** | [gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol), [gpt-6.2-astra](https://developers.openai.com/api/docs/models/gpt-6.2-astra) |
| **Where Codex compacts** | **90% of the context window** | Source comment: "When omitted, core derives it from `context_window` (90%). When provided, core clamps it to 90%" ([openai_models.rs L483-L487](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/protocol/src/openai_models.rs#L483-L487), [L584-L595](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/protocol/src/openai_models.rs#L584-L595)). So **450k on Sol** and **244.8k on Astra**. |
| Usable share for input | 95% of the window | `default_effective_context_window_percent() -> 95` ([L414-L416](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/protocol/src/openai_models.rs#L414-L416)) |
| Lowering the compaction point | `model_auto_compact_token_limit` | "Token threshold that triggers automatic history compaction (unset uses model defaults)" ([config reference](https://developers.openai.com/codex/config-reference)) |

### 2.3 Room left for a Chat

All of these are **(inferred)** arithmetic: compaction point − baseline − Transcript.
- **Baseline** means the CLI's own system prompt, tools and instruction files. It's a guess of about 15–30k. The Claude Code docs' example session shows about 7.8k "before you type" for a small setup ([context window](https://code.claude.com/docs/en/context-window)), and plugins, MCP servers and CLAUDE.md add more. Measure it in the Chat prototype: run `/context`, or read `usage` from the first `stream-json` result.
- **Transcript** uses the labelled estimates from §1.2: Claude 87–114k, GPT 60–79k.

| Backend | Compacts at | Room for the Chat, 3.7 h Episode | Room, 5.3 h Episode |
|---|---|---|---|
| `claude`, Opus 5.5, default `auto` | ~367k | ~250k | ~225k |
| `claude`, Opus 5.5, `--autocompact 1M` | ~967k | ~850k | ~825k |
| `codex`, GPT-6.2 Sol, default | 450k | ~370k | ~350k |
| `codex`, GPT-6.2 Astra, default | 244.8k | ~165k | ~145k |

What fills that room **(inferred)**:
- **A plain Q&A turn** (short question plus a 300–1,500-token answer) is about 1–2k tokens. That's 100+ turns before compaction on every backend.
- **A turn where the AI greps and reads a slice of the Transcript** is about 3–7k. That's roughly 30–60 turns.
- **A turn that re-reads the whole Transcript** is about 60–115k. That fills Claude's default window in 2–3 turns, so don't design for that.

Output limits (128K) don't matter for a Chat. They only matter if the Summary is generated in one call. A Summary is a few thousand tokens, so it fits easily (see [#4](https://github.com/samsun076/Pod_Convo/issues/4)).

---

## 3. What happens when a Chat fills up

### 3.1 `claude`

**Auto-compaction.** "Claude Code compacts automatically as you approach the auto-compact window, so a long conversation doesn't end your session." The summary "keeps your requests and key code snippets, but detailed instructions from early in the conversation may be lost" ([context window](https://code.claude.com/docs/en/context-window); [how it works](https://code.claude.com/docs/en/how-claude-code-works)). By default this happens near 367k on 1M models (§2.1). You can change it with `--autocompact <tokens>`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, or the `autoCompactWindow` setting ([model config](https://code.claude.com/docs/en/model-config); [CLI reference](https://code.claude.com/docs/en/cli-reference)).

**What survives compaction**, from the table in the [context window](https://code.claude.com/docs/en/context-window) docs:
- "System prompt and output style: Both still apply". **This includes `--append-system-prompt-file` text.**
- Project-root CLAUDE.md is "Re-injected from disk".
- "Files Claude read or edited: Claude Code re-reads up to five, most recently modified first … **A file over 5,000 tokens comes back as a path reference without its content**". So a 60–115k-token Transcript read with the Read tool is *not* restored. Only its path is.
- Anything the user pasted into the conversation (for example the Transcript as the first message) gets summarised with everything else.

**Thrashing guard.** "If a single file or tool output is so large that context refills immediately after each summary, Claude Code stops auto-compacting after a few attempts and shows an error instead of looping" ([how it works](https://code.claude.com/docs/en/how-claude-code-works)).

**Manual control:**
- `/compact [instructions]` "replace[s] history with a summary, optionally focused on what you specify" ([sessions](https://code.claude.com/docs/en/sessions)).
- A "Compact Instructions" section in CLAUDE.md steers it ([how it works](https://code.claude.com/docs/en/how-claude-code-works)).
- `/clear` starts fresh ([sessions](https://code.claude.com/docs/en/sessions)).

**Read tool limits.** These matter for re-anchoring ([tools reference, Large files](https://code.claude.com/docs/en/tools-reference)):
- "By default one call returns at most 25,000 tokens … and refuses a whole file over 256 KB, so Claude reads a larger file in pages with `offset` and `limit`."
- A whole file over the token limit gives "the first page of the file, with a `PARTIAL view` notice".
- `allow_large: true` (v2.1.296+) can read it in one call "sized against the room left in the session's context window".
- **A 4.4–5.3 h labelled Transcript (277–319 KB) is over 256 KB.** A 3.7 h one (254 KB) is just under (§1.2).

**Session files and resume:**
- Transcripts are JSONL at `~/.claude/projects/<project>/<session-id>.jsonl`. "The entry format is internal to Claude Code and changes between versions." Retention is 30 days by default (`cleanupPeriodDays`) ([sessions](https://code.claude.com/docs/en/sessions)).
- `claude -p --resume <session-id>` sends a follow-up to an existing session. `--continue` takes the most recent one. `--fork-session` copies a session instead of reusing it. `--session-id <uuid>` picks the ID up front. `--no-session-persistence` turns saving off ([sessions](https://code.claude.com/docs/en/sessions); [CLI reference](https://code.claude.com/docs/en/cli-reference)).
- Sessions created with `-p` don't appear in the picker or in plain `--continue`, but `claude -p --continue` and `--resume <id>` reach them ([sessions](https://code.claude.com/docs/en/sessions)).
- On resume, "If the session was compacted, Claude continues with the last compaction's summary, the messages that compaction left unsummarized, and every message since" ([sessions](https://code.claude.com/docs/en/sessions)).
- The system prompt is "record[ed] … in the session. Until the conversation is compacted, every later request uses that recorded prompt, including after you return to the conversation with `--resume`" ([CLI reference](https://code.claude.com/docs/en/cli-reference)).
- Flags like `--add-dir`, `--mcp-config` and `--allowedTools` must be passed again on resume ([sessions](https://code.claude.com/docs/en/sessions)).

**Prompt caching (cost and limits):**
- Each turn re-sends the full context. The unchanged prefix is "bill[ed] … at the cached token rate" ([prompt caching](https://code.claude.com/docs/en/prompt-caching)).
- On a subscription, the main conversation gets a **1-hour** cache TTL. With an API key it gets **5 minutes** ([prompt caching, Which TTL](https://code.claude.com/docs/en/prompt-caching)).
- Compaction "invalidates the conversation layer" ([prompt caching](https://code.claude.com/docs/en/prompt-caching)).
- "a one-line question in a session that has been open all day still draws usage for the whole conversation" ([costs](https://code.claude.com/docs/en/costs)). So a loaded Transcript is paid for, at the cache rate, **on every question**.
- API prices for Opus 5.5: input $4/MTok, 5-min cache write $5, 1-h write $8, cache hit $0.20, output $20 ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)).
- **(inferred)** With a 120k context on the API key fallback:
  - The first turn is about $0.60 (5-min write) or $0.96 (1-h write).
  - Each warm follow-up is about $0.024 input plus about $0.02 for a 1k-token answer.
  - After the cache expires, the next turn pays the write price again.

### 3.2 `codex`

**Auto-compaction:**
- Triggers at 90% of the window (§2.2).
- With the OpenAI provider, Codex uses **server-side ("remote") compaction**. The code branches on `provider.capabilities().remote_compaction` ([turn.rs L1850](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/session/turn.rs#L1850)).
- The local compaction path keeps a summary plus **only the newest user messages, up to 20,000 tokens in total** (`COMPACT_USER_MESSAGE_MAX_TOKENS: usize = 20_000`). A user message that doesn't fit has its content emptied ([compact.rs L69](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/compact.rs#L69), [L745-L800](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/compact.rs#L745-L800)).
- **(inferred)** A Transcript pasted as the first message is lost word-for-word after compaction on either path.
- After compaction, Codex "Re-inject[s] canonical context from the current session" ([compact.rs L720](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/compact.rs#L720-L724)). That initial context includes `developer_instructions` ([session/mod.rs L5276-L5280](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/session/mod.rs#L5276-L5280)). `developer_instructions` is a config key: "Developer instructions inserted as a `developer` role message" ([config.schema.json L8144](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/config.schema.json#L8144)).
- **(inferred)** A Transcript placed in developer instructions survives compaction, like Claude's system prompt does.

**Manual control:**
- `/compact`: "Compact the current chat's context." `/new`: "Start a blank chat in the same local workspace." `/status`: "Show the chat ID, context usage, and rate limits." ([slash commands](https://developers.openai.com/codex/reference/slash-commands))
- Config keys: `model_auto_compact_token_limit`, `compact_prompt` ("Inline override for the history compaction prompt") and `experimental_compact_prompt_file` ([config reference](https://developers.openai.com/codex/config-reference)).

**Tool output truncation (matters for re-anchoring):**
- Codex has no Read tool. It reads files through shell commands, and each command's output is cut by the model's `truncation_policy` before the model sees it ([tools/mod.rs L95-L106](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/tools/mod.rs#L95-L106)).
- The local catalog sets that policy to `{"mode":"tokens","limit":10000}` for every listed model (observed in `~/.codex/models_cache.json`).
- `tool_output_token_limit` is the config override: "Token budget applied when storing tool/function outputs in the context manager" ([config.schema.json L9369](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/config.schema.json#L9369)).
- **So `cat transcript.md` shows Codex only about 10k tokens.** It has to page (`sed -n`) or search (`rg`).
- Text piped into `codex exec` on stdin is part of the prompt, not tool output. "If stdin is piped and a prompt is also provided, stdin is appended as a `<stdin>` block" (`codex exec --help`, v0.172.0).

**Session files and resume:**
- `codex exec resume --last "…"` or `codex exec resume <SESSION_ID>` continues a run. Codex reuses the session's working directory, workspace roots and sandbox permissions. `--ephemeral` avoids "persist[ing] session rollout files to disk" ([non-interactive mode](https://developers.openai.com/codex/noninteractive)).
- Interactive: `codex resume` / `codex resume --last` ("scopes `--last` to the current working directory unless you pass `--all`"), and `codex fork` ([CLI commands](https://developers.openai.com/codex/cli/reference); `codex --help`).
- Rollouts live under `$CODEX_HOME/sessions` ([session_rollout_init_error.rs L40](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/core/src/session_rollout_init_error.rs#L40)). On this Mac that's `~/.codex/sessions/YYYY/MM/…` (observed).
- `history.persistence` (`save-all | none`) controls "whether Codex saves session transcripts to history.jsonl" ([config reference](https://developers.openai.com/codex/config-reference)).

**Prompt caching (cost and limits):**
- OpenAI: "Prompt caching is enabled by default." The minimum is 1,024 tokens for GPT-5.6+. The default lifetime is **30 minutes** for GPT-5.6 and later, with 12 hours available in the Responses API ([prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)).
- `codex exec --json` reports `cached_input_tokens` in `turn.completed` ([non-interactive mode](https://developers.openai.com/codex/noninteractive)).
- On ChatGPT plans, "Model choice, context, reasoning, tool use, retrieval, and caching all affect usage". GPT-6.2 Sol is listed at 2.5 credits per million cached input tokens against 50 for uncached input. "GPT-6.1 Sol usage drawn from your subscription has no long-context surcharge" ([Codex pricing](https://developers.openai.com/codex/pricing)).
- API price for GPT-6.2 Sol: $2 input, $0.10 cached, $10 output per 1M ([model page](https://developers.openai.com/api/docs/models/gpt-6.2-sol)).
- **(inferred)** Each warm follow-up over an 80k Transcript costs about $0.008 of input on the API fallback.

---

## 4. Options for keeping long Chats accurate

| # | Option | How it works | Pros | Cons |
|---|---|---|---|---|
| A | **Transcript in the system prompt** | `claude -p --append-system-prompt-file <episode>/transcript.md`. For Codex, `developer_instructions` (through `-c` or app-server thread config, **(inferred)** for the exact field). | The AI always "knows the whole Episode", which is best for "what was the overall argument" questions. **It survives compaction** (§3.1, §3.2). Cache makes follow-ups cheap. | Every question re-reads about 60–115k tokens from cache, which costs subscription usage ([costs](https://code.claude.com/docs/en/costs)). The first question after a cache timeout (1 h Claude subscription, 30 min OpenAI) is slow and full price. |
| B | **Re-anchor on the file** | The Episode folder is the working directory, and the AI uses Read/Grep (Claude) or `rg`/`sed` (Codex) to fetch the exact passage, then quotes it with `[hh:mm:ss]`. | Always exact. Survives compaction because the file is on disk. Cheap per turn when slices are small. Natural for timestamp links. | Keyword search can miss paraphrased ideas. More tool calls mean more latency. The AI must decide to look. Read refuses whole files over 256 KB and Codex truncates output at about 10k tokens (§3), so **split the Transcript into ~1 h part files (≈15–24k tokens each)**. |
| C | **Fresh Chat seeded with a summary** | When a Chat gets long, Pod_Convo starts a new session with the Summary plus a short recap of the old Chat (its own, not the CLI's). The Transcript stays available through A and/or B. | Predictable. Avoids an invisible auto-compaction mid-answer. Cheap. Pod_Convo controls what's kept. | Loses fine detail of the old Chat unless the recap keeps it. Pod_Convo must store the Chat history itself, which is needed anyway because CLI session files are internal and expire after 30 days ([sessions](https://code.claude.com/docs/en/sessions)). |
| D | **Custom compaction instructions** | CLAUDE.md "Compact Instructions" / `/compact <focus>`. Codex `compact_prompt`. Ask it to keep the questions asked, the answers, and their timestamps. | Almost free to add. | Still a lossy summary written by the model. You can't control when it fires (unless you set the window). |
| E | **Search index (chunks + BM25 or embeddings)** | Pre-chunk the Transcript, then expose "search Episode" as a tool (MCP) or a small CLI. | Scales to many Episodes and cross-Episode questions later. Finds paraphrases if embeddings are used. | More to build. Embeddings need another model. Overkill for one Episode that already fits in context **(inferred)**. Cross-Episode links are out of scope for v1 ([#1](https://github.com/samsun076/Pod_Convo/issues/1)). |
| F | **Raise the compaction point** | `claude --autocompact 1M`. Codex `model_context_window` up to the 872k catalog cap. | More turns before any summary. | Every turn sends a bigger context, so it costs more usage. Anthropic set the 400K default "to lower the cost of long sessions" ([model config](https://code.claude.com/docs/en/model-config)). |

**Recommended v1 mix (inferred):**
- **A + B + C:** the whole Transcript in the system prompt or developer instructions, a split Transcript on disk for exact quotes, and app-owned Chat history with a "start fresh Chat" offer.
- The offer appears when the Chat nears about 70% of the CLI's compaction point. Pod_Convo can read token usage from `stream-json` / `--json` events.
- Add D as a cheap safety net. Skip E and F for v1.

---

## 5. What this changes elsewhere

- **[#10](https://github.com/samsun076/Pod_Convo/issues/10) "How many Chats per Episode…":** "Too long" is a real limit, but a distant one. It's about 100+ turns, or 30–60 turns with heavy quoting. Compaction silently drops a pasted or read Transcript, so Pod_Convo should own the Chat history and offer a fresh Chat rather than lean on CLI auto-compaction.
- **[#5](https://github.com/samsun076/Pod_Convo/issues/5) "Exactly how does the app talk to claude / codex":**
  - Pass the Transcript with `--append-system-prompt-file` (Claude) or `developer_instructions` (Codex).
  - Set `--session-id` up front and use `--resume`.
  - Pass `--add-dir` / tools again on every resume.
  - Expect a 1 h (Claude subscription) or 30 min (OpenAI) cache lifetime.
  - Read `usage` from the event stream to drive a context meter.
- **Episode folder layout (map: "Not yet specified"):**
  - Keep `transcript.md` compact (one paragraph per speaker turn with `[hh:mm:ss]`).
  - Also write ~1 h parts (`transcript/part-01.md`, …) so they fit Read's 256 KB / 25k-token page and Codex's 10k-token output.
  - Keep word-level timing in a separate JSON that the AI never reads (453k tokens for one Episode).
- **[#4](https://github.com/samsun076/Pod_Convo/issues/4) Summary:** a whole Episode fits in one call on every default model, so no map-reduce summarising is needed for v1 **(inferred)**.
- **[#14](https://github.com/samsun076/Pod_Convo/issues/14) "Is Whisper the only source":** some Shows publish speaker-labelled, timestamped transcripts (Lex Fridman does), and some YouTube channels upload human captions with speaker-change markers (§1.4).

---

## Appendix A: How the numbers were made

1. **List Episodes:**
   ```
   yt-dlp --flat-playlist --playlist-end 30 --print "%(id)s|%(duration)s|%(title)s" https://www.youtube.com/@lexfridman/videos
   ```
2. **Captions (no media download):**
   ```
   yt-dlp --skip-download --write-auto-subs --sub-langs en --sub-format json3 -o "%(id)s.%(ext)s" <url>
   ```
   - yt-dlp version 2026.10.26.
   - With `--write-subs` added as well, yt-dlp returns the channel's uploaded human captions. With only `--write-auto-subs` it returns ASR captions with per-word offsets.
   - Text = all `events[].segs[].utf8`, joined, with `[Music]`-style tags removed.
3. **Speaker-labelled text:** parsed the `div.ts-segment` blocks from `https://lexfridman.com/{daniel-kokotajlo,ai-sota-2026,dhh-2}-transcript` into `(speaker, hh:mm:ss, text)`. Rendered as:
   - plain text
   - Lex's own style, `Name (hh:mm:ss) text` (+12% to +16% GPT tokens)
   - Markdown `**[hh:mm:ss] Name:** text` (+14% to +19%, used in §1.2)
   - pretty JSON
4. **Tokens:**
   - GPT: `tiktoken` 0.12.0, `get_encoding("o200k_base")`.
   - Claude: words × 1,000,000 / 555,000, from the [models overview](https://platform.claude.com/docs/en/about-claude/models/overview). The labelled Claude figure applies the same labelled/plain ratio measured with o200k.
   - No `ANTHROPIC_API_KEY` or `ant` profile was configured, so the [token counting API](https://platform.claude.com/docs/en/build-with-claude/token-counting) wasn't used. **Follow-up:** with a key, count one Markdown Transcript with `messages.count_tokens(model="claude-opus-5-5")` to replace the estimate.

## Appendix B: Source snapshots

- Claude Code docs (code.claude.com) and Claude API docs (platform.claude.com) were read on 2026-12-09. Installed `claude` is 2.1.333.
- OpenAI Codex docs: `developers.openai.com/codex/*` now redirects to `learn.chatgpt.com/docs/*`. Read on 2026-12-09.
- Codex source: [openai/codex @ `3d86e43`](https://github.com/openai/codex/tree/3d86e43b075adeba2193ec5c22ac92f55afd82e6) (tag `rust-v0.172.0`), matching installed `codex-cli 0.172.0`.
- Local observations on this Mac: `~/.codex/models_cache.json` (fetched by Codex 2026-12-09T20:50Z) and the `~/.codex/sessions/` layout. These are the user's machine state, not a published source.
