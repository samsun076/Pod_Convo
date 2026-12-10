# What Orca, Herdr and T3 Code do best when running `claude` / `codex`

**Date:** 2026-12-10
**Ticket:** [#17](https://github.com/samsun076/Pod_Convo/issues/17), part of [#1](https://github.com/samsun076/Pod_Convo/issues/1)
**Builds on:** `docs/research/ade-chat-integration.md` (branch `research/ade-chat-integration`). That note covers *which* mechanism each app uses and the terms. This note covers *how well* they run it: process life, sessions, sign-in, context, errors and versions.
**Method:** Source code cloned at the commits in [Appendix A](#appendix-a-sources), plus each project's own docs. I also ran a few probes against the installed CLIs (Claude Code 2.1.333, codex-cli 0.172.0) using an empty, throwaway config folder, so no real login was touched ([§7](#7-what-the-clis-themselves-say-when-logged-out-local-probes)).

Link shorthand: **O** = Orca, **T** = T3 Code, **H** = Herdr, each pinned to the commit in Appendix A.

---

## TL;DR

1. **Herdr has no chat.** It runs `claude` / `codex` as normal terminal programs in panes and reads the screen to tell "working / blocked / idle". It never uses `-p` / stream-json / app-server. So it has no JSON-mode lessons, but it has two useful ones: **rules that can be updated without a new release**, and **its hooks live in your real `~/.claude/settings.json` and `~/.codex/hooks.json`** (true on this machine). Pod_Convo's clean room has to keep them out.
2. **Orca and T3 Code are built the same way.** Claude runs through the Agent SDK pointed at the user's own `claude`, with **one process per chat**. Codex runs on **one shared `codex app-server`** for many chats. Both reap idle processes, use the CLI's own interrupt for Stop, can queue or "steer" follow-ups, keep their own copy of the chat in SQLite, and resume with `--resume <id>` / `thread/resume`.
3. **Not logged in: both detect it *before* the user sends,** using the same signals: Claude's `initialize` reply says `tokenSource: "none"`, and Codex's `account/read` says `account: null, requiresOpenaiAuth: true`. Both also catch it mid-chat (Claude `error: "authentication_failed"`, Codex HTTP 401).
4. **What they show differs.**
   - **Orca:** "Claude isn't signed in. Run `claude auth login`…" with a **Sign in** button that opens a *visible terminal tab* running `claude auth login` / `codex login`. It never calls app-server `account/login/start`.
   - **T3 Code:** "Claude Code is not signed in. Sign in to Claude Code in this provider's settings, or run `claude auth login`, then try again." Its banner reads "{provider} is not signed in on {computer} / Sign in to use it here." with a **Set up {provider}** button. That leads to an in-app sign-in which runs `claude auth login --claudeai` hidden and grabs the URL, or calls Codex `account/login/start` and shows the link.
5. **Best for Pod_Convo:** copy the detection from both, and Orca's wording ("X isn't signed in. Run `<command>`."). Since Pod_Convo has decided on no login button of its own, show the command with a **Copy** button and a **Check again** button. Don't copy T3's in-app Claude sign-in.
   - Codex warning: app-server **accepts a turn while logged out**, then retries for about 15 s before failing with 401. Always call `account/read` first.

---

## 1. At a glance

| | Orca | T3 Code | Herdr |
|---|---|---|---|
| Claude transport | Agent SDK `query()` → user's `claude`, stream-json | Agent SDK `query()` → user's `claude` (SDK's bundled binaries removed) | Terminal pane (PTY) only |
| Codex transport | `codex app-server`, shared | `codex app-server -c thread_unload_delay_secs=0`, shared | Terminal pane only |
| Processes | Claude: 1 per chat. Codex: 1 server per launch setup | Claude: 1 per thread. Codex: 1 shared server | Whatever the user runs |
| Idle shutdown | 30 min default (setting), swept every 5 min. Codex server stops 60 s after its last chat | 2 min if it can resume natively (Claude and Codex both can), 30 min if not, pinned max 4 h | None (panes live on) |
| Stop | SDK `interrupt()` (3 s) / `turn/interrupt` (5 s), then kill | SDK `interrupt()` / `turn/interrupt`, 10 s, then **Force stop** banner | User presses keys in the TUI |
| Follow-ups | Queue by default. **Steer** injects into the running turn | Steer / queue / restart, chosen per message | n/a |
| Resume after restart | Own SQLite journal + `--resume` / `thread/resume` | Own event store + `resume` / `thread/resume`. Auto-"continue" cut-off turns | Re-types `claude --resume <id>` / `codex resume <id>` into the pane (id comes from a hook) |
| Not-logged-in check | Before send + mid-turn | Every 5 min health check + mid-turn (Claude) | None |
| Login action | **Sign in** → visible terminal runs `claude auth login` / `codex login` | **Set up** → in-app flow: hidden `claude auth login --claudeai`, or app-server `account/login/start` | None |
| Context meter | Ring: "Context X of Y tokens, N% used", red ≥90% | "Context: N% used", "Compacts automatically at about N tokens." | None |
| Version policy | Codex min 0.136.0 (hard). Claude: per-feature version floors + flag probes | Remote-updatable `model-manifest.json`: supported / graceful / unsupported / broken ranges | Remote-updatable screen-rule manifests |

---

## 2. Process life

### Orca
- **Claude: one CLI per chat.** Each chat connection makes its own SDK `query()` ([O `src/main/claude/claude-stream-json-connection.ts#L115-L136`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/claude-stream-json-connection.ts#L115-L136)).
- **Codex: shared server.** "One server per launch key serves every chat on it" ([O `codex-shared-server-pool.ts#L61-L62`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/app-server/shared-servers/codex-shared-server-pool.ts#L61-L62)). The key is binary + flags + account home + env ([O `codex-shared-server-key.ts#L57`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/app-server/shared-servers/codex-shared-server-key.ts#L57)).
- **Idle shutdown:**
  - A setting with a 30 min default and choices of 15 min to 24 h, or "Never" ([O `native-chat-idle-stop.ts#L6-L35`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/native-chat/settings/native-chat-idle-stop.ts#L6-L35)).
  - It is swept every 5 min ([O `structured-agent-session-idle-sweep.ts#L15-L16`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/native-chat/agent-session-wire/termination/structured-agent-session-idle-sweep.ts#L15-L16)).
  - A Codex server with no chats stops after 60 s. One that answers nothing for 120 s is treated as hung and retired ([O `codex-shared-server-pool.ts#L40`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/app-server/shared-servers/codex-shared-server-pool.ts#L40), [O `codex-shared-server-hang-watch.ts#L9`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/app-server/shared-servers/codex-shared-server-hang-watch.ts#L9)).
- **Stop:**
  - Contract: "Chat Stop ends the captured child for every provider; default prompt Cancel interrupts its turn" ([O `structured-agent-session-adapter-stop.ts#L1`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/native-chat/agent-session-wire/providers/structured-agent-session-adapter-stop.ts#L1)).
  - Claude: SDK `interrupt()` with a 3 s grace ([O `claude-agent-sdk-control-requests.ts#L277-L279`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/sdk-transport/claude-agent-sdk-control-requests.ts#L277-L279)).
  - Codex: `turn/interrupt {threadId, turnId}` with a 5 s grace ([O `codex-structured-turn-cancellation.ts#L15-L35`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/structured/turns/codex-structured-turn-cancellation.ts#L15-L35)).
  - Then it kills the process ([O `structured-agent-session-stop-wind-down.ts#L31-L52`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/native-chat/agent-session-wire/termination/structured-agent-session-stop-wind-down.ts#L31-L52)).
- **Follow-ups:**
  - Queued by default as cards that send when the turn ends ([O `native-chat-follow-up-behavior.ts#L1-L8`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/native-chat/input/composer/native-chat-follow-up-behavior.ts#L1-L8)).
  - **Steer** injects into the running turn: Codex `turn/steer`, Claude an extra stream-json user message. After a failure the queue pauses until **Resume** ([O docs `native-chat.mdx#L99`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/docs/site/content/docs/agents/native-chat.mdx?plain=1#L99)).

### T3 Code
- **Claude: one CLI per thread** (`supportsMultipleProviderThreadsPerSession: false`, [T `ClaudeAdapterV2.ts#L709-L711`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L709-L711)).
  - Runs via SDK `query()` with `pathToClaudeCodeExecutable` set to the user's binary ([T `ClaudeAdapterV2.ts#L2877-L2879`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L2877-L2879)).
  - The SDK's bundled binaries are removed with pnpm overrides ([T `pnpm-workspace.yaml#L163-L170`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/pnpm-workspace.yaml#L163-L170)).
- **Codex: one shared app-server,** launched as `codex app-server -c thread_unload_delay_secs=0` ([T `codexLaunchArgs.ts#L19-L28`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/codexLaunchArgs.ts#L19-L28), [T `CodexAdapterV2.ts#L370-L371`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts#L370-L371)).
- **Idle shutdown is aggressive:**
  - 2 min idle for runtimes that can resume natively (both Claude and Codex can).
  - 30 min for ones that can't.
  - Pinned runtimes are held 4 h at most ([T `ProviderSessionManager.ts#L97-L103`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/ProviderSessionManager.ts#L97-L103)).
  - Reasoning: a resumable session costs little to restart, so don't keep it around.
- **Stop:**
  - SDK `interrupt()` then close, or `turn/interrupt`, each with a 10 s wait.
  - If that fails: "Agent not responding to Stop" / "It may be short on memory. Force stop kills its processes." with a **Force stop** button ([T `ThreadActivityBanners.tsx#L205-L226`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/chat/ThreadActivityBanners.tsx#L205-L226)).
- **Follow-ups:**
  - Each message picks a mode: `steer_active | restart_active | queue_after_active | start_immediately | defer_start` ([T `packages/contracts/src/orchestrationV2.ts#L4047-L4056`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/packages/contracts/src/orchestrationV2.ts#L4047-L4056)).
  - Claude steers with a user message marked `priority: "next"` ([T `ClaudeAdapterV2.ts#L16266-L16277`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L16266-L16277)).
  - Buttons: "Steer message", "Queue message" ([T `ComposerPrimaryActions.tsx#L403-L413`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/chat/ComposerPrimaryActions.tsx#L403-L413)).

### Herdr
- It does not start agents itself. The user runs `claude` / `codex` in a pane, and Herdr keeps panes alive in a background server ([H `README.md#L31`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/README.md?plain=1#L31)).
- "herdr doesn't wrap or replace them; it owns their terminals" ([H `README.md#L35`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/README.md?plain=1#L35)). **No JSON mode anywhere:** no stream-json or app-server client exists in its source.
- Status (working / blocked / idle) comes from reading the bottom of the pane with per-agent regex rules ([H `src/detect/manifests/claude.toml`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/src/detect/manifests/claude.toml), [H docs `agents.mdx#L62-L66`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/docs/next/website/src/content/docs/agents.mdx?plain=1#L62-L66)).

---

## 3. Saving and resuming a chat after a restart

- **Orca:**
  - Keeps its own SQLite journal (`agent-session-journal.db`, `agent-session-domain.db`) ([O `journal-host-database.ts#L17-L25`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/native-chat/agent-session-journal/database/journal-host-database.ts#L17-L25)).
  - Claude: it uses `resume: id` if the CLI's transcript exists, otherwise `sessionId: id`. Code comment: "--resume fails without a transcript; --session-id collides with an existing one" ([O `claude-structured-launch-resolution.ts#L186`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/structured/launch/claude-structured-launch-resolution.ts#L186)).
  - Codex: `thread/resume {threadId, excludeTurns: true}`, retrying "is closing" / "already has an active writer" ([O `codex-structured-thread-open.ts#L118-L170`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/structured/threads/codex-structured-thread-open.ts#L118-L170)).
  - If resume fails: "{{agent}} couldn't reopen its earlier session, so this chat continues in a new one. {{agent}} doesn't remember the earlier messages." ([O `en-runtime-required.json#L3019-L3020`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/i18n/en-runtime-required.json#L3019-L3020)).
- **T3 Code:**
  - Keeps its own event store ([T `EventStore.ts`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/EventStore.ts)).
  - Claude: T3 picks the session id itself, `sessionId` the first time and `resume` after that ([T `ClaudeAdapterV2.ts#L2774-L2776`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L2774-L2776)). If the session is gone: "Claude Code could not find this conversation to resume. Send the message again to continue in a new Claude session with this thread's history." ([T `#L945-L954`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L945-L954)).
  - Codex: `thread/resume {threadId, excludeTurns: true}` ([T `CodexAdapterV2.ts#L9042-L9069`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts#L9042-L9069)).
  - A turn cut off by a restart is re-sent with "Continue where you left off…", at most 3 times in 5 min. Notice: "T3 Code restarted and resumed this turn" ([T `RestartContinuation.ts#L39-L43`, `#L346-L353`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/RestartContinuation.ts#L39-L43)).
- **Herdr:**
  - A `SessionStart` hook reports the session id to Herdr. After a restart Herdr types `claude --resume <id>` / `codex resume <id>` into the pane ([H docs `session-state.mdx#L73-L115`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/docs/next/website/src/content/docs/session-state.mdx?plain=1#L73-L115)).
  - The hook is installed **into the user's global config**: `~/.claude/settings.json` and `~/.codex/hooks.json`, plus it turns on `[features] hooks = true` in `config.toml` ([H docs `integrations.mdx#L104-L128`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/docs/next/website/src/content/docs/integrations.mdx?plain=1#L104-L128)). Both entries exist on this machine.

---

## 4. Not logged in / login expired (the one to copy)

### 4.1 How they find out

| Signal | Orca | T3 Code |
|---|---|---|
| Claude, before send | Writes an `initialize` control_request to the CLI. Signed out if `account.tokenSource === "none"` and there is no API key source, email or subscription ([O `claude-model-catalog-signed-out.ts#L4-L24`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/model-catalog/claude-model-catalog-signed-out.ts#L4-L24)). It retries once, because a slow Keychain read can falsely say "none" ([O `claude-structured-init-proof.ts#L183-L197`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/structured/startup/claude-structured-init-proof.ts#L183-L197)). | Health check (every 5 min): `claude --version`, then a probe `query()` that sends nothing, then reads `initializationResult().account`. Same `tokenSource === "none"` rule ([T `ClaudeProvider.ts#L212-L225`, `#L481-L531`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/ClaudeProvider.ts#L212-L225)) |
| Codex, before send | `account/read {refreshToken:false}` → `requiresOpenaiAuth && account === null` ([O `codex-model-catalog-probe.ts#L173-L192`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/structured/catalog/codex-model-catalog-probe.ts#L173-L192)) | Same, from a short-lived app-server ([T `CodexProvider.ts#L765-L773`, `#L1155-L1175`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/CodexProvider.ts#L1155-L1175)) |
| Claude, mid-chat | Assistant frame `error: "authentication_failed"`, or a 401 `api_retry` at attempt ≥3. A 403 is *not* treated as signed out ([O `claude-assistant-failures.ts#L14-L111`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/structured/journal/claude-assistant-failures.ts#L69-L92)) | `error === "authentication_failed"` → same signed-out text ([T `ClaudeAdapterV2.ts#L12793-L12797`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L12793-L12797)) |
| Codex, mid-chat | `codexErrorInfo` `unauthorized`, or HTTP 401 ([O `codex-authentication-failure.ts#L12-L36`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/structured/session-lifecycle/codex-authentication-failure.ts#L12-L36)) | No special handling found (UNVERIFIED that none exists) |

Neither app matches error *text* to detect sign-out. Both use the structured fields.

### 4.2 Exactly what they show and do

**Orca** (strings from [O `en-runtime-required.json#L2942-L2949`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/i18n/en-runtime-required.json#L2942-L2949) and [O `native-chat-sign-in-notice.ts`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/components/native-chat/host-access/native-chat-sign-in-notice.ts#L25-L165)):
- Short notice: "**{{agent}} isn't signed in.**"
- Body, Claude: "Claude isn't signed in. Run `claude auth login`, or choose an account in Claude Accounts settings."
- Body, Codex: "Codex isn't signed in. Run `codex login`." (`codex login --device-auth` on a remote host.)
- In the transcript, a message that wasn't sent shows: "Not sent: {{agent}} isn't signed in."
- Button: **Sign in** ("Signing in…" while it runs). Tooltip: "Runs {{command}} in a terminal".
  - It opens a **visible terminal tab** and runs the CLI's own `claude auth login` / `codex login` there ([O `native-chat-terminal-sign-in.ts#L72-L99`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/components/native-chat/host-access/native-chat-terminal-sign-in.ts#L72-L99)).
  - When it's done: "**Signed in. Send again.**" ([O `NativeChatSignInRow.tsx#L52-L53`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/components/native-chat/host-access/NativeChatSignInRow.tsx#L52-L53)).
- **Send is not disabled.** Docs: "Codex, Pi, and OMP say when they are signed out before you send, without disabling **Send**" ([O docs `native-chat.mdx#L117`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/docs/site/content/docs/agents/native-chat.mdx?plain=1#L117)).
- Orca never calls app-server `account/login/start`. Its separate "Accounts" feature (several logins) runs a hidden `claude auth login --claudeai` / `codex login` in a separate config folder ([O `claude-login-session.ts`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude-accounts/sign-in/claude-login-session.ts#L72), [O `codex-login-session.ts`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex-accounts/login/codex-login-session.ts#L167-L171)).
- The login commands live in one table ([O `agent-session-setup-commands.ts#L14-L28`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/agent-session/lifecycle/launch/agent-session-setup-commands.ts#L14-L28)).

**T3 Code:**
- Server message, Claude: "Claude Code is not signed in. Sign in to Claude Code in this provider's settings, or run `claude auth login`, then try again." ([T `ClaudeProvider.ts#L857`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/ClaudeProvider.ts#L838-L859))
- Server message, Codex: "Codex CLI is not signed in. Sign in from Codex's provider settings, or run `codex login`." ([T `CodexProvider.ts#L1172-L1173`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/CodexProvider.ts#L1172-L1173))
- Chat banner: "**{provider} is not signed in on {computer}**" / "Sign in to use it here." with a **Set up {provider}** button. If in-app setup isn't possible: "{provider} is unauthenticated" with **Open provider setup** and **Refresh** buttons, and "Sign in via the CLI to authenticate again." ([T `ProviderStatusBanner.tsx#L140-L301`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/chat/ProviderStatusBanner.tsx#L196-L238))
- **In-app sign-in:**
  - Claude runs the real `claude auth login --claudeai|--console|--sso`. It points `BROWSER` at a helper script to grab the sign-in URL and shows it in T3's own UI. Remotely, the user pastes the claude.ai code and T3 feeds it to the CLI's stdin. It confirms with `claude auth status --json` ([T `ClaudeAuth.ts#L29-L303`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/ClaudeAuth.ts#L146-L203)).
  - Codex calls app-server `account/login/start {type:"chatgpt"}` and shows `authUrl`, or `chatgptDeviceCode` and shows the code. It waits for `account/login/completed` ([T `CodexCliAuth.ts#L110-L160`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/CodexCliAuth.ts#L110-L160)).
  - UI strings: "Sign in to {agent}", "Paste the code", "Checking your sign-in…". There is a fallback, "Other ways to sign in" → "Use a terminal" → **Open terminal** ([T `WelcomeAgentSetup.tsx#L1005-L1409`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/onboarding/WelcomeAgentSetup.tsx#L1005-L1017)).
- No block on Send for Claude or Codex ([T `ChatView.logic.ts#L607-L621`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/ChatView.logic.ts#L607-L621)).

**Herdr:** nothing. The user sees the CLI's own "Please run /login" in the pane. None of its screen rules look for login ([H `claude.toml`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/src/detect/manifests/claude.toml), [H `codex.toml`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/src/detect/manifests/codex.toml)).

### 4.3 Fit with Anthropic's rule
- Anthropic: "does not permit third-party developers to offer Claude.ai login into their own applications … sign-in to a Claude account must complete through Anthropic's own flow" ([legal page](https://code.claude.com/docs/en/legal-and-compliance), quoted in the prior note §3.1).
- Orca's terminal button runs Anthropic's own CLI, visibly. That is the closest to "the user ran the command themselves".
- T3's Claude flow also uses the CLI. But it pulls the sign-in URL into its own "Sign in to Claude" screen and pipes the pasted code through itself. That looks a lot more like "offering Claude.ai login", so **don't copy it**.
- Pod_Convo has already decided: no login button of its own.

---

## 5. Context fullness and auto-compaction

- **Orca:**
  - A ring in the composer: "Context {{used}} of {{window}} tokens, {{percent}}% used". It turns red at ≥90%, and the popover says "Estimated from the last response." ([O `NativeChatContextUsageRing.tsx#L104-L112`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/components/native-chat/usage/NativeChatContextUsageRing.tsx#L104-L112), [O `native-chat-context-usage-summary.ts#L16-L36`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/native-chat/native-chat-context-usage-summary.ts#L16-L36)).
  - Claude numbers come from SDK `getContextUsage()`, falling back to `result.modelUsage[*].contextWindow` ([O `claude-context-usage.ts#L86-L170`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/context-usage/claude-context-usage.ts#L86-L121)).
  - Codex numbers come from `thread/tokenUsage/updated`: `last.totalTokens` / `modelContextWindow` ([O `codex-context-usage.ts#L25-L52`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/codex/structured/journal/codex-context-usage.ts#L25-L52)).
  - Compaction shows "Compacting context…", then a divider: "Context compacted · {{before}} → {{after}} tokens" ([O `native-chat-notice.ts#L35-L36`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/native-chat/transcript/notices/native-chat-notice.ts#L35-L36)).
  - "Idle compaction" (≥200k tokens, before the 1 h prompt cache expires) ([O `structured-agent-session-idle-compaction.ts#L1-L37`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/native-chat/agent-session-wire/recovery/structured-agent-session-idle-compaction.ts#L1-L37)).
- **T3 Code:**
  - "Context: {used}% used", "{used} of {max} tokens" ([T `ThreadDetailsUsage.tsx#L204-L230`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/chat/ThreadDetailsUsage.tsx#L204-L230)), and "Compacts automatically at about {tokens} tokens." ([T `compaction.logic.ts#L47-L50`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/web/src/components/chat/compaction.logic.ts#L47-L50)).
  - It estimates Claude's auto-compact point as window − 33,000 ([T `ClaudeAdapterV2.ts#L299-L314`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts#L299-L314)).
  - Timeline: "Compacting context", "Context compacted {before} → {after} tokens", "Context compaction failed".
- **Herdr:** none.

**For Pod_Convo:** a Transcript can be very long and sits in the system prompt, which compaction never shrinks. So the *starting* fullness is what matters most. Show it from the first `result`/`modelUsage`, and warn before the first message if the Transcript alone is close to the window.

---

## 6. Errors and version churn

| Case | Orca | T3 Code |
|---|---|---|
| CLI missing | "{{agent}} wasn't found on the computer running this chat. Install it, or check its Command in Settings → Agents." + **Install** ([O `#L2944`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/i18n/en-runtime-required.json#L2944)) | "Claude Agent CLI (`claude`) was not found on PATH." ([T `ClaudeProvider.ts#L735`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/ClaudeProvider.ts#L735)); Codex: "…Installing ChatGPT or Codex desktop may not add codex to PATH." ([T `CodexProvider.ts#L1271-L1273`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/CodexProvider.ts#L1271-L1273)) |
| Too old | "Your {{agent}} CLI on {{host}} is {{installedVersion}}. Chats need {{minimumVersion}} or newer." + **Update**. Hard check only for Codex (min `0.136.0`, [O `codex-cli-installation.ts#L3-L22`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/shared/agent-launch/startup/codex-cli-installation.ts#L3-L22)) | "{name} {version} does not work with this T3 Code release. Update {name} to {target}, then retry." ([T `compatibility.ts#L13-L22`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/packages/provider-core/src/server/compatibility.ts#L13-L22)) |
| Usage cap | Claude `rate_limit_event` / `usage_limit_reached`; Codex `usageLimitExceeded` + `account/rateLimits/updated`. "{{agent}} hit its usage limit." "It resets at {{when}}." Auto-continue after reset, on by default ([O `claude-usage-limits.ts`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/structured/journal/claude-usage-limits.ts#L32-L63), [O `#L3031-L3034`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/i18n/en-runtime-required.json#L3031-L3034)) | "Claude usage limit reached. This turn is paused until the {window} limit resets in {wait}." Banner "Usage limit reached / Resumes {time}". Auto "Continue where you left off." after reset ([T `UsageLimitRecoveryWorker.ts#L64-L78`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/UsageLimitRecoveryWorker.ts#L64-L78)) |
| Retrying | "{{agent}} is rate-limited and retrying." / "…hit a temporary problem and is retrying." | n/a |
| Crash mid-answer | "{{agent}} stopped while this response was in progress. You can continue in this conversation." + **Continue** / **Retry** ([O `#L2996`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/renderer/src/i18n/en-runtime-required.json#L2996)) | Hung app-server is retired and the next turn starts fresh. "The agent runtime exited and stopped background work" ([T `ProviderSessionManager.ts#L1549-L1558`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/orchestration-v2/ProviderSessionManager.ts#L1549-L1558)) |
| Slow start | "{{agent}} took too long to start (no response to {{method}} after {{seconds}}s)." Codex `initialize` 30 s | Codex `initialize` 30 s; Claude boot 5 min |

**Version and capability detection:**
- **Orca:**
  - Pins SDK `0.3.330` ([O `package.json#L246`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/package.json#L246)).
  - Claude: per-feature version floors from `claude --version` (5 s) ([O `claude-hook-event-versions.ts#L30-L50`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/cli-capabilities/claude-hook-event-versions.ts#L30-L50)), plus "unknown option" probes on stderr ([O `claude-cli-flag-support.ts#L54-L70`](https://github.com/stablyai/orca/blob/196f2196c5e638197090de3a0a8baffca101a371/src/main/claude/cli-capabilities/claude-cli-flag-support.ts#L54-L70)), plus `capabilities[]` from the init reply (e.g. `interrupt_cancel_queued_v1`).
  - Codex: `initialize` with `experimentalApi: true`, and re-probes missing RPCs every 30 min.
- **T3 Code:**
  - A `model-manifest.json` with a compatibility table that is refreshed from GitHub `main` at runtime ([T `ModelManifest.ts#L28-L29`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/ModelManifest.ts#L28-L29)):
    - Codex: supported ≥0.156.0, unsupported 0.149–0.155, broken <0.149, recommended ≥0.159.0.
    - Claude: supported ≥2.1.280, "graceful" 2.1.111–2.1.279, unsupported <2.1.111, recommended ≥2.1.301 ([T `model-manifest.json`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/model-manifest.json)).
  - Codex install check: `--version` must match `^codex-cli (\d+\.\d+\.\d+)$`, and `app-server --help` must work ([T `CodexInstallation.ts#L513-L516`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/apps/server/src/provider/CodexInstallation.ts#L513-L516)).
  - The runtime Codex version is read from `initialize.userAgent`.
  - Codex protocol types are generated from openai/codex at a pinned commit ([T `packages/effect-codex-app-server/scripts/generate.ts#L15-L19`](https://github.com/pingdotgg/t3code/blob/212236267201d2d3398c97991ebd7bb5933b4b1e/packages/effect-codex-app-server/scripts/generate.ts#L15-L19)).
- **Herdr:**
  - Screen rules are versioned TOML files. Valid updates download from `herdr.dev/agent-detection/index.toml` and apply with no restart and no new release ([H `src/detect/manifest_update.rs#L15-L17`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/src/detect/manifest_update.rs#L15-L17), [H docs `agents.mdx#L84-L98`](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/docs/next/website/src/content/docs/agents.mdx?plain=1#L84-L98)).
  - A local override file always wins. `herdr agent explain` shows which rule fired.

---

## 7. What the CLIs themselves say when logged out (local probes)

Run on this machine with an empty `CLAUDE_CONFIG_DIR` / `CODEX_HOME` in the scratchpad, with API-key variables removed. The real logins were not touched.

- `claude auth status` (JSON, exit code **1**): `{"loggedIn": false, "authMethod": "none", "apiProvider": "firstParty", …, "loginExpiresAt": null}`. Note there is a `loginExpiresAt` field.
- `claude auth status --text` (exit 1): `Not logged in. Run claude auth login to authenticate.`
- `claude -p --input-format stream-json --output-format stream-json --verbose --tools ""`, sending `hi`:
  - `system/init` arrives normally.
  - Then a synthetic assistant message, `model: "<synthetic>"`, with `error: "authentication_failed"`, `is_api_error_message: true`, text **`Not logged in · Please run /login`**.
  - Then `result` with `is_error: true` and `terminal_reason: "api_error"`, but `subtype: "success"`. **So don't trust `subtype`; check `is_error` / `error`.** About 30 ms, no network call.
- `codex login status` (exit 1): `Not logged in`.
- `codex app-server`:
  - `account/read {refreshToken:false}` returns `{"account": null, "requiresOpenaiAuth": true}`.
  - `thread/start` and `turn/start` are **accepted anyway**. Then come about 10 `error` notifications, "Reconnecting... n/5", with `codexErrorInfo.responseStreamDisconnected.httpStatusCode: 401` (WebSocket, then an HTTPS fallback).
  - About 15 s later: a final `error` with `httpConnectionFailed {httpStatusCode: 401}`, `willRetry: false`, and `turn/completed` with `status: "failed"`.
  - **So check `account/read` before the first turn; otherwise the user waits ~15 s for a 401.**

---

## 8. Best of each for Pod_Convo

1. **Sign-in check before the first message (Orca + T3).**
   - Claude: read the `initialize` / `system/init` account info, or run `claude auth status` (exit 1 = logged out), when a Chat opens. Retry once if it says "none" (Orca's slow-Keychain lesson).
   - Codex: `account/read {refreshToken:false}` right after `initialize`. Never start a turn while `account === null && requiresOpenaiAuth`.
2. **Sign-in check mid-chat (Orca).** Map Claude `error: "authentication_failed"` and Codex 401 / `unauthorized` to the same "not signed in" state. Use the structured fields, not error text. Treat 403 as a different error.
3. **Not-logged-in UX: copy Orca's words, keep Pod_Convo's "no login button" rule.**
   - Banner: "**Claude isn't signed in.** Run `claude auth login` in Terminal, then come back." With buttons **Copy command** and **Check again**. Codex: "**Codex isn't signed in.** Run `codex login` in Terminal…".
   - On success: "Signed in. Send again." (Orca).
   - Don't block typing. Keep the unsent message ("Not sent: Claude isn't signed in.").
   - Optional, decide later: an **Open Terminal** button that opens macOS Terminal running the same command, which is Orca's pattern. Don't use T3's in-app URL-capture flow or app-server `account/login/start`. Both put Pod_Convo in the middle of the login.
4. **Health check on a timer (T3).** Re-run the cheap status checks when the app gains focus or every few minutes, so an expired login shows up before the user types.
5. **Process life (T3's numbers, Orca's shape).**
   - One `claude` per open Chat. Stop it after a short idle (T3 uses 2 min, since `--resume` makes restarts cheap). Restart with `--resume <id>` on the next message.
   - For Codex, one shared `codex app-server` is fine. Stop it ~60 s after the last Chat closes (Orca).
6. **Stop = interrupt, then kill (both).** SDK/control `interrupt` or `turn/interrupt`, wait 3–10 s, then kill. If it won't die, show "Not responding to Stop" with **Force stop** (T3).
7. **Follow-ups: queue by default (Orca).** For a Transcript chat, steering isn't needed in v1.
8. **Resume (Orca's guard).**
   - Store the session id per Chat. Use `--session-id <uuid>` the first time and `--resume <uuid>` after.
   - If resume fails, say so plainly: "Couldn't reopen the earlier session, so this chat continues in a new one." Keep Pod_Convo's own copy of messages so the UI never depends on the CLI's files.
9. **Errors (Orca's wording):**
   - Missing CLI: "Claude wasn't found on this Mac."
   - Too old: "Your Claude CLI is X. Chats need Y or newer."
   - Usage cap: "Claude hit its usage limit. It resets at {time}." With no auto-continue for v1.
   - Crash: "Claude stopped while this answer was in progress." + **Retry**.
10. **Context meter (both).** Show "Context N% used" from `modelUsage[*].contextWindow` / `thread/tokenUsage/updated`, red at ≥90%. Show a "Compacting…" line on `status: compacting` / `compact_boundary` / `contextCompaction`.
11. **Version policy (T3).** Keep a small `supported / unsupported` range table per CLI, checked with `--version` at startup. Feature-detect from `system/init` `capabilities` and the Codex `initialize.userAgent` (Orca). Herdr's idea of updating rules without a new release is overkill for v1.
12. **Clean room: Herdr's warning.** On this machine `~/.claude/settings.json` has a Herdr `SessionStart` hook and `~/.codex/hooks.json` has one too. Without the clean room, every Pod_Convo Chat would fire them. Confirm the clean-room flags drop user hooks for both CLIs.

---

## 9. Verified vs unverified

- **Verified from source (Appendix A commits):** everything cited with a link above. The key login strings and commands were re-checked by hand against the files: Orca `en-runtime-required.json#L2942-L2949`, `agent-session-setup-commands.ts#L14-L28`; T3 `ClaudeProvider.ts#L857`, `CodexProvider.ts#L1172-L1173`, `ProviderStatusBanner.tsx`, `ProviderSessionManager.ts#L97-L103`, `ClaudeAuth.ts#L29-L48`, `model-manifest.json`.
- **Verified by local probe:** §7 (Claude Code 2.1.333, codex-cli 0.172.0).
- **Unverified:**
  - Whether T3 has any Codex mid-turn expired-login handling.
  - T3's general crash-mid-answer UI.
  - Whether Orca enforces a hard Claude minimum version on every path.
  - Whether the installed Orca.app (1.4.30x) matches the source commit exactly.
  - Herdr docs quoted are from `docs/next` (unreleased) at the commit, while the installed herdr is 0.8.2.

---

## Appendix A: sources

| Repo | Commit (shallow clone, 2026-12-10) | Licence |
|---|---|---|
| [stablyai/orca](https://github.com/stablyai/orca) | `196f2196c5e638197090de3a0a8baffca101a371` | MIT |
| [pingdotgg/t3code](https://github.com/pingdotgg/t3code) | `212236267201d2d3398c97991ebd7bb5933b4b1e` | MIT |
| [herdrdev/herdr](https://github.com/herdrdev/herdr) | `fc0f99a5c54e40e60270c4f91c20ebaef03bb924` | Apache-2.0 |

Local tools: Claude Code 2.1.333, codex-cli 0.172.0, herdr 0.8.2.
