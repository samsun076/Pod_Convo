# How ADEs put a chat panel on top of your own Claude Code / Codex login

**Date:** 2026-12-09
**Question:** How do existing ADEs (agentic development environments) embed a chat UI backed by the user's *own* Claude Code or Codex subscription, technically and legally? What is the simplest compliant way for Pod_Convo, a local, open-source web app, to do the same?
**Method:** Primary sources only: official docs, first-party terms, and source code cloned at the commits listed in [Appendix A](#appendix-a-source-snapshots). Where something is closed-source, it is marked **UNVERIFIED**.

---

## TL;DR

1. **Every ADE that has a chat UI does the same thing:** it starts the official `claude` (or `codex`) program as a hidden child process and exchanges JSON messages with it. It doesn't scrape a terminal. Orca's chat panel (the one this research is running inside) launches `claude --input-format stream-json --output-format stream-json ...` through Anthropic's own Agent SDK. For Codex it launches `codex app-server`.
2. **The app never handles the login.** The user signs in once with Anthropic's or OpenAI's own tool (`claude` → `/login`, or `codex login`). The child process picks up that stored login, so the usage counts against the user's own subscription.
3. **Legally, this works but is a grey zone.** Anthropic's legal page says the restrictions don't prevent "an end user from signing in to the unmodified Claude Code binary with their own Claude subscription". The same page, the Agent SDK docs, and the support article all say third-party developers (open-source projects included) "should" or are "preferred" to use API keys, and that Anthropic won't let you "offer claude.ai login" in your product. OpenAI says local and open-source apps that use Codex app-server auth "can continue using it", but recommends its new **Sign in with ChatGPT** (preview) instead.
4. **Recommendation for Pod_Convo:**
   - A small local server (bound to 127.0.0.1) runs the user's installed `claude` in headless stream-json mode with read-only tools, inside a folder that holds the episode transcript.
   - The server streams events to the browser over SSE or WebSocket.
   - Codex is a second backend (`codex app-server`, or `codex exec --json` to start with).
   - An API key or local model is the always-safe fallback.
5. **Biggest risks:** Anthropic's policy wording on SDK/subscription use is ambiguous and can be enforced without notice. An `ANTHROPIC_API_KEY` sitting in the user's shell silently switches billing to the API. A podcast transcript is untrusted text, so prompt injection is possible if the agent has tools.

---

## 1. Mechanisms

### 1.1 Raw TUI in a PTY (terminal pane)

**How it works:** The app spawns `claude` or `codex` inside a pseudo-terminal (node-pty in Electron, portable-pty in Rust) and renders it with a terminal emulator such as xterm.js. The user sees the real CLI. There is no structured chat: the app only gets bytes and ANSI escape codes.
**Auth:** whatever the CLI already has. It's literally the user running the CLI.
**Who (verified from source):**
- **Herdr**, a terminal multiplexer with no chat panel. Panes spawn through `portable_pty` ([herdr `src/pane.rs` L2798](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/src/pane.rs#L2798)). The README says: "herdr doesn't wrap or replace them; it owns their terminals" ([README L35](https://github.com/herdrdev/herdr/blob/fc0f99a5c54e40e60270c4f91c20ebaef03bb924/README.md?plain=1#L35)).
- **Orca terminal mode** depends on `node-pty` ([orca `package.json` L248](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/package.json#L248)). Its docs describe "terminal-backed Chat UI", a transcript view over an agent running in a terminal ([native-chat.mdx L10-12](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/docs/site/content/docs/agents/native-chat.mdx?plain=1#L10-L12)).

**For Pod_Convo:** this is the wrong fit. You'd get a terminal in a web page, not a "native" chat.

### 1.2 `claude -p` headless with stream-json (the core mechanism)

**How it works (verified from [official docs](https://code.claude.com/docs/en/headless)):**
- `-p` / `--print` runs non-interactively.
- `--output-format stream-json` emits newline-delimited JSON events. Adding `--verbose --include-partial-messages` streams tokens: "Use `--output-format stream-json` with `--verbose` and `--include-partial-messages` to receive tokens as they're generated. Each line is a JSON object representing an event."
- `--input-format stream-json` keeps one process alive and reads user messages as JSON on stdin. It also enables a control protocol for interrupts and permission prompts. Combine it with `--permission-prompt-tool stdio` so tool approvals come back to your app.
- Sessions: "Use `--continue` to continue the most recent conversation, or `--resume` with a session ID to continue a specific conversation."
- The first event is `system/init`, with model, tools, MCP servers and plugins.

**Auth (verified from [authentication docs](https://code.claude.com/docs/en/authentication)):**
- The CLI uses its normal credential order. Subscription OAuth from `/login` is #7: "This is the default for Claude Pro, Max, Ultra, Team, and Enterprise users."
- **Trap:** `ANTHROPIC_API_KEY` is #3, and "In non-interactive mode (`-p`), the key is always used when present." The interactive TUI asks first; `-p` doesn't.
- **Trap:** `--bare` "never reads OAuth credentials or the system keychain", so bare mode can't use a subscription ([headless docs](https://code.claude.com/docs/en/headless#start-faster-with-bare-mode)).
- Credentials live in the macOS Keychain, or `~/.claude/.credentials.json` on Linux and Windows ([auth docs, Credential management](https://code.claude.com/docs/en/authentication#credential-management)).

**Who (verified from source):**
- **Orca** structured chat. Live process on this machine (Orca 1.4.300; home path shortened to `~`):
  ```
  orca-provider-exec ... -- ~/.local/bin/claude --output-format stream-json --verbose --input-format stream-json
    --permission-prompt-tool=stdio --setting-sources=user,project,local --include-partial-messages
    --add-dir=... --plugin-dir=/Applications/Orca.app/Contents/Resources/native-chat-visuals
    --session-id=<uuid> --replay-user-messages --dangerously-skip-permissions ...
  ```
  The environment includes `CLAUDE_CODE_ENTRYPOINT=orca` and `CLAUDE_AGENT_SDK_VERSION=0.3.330`, and has no `ANTHROPIC_API_KEY`. `claude auth status --text` reports "Login method: Claude Max account". So the chat runs on the user's subscription. (Observed with `ps` and `env` in this session; see §1.3 for how Orca builds that command.)
- **Sculptor** (Imbue) runs `exec <claude> --dangerously-skip-permissions --permission-prompt-tool stdio --output-format=stream-json --verbose --input-format stream-json --include-hook-events`. A source comment says: "Uses --input-format stream-json to enable the stdin control protocol (for graceful interrupts)" ([`process_manager_utils.py` L94-100](https://github.com/imbue-ai/sculptor/blob/363de3a829772dc3ff4d691b19d04efb7fc23c72/sculptor/sculptor/agents/default/claude_code_sdk/process_manager_utils.py#L94-L100)).
- **opcode (formerly Claudia)** runs `claude -p <prompt> --model <m> --output-format stream-json --verbose --dangerously-skip-permissions`: one process per prompt, with continue/resume variants ([`commands/claude.rs` L1239-1248](https://github.com/winfunc/opcode/blob/c24004d3bbc910bd30b49d402daec254dac26ab2/src-tauri/src/commands/claude.rs#L1239-L1248)). `getAsterisk/claudia` now redirects to `winfunc/opcode` (AGPL-3.0).
- **Crystal (now Nimbalyst)** builds `['--verbose', '--output-format', 'stream-json']` ([`claudeCodeManager.ts` L72](https://github.com/stravu/crystal/blob/1e18e0bc981225f75b5226f82a300fa741970c6f/main/src/services/panels/claude/claudeCodeManager.ts#L72)), runs it under node-pty ([`AbstractCliManager.ts` L582](https://github.com/stravu/crystal/blob/1e18e0bc981225f75b5226f82a300fa741970c6f/main/src/services/panels/cli/AbstractCliManager.ts#L582)), and routes approvals through an MCP tool via `--permission-prompt-tool` ([L147](https://github.com/stravu/crystal/blob/1e18e0bc981225f75b5226f82a300fa741970c6f/main/src/services/panels/claude/claudeCodeManager.ts#L147)). The README says Crystal "has been deprecated and replaced by Nimbalyst".

### 1.3 Claude Agent SDK (TypeScript / Python)

**What it is (verified from [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)):** "A library that runs the Claude Code binary, with Claude Code's capabilities, such as built-in tools, permissions, sessions, and hooks."

**It spawns the CLI under the hood (verified):**
- The docs say: "The SDK bundles a native Claude Code binary for your platform as an optional dependency such as `@anthropic-ai/claude-agent-sdk-darwin-arm64`" ([TS reference](https://code.claude.com/docs/en/agent-sdk/typescript)).
- `pathToClaudeCodeExecutable` overrides which binary it runs, and `spawnClaudeCodeProcess` overrides how it is spawned.
- In the shipped SDK bundle (`@anthropic-ai/claude-agent-sdk` 0.3.330 inside Orca.app, `sdk.mjs`), the spawn args literally contain `["--output-format","stream-json","--verbose","--input-format","stream-json"]`. **The SDK is a typed wrapper around §1.2.**

**Auth (verified):**
- The SDK runs the CLI, so it uses the same credential order. The auth docs say `apiKeyHelper`, `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` "apply to the CLI and the surfaces that wrap it, including the VS Code extension, the Agent SDK, and GitHub Actions."
- The same page lists "Terminal, VS Code extension, and Agent SDK logins" as paths that verify `forceLoginOrgUUID` "for claude.ai account logins". That implies an SDK session *can* run on a claude.ai login.
- Empirically, this very session was started by Orca through the SDK and runs on a Max subscription (see §1.2).
- **Policy, though, says otherwise:** the SDK [quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart) and overview both say "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK. Use the API key authentication methods described in the Quickstart instead." See §3.

**Who: Orca (verified from source).**
- It depends on `"@anthropic-ai/claude-agent-sdk": "0.3.330"` ([`package.json` L243](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/package.json#L243)).
- It calls `query({ prompt: inbox.messages, options: { ..., pathToClaudeCodeExecutable, spawnClaudeCodeProcess, canUseTool, ... } })` ([`claude-stream-json-connection.ts` L102-130](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/claude/claude-stream-json-connection.ts#L102-L130)).
- It points the SDK at the user's own CLI. Source comment: "Orca's resolved user CLI; the SDK falls back to a bundled binary that is not installed" ([L46](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/claude/claude-stream-json-connection.ts#L46)).
- It reserves the transport flags (`print`, `input-format`, `output-format`, `resume`, `session-id`, `permission-prompt-tool`, ...) for itself ([`claude-structured-launch-args.ts` L3-33](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/claude/structured/launch/claude-structured-launch-args.ts#L3-L33)).
- It tags the process honestly with `CLAUDE_CODE_ENTRYPOINT=orca` ([`claude-chat-entrypoint.ts` L3-15](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/shared/agent-launch/startup/claude-chat-entrypoint.ts#L3-L15)).
- It **removes `ANTHROPIC_API_KEY` from the child's environment** if the user rejected that key in the TUI. Source comment: "Non-interactive Claude bills even rejected API keys; omit them to match the TUI's login" ([`claude-rejected-api-key.ts` L4-27](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/claude/configuration/claude-rejected-api-key.ts#L4-L27)).

### 1.4 ACP (Agent Client Protocol)

**Spec (verified from [spec repo](https://github.com/agentclientprotocol/agent-client-protocol)):**
- JSON-RPC 2.0. "Local agents run as sub-processes of the code editor, communicating via JSON-RPC over stdio" ([`introduction.mdx` L28](https://github.com/agentclientprotocol/agent-client-protocol/blob/3d12a9dcf004e2669d89d3420c9ff0f863c37561/docs/get-started/introduction.mdx?plain=1#L28)).
- Auth is negotiated in `initialize`: "Agents advertise available authentication methods in `authMethods`." Methods include a "Terminal authentication" flow where the client launches the agent's own login program ([`authentication.mdx` L6-40](https://github.com/agentclientprotocol/agent-client-protocol/blob/3d12a9dcf004e2669d89d3420c9ff0f863c37561/docs/protocol/v1/authentication.mdx?plain=1#L6-L40)).

**Claude adapter.** `zed-industries/claude-code-acp` has moved to [`agentclientprotocol/claude-agent-acp`](https://github.com/agentclientprotocol/claude-agent-acp) (v0.116.0). Verified from source:
- It is built on the Agent SDK (`@anthropic-ai/claude-agent-sdk` 0.3.337, `package.json` L72). Standalone releases ship "`claude-agent-acp`, and the Claude CLI (`claude`) it runs", and `CLAUDE_CODE_EXECUTABLE` swaps in your own CLI (README, "Standalone executables").
- Auth methods advertised ([`src/auth-methods.ts` L47-81](https://github.com/agentclientprotocol/claude-agent-acp/blob/06f79a8516c2b17ed8c4c4036a317e2c4ede920c/src/auth-methods.ts#L47-L81)):
  - "Claude Subscription" runs `claude --cli auth login --claudeai`.
  - "Anthropic Console (API usage billing)" runs `auth login --console`.
  - On remote or SSH it runs `claude /login`.
  - So the login always completes through Anthropic's own CLI flow.
- The ACP registry entry `claude-acp` lists authors `["Anthropic", "Zed Industries", "JetBrains"]` with `"license": "proprietary"` (registry repo `claude-acp/agent.json`). Note that the GitHub repo itself reports Apache-2.0; the registry says proprietary.

**Codex adapter.** [`agentclientprotocol/codex-acp`](https://github.com/agentclientprotocol/codex-acp) v2.13.0 (the older `zed-industries/codex-acp` is archived). Verified from source:
- "It starts the Codex App Server, translates ACP requests into Codex operations" (README). It spawns `["app-server"]` ([`src/CodexJsonRpcConnection.ts` L37](https://github.com/agentclientprotocol/codex-acp/blob/0c4a5880b400d73396b1b821625418537940350a/src/CodexJsonRpcConnection.ts#L37)).
- ChatGPT login goes through app-server's `account/login/start {type:"chatgpt"}` and then opens the returned `authUrl` ([`src/CodexAcpClient.ts` L324-335](https://github.com/agentclientprotocol/codex-acp/blob/0c4a5880b400d73396b1b821625418537940350a/src/CodexAcpClient.ts#L324-L335)). It also supports API keys via `CODEX_API_KEY` / `OPENAI_API_KEY`.

**Who:**
- **Zed** (docs only; Zed source not inspected). [Zed external agents docs](https://zed.dev/docs/ai/external-agents) say:
  - Install Claude Agent / Codex "from the ACP Registry".
  - "Claude Agent owns its own authentication and billing. … run `/login`, and authenticate with an API key or with Claude Code where supported."
  - "Codex may support ChatGPT login, Codex API keys, OpenAI API keys, or Codex-native configuration depending on the installed version and environment."
- **Orca** uses ACP for many *other* agents (`src/main/acp/`), but not for Claude or Codex. Those two use the SDK and app-server directly.

### 1.5 Codex programmatic interfaces

Installed CLI checked: `codex-cli 0.172.0`.

| Interface | How it works | Auth | Source |
|---|---|---|---|
| `codex exec --json` | One-shot run that streams JSONL events: "`thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, and `error`". Continue a session with `codex exec resume <SESSION_ID>`. | "`codex exec` reuses saved CLI authentication by default." `CODEX_API_KEY` is used for automation. | [Non-interactive docs](https://learn.chatgpt.com/docs/non-interactive-mode) |
| `codex app-server` | Long-lived JSON-RPC 2.0 over stdio (JSONL). The client sends `initialize`, then `thread/start` / `thread/resume`, then `turn/start`, and streams `item/*` and `turn/completed`. "Codex app-server is the interface Codex uses to power rich clients (for example, the Codex VS Code extension)." | `account/login/start` with `apiKey`, `chatgpt`, or `chatgptDeviceCode`. There is also an experimental `chatgptAuthTokens` type "intended for host apps that already own the user's ChatGPT auth lifecycle". | [App Server docs](https://learn.chatgpt.com/docs/app-server) (the source is in `openai/codex/codex-rs/app-server`) |
| Codex TypeScript SDK | Spawns `codex exec --experimental-json` and sets `CODEX_API_KEY` if you pass `apiKey`. | Same as `exec`. | [`sdk/typescript/src/exec.ts` L95, L196-203](https://github.com/openai/codex/blob/e8bc202b80b2866430bbbc45fae4bceafd507b9f/sdk/typescript/src/exec.ts#L95) |
| `codex mcp-server` | **Not present in 0.172.0**: `codex mcp-server --help` falls through to the generic CLI help, and `codex mcp` only manages *external* MCP servers. | n/a | Local check |

The App Server docs add: "If you are automating jobs or running Codex in CI, use the Codex SDK instead." They also say "Use [app-server] when you want a deep integration inside your own product: authentication, conversation history, approvals, and streamed agent events."

Where Codex stores credentials: "caches login details locally in a plaintext file at `~/.codex/auth.json` or in your OS-specific credential store", and "Treat `~/.codex/auth.json` like a password" ([Auth docs](https://learn.chatgpt.com/docs/auth)).

**Sign in with ChatGPT, open-source path (new; preview).** This is a sanctioned way for an open-source app to spend the user's ChatGPT plan, and it doesn't need the Codex binary. From the [overview](https://developers.openai.com/siwc/token-sharing-open-source):
- "your open-source app can request permission to use the user's ChatGPT plan for eligible Responses API requests."
- "These docs explain ChatGPT plan usage for open-source and locally hosted apps."
- Registration uses `client_id=dynamic_agent_client` and an HTTP loopback callback on `127.0.0.1`. "This direct flow needs neither a client secret nor a partner API key" ([sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in)).
- The token can be passed to `codex app-server` as a custom Responses provider ([codex-app-server page](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server)).
- Preview limits ([preview-limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)): `store:false`, `stream:true`, no hosted tools or file search, and you send the full history in `input`.
- Note: the separate *commercial* client-ID path "is currently offered to a select group of commercial partners" (waitlist, [request-client-id](https://developers.openai.com/siwc/request-client-id)).

**Who:**
- **Orca** runs Codex structured chat on `codex app-server` (`args: [..., 'app-server']`, [`codex-structured-launch-resolution.ts` L231](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/codex/structured/launch/codex-structured-launch-resolution.ts#L231)) and calls `thread/start` ([`codex-structured-thread-open.ts` L121](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/src/main/codex/structured/threads/codex-structured-thread-open.ts#L121)).
- **Crystal** uses `['exec', '--json']` ([`codexManager.ts` L221](https://github.com/stravu/crystal/blob/1e18e0bc981225f75b5226f82a300fa741970c6f/main/src/services/panels/codex/codexManager.ts#L221)).
- **codex-acp, and Zed through it**, uses app-server.

---

## 2. Which ADE does what

| ADE | Open source? | Claude mechanism | Codex mechanism | Works on user's subscription? | Evidence |
|---|---|---|---|---|---|
| **Orca** (stablyai/orca, MIT) | Yes | Agent SDK `query()` → user's `claude` with `--input-format/--output-format stream-json`, `--permission-prompt-tool=stdio`. Raw-PTY terminal mode also available. | `codex app-server` (JSON-RPC stdio) | **Yes.** Verified live: a Max login, no API key in the environment. | §1.2, §1.3, §1.5 |
| **Herdr** (Apache-2.0) | Yes | Raw PTY only; no chat panel | Raw PTY | Yes (it's just the CLI) | `src/pane.rs` L2798, README L35 |
| **Zed** | Yes (adapter verified; Zed itself not inspected) | ACP → `claude-agent-acp` → Agent SDK → `claude` | ACP → `codex-acp` → `codex app-server` | Subscription login offered by the adapter via `claude auth login --claudeai`. Zed docs hedge: "with Claude Code where supported". | §1.4 |
| **Sculptor** (Imbue, MIT) | Yes | Direct `claude` stream-json in/out plus `--permission-prompt-tool stdio`. Sign-in runs `claude auth login` as a subprocess ([`dependency_management_service.py` L745](https://github.com/imbue-ai/sculptor/blob/363de3a829772dc3ff4d691b19d04efb7fc23c72/sculptor/sculptor/services/dependency_management_service.py#L745)). The Docker backend forwards `CLAUDE_CODE_OAUTH_TOKEN`, described as "the subscription counterpart of ANTHROPIC_API_KEY" ([`run-backend.py` L161-165](https://github.com/imbue-ai/sculptor/blob/363de3a829772dc3ff4d691b19d04efb7fc23c72/container/recipes/docker/run-backend.py#L161-L165)). | Not inspected | Yes | §1.2 |
| **opcode / Claudia** (AGPL-3.0) | Yes | `claude -p ... --output-format stream-json`, one process per prompt | n/a | Yes, by inheriting the CLI login. The code doesn't touch auth. | §1.2 |
| **Crystal → Nimbalyst** | Crystal yes (deprecated); Nimbalyst **UNVERIFIED** | `claude --output-format stream-json` under node-pty, with MCP permission tool | `codex exec --json` | Yes, by inheriting the CLI login | §1.2, §1.5 |
| **Conductor** | **No. Transport UNVERIFIED.** | Docs: "Conductor can use the bundled Claude Code binary or a configured system Claude Code binary"; "allows you to use an Anthropic API key or existing subscription" ([harness docs](https://www.conductor.build/docs/reference/harnesses/claude-code)). FAQ: "By default, Conductor uses the auth tokens already saved on your machine… if you're logged in with Claude Pro or Max, Conductor uses that" ([FAQ](https://www.conductor.build/docs/faq)). | Bundled Codex ([FAQ](https://www.conductor.build/docs/faq)); transport unknown | Yes, per its docs | Docs only |

**The pattern:** nobody re-implements Anthropic's or OpenAI's login, and nobody calls the model APIs with a subscription token. They all run the vendor's own binary and let it authenticate itself.

---

## 3. Terms (exact quotes)

### 3.1 Anthropic: [Claude Code Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) (fetched 2026-12-09)

**Licence**
- "Your use of Claude Code is subject to: Commercial Terms of Service … for Team, Enterprise, and Claude API users; Consumer Terms of Service … for Free, Pro, Max, and Ultra users."

**"Can customers offer Claude Code in their products?"**
- "Unless we've mutually agreed otherwise, preinstalling or running Claude Code in your products or services (e.g. in hosted sandboxes or other agent infrastructure) requires agreeing to our Commercial Terms of Service and complying with the conditions below:"
- "**The Claude Code binary must not be modified.** Claude Code must be installed and run as published by Anthropic, and customers may not remove, disable, or restrict any authentication method built into it (including methods that permit signing in with a Claude account or the user's own API key)."
- "**Customers may not pay for, resell, or intermediate Claude usage on their end users' behalf.** Each end user must authenticate with their own Anthropic API key, Claude subscription plan credentials, or 3P inference provider credential … That usage is billed directly to the end user under their own agreement with Anthropic …"
- Naming: "You can accurately say, in plain text, that your product has Claude Code preinstalled or that it runs Claude Code. But you can't use the Claude Code or Anthropic names or logos as part of your own product, feature, or company name …"

**Acceptable use**
- "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK."

**Authentication and credential use**
- "**OAuth authentication** is intended exclusively for purchasers of Claude Free, Pro, Max, Ultra, Team, and Enterprise subscription plans and is designed to support ordinary use of Claude Code and other native Anthropic applications."
- "**Developers** building products or services that interact with Claude's capabilities, including those using the Agent SDK, should use API key authentication through Claude Console or a supported cloud provider. Anthropic does not permit third-party developers to offer Claude.ai login into their own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users. Moreover, developers may not collect, store, or intermediate Claude.ai credentials or session tokens — sign-in to a Claude account must complete through Anthropic's own flow."
- "… Nor does it prevent an end user from signing in to the unmodified Claude Code binary with their own Claude subscription, including where a platform hosts Claude Code as described under *Can customers offer Claude Code in their products?* above."
- "Anthropic reserves the right to take measures to enforce these restrictions and may do so without prior notice."

**Agent SDK docs** ([overview](https://code.claude.com/docs/en/agent-sdk/overview), [quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart))
- "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK. Use the API key authentication methods described in the Quickstart instead."
- Branding: "Not permitted: 'Claude Code' or 'Claude Code Agent' … Your product should maintain its own branding and not appear to be Claude Code or any Anthropic product."
- "Use of the Claude Agent SDK is governed by Anthropic's Commercial Terms of Service …"

**Support article** ([Log in to your Claude account](https://support.claude.com/en/articles/13189465-log-in-to-your-claude-account), updated 2026-12-08)
- "… the usage included in these plans is designed to support ordinary use of native Anthropic applications, including the Claude web, desktop, and mobile applications and Claude Code."
- "The preferred way to access Anthropic services using third-party software, tools, or services ('third-party tools'), including open-source projects, is through API key authentication through Claude Console or a supported cloud provider, or through linked billing in apps that offer it."
- "Anthropic may at its discretion allow paid subscribers who have enabled usage credits to use certain third-party tools … but reserves the right to draw use of such third-party tools from usage credits rather than subscription limits."
- "Use of third-party tools that misrepresent their identity to Anthropic's servers, attempt to route third-party traffic against subscription limits, or otherwise violate applicable terms or policies is prohibited …"
- On linked billing: it "lets your customers link their own Claude Console organization to your app". It is API billing: "Claude subscription plans (Pro, Max, Ultra, Team, and Enterprise) can't be linked", and "Anthropic reviews the app" ([linked billing](https://support.claude.com/en/articles/18467110)).

**Consumer Terms** ([§3](https://www.anthropic.com/legal/consumer-terms), effective Oct 8, 2025)
- You may not, "Except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it, … access the Services through automated or non-human means, whether through a bot, script, or otherwise."

**Assessment: `claude -p` or the Agent SDK on the user's own subscription, in a local open-source app**

| Question | Status | Why (quote-based) |
|---|---|---|
| User runs their own unmodified `claude`, logged in through Anthropic's own flow, and your app just spawns it | **Explicitly not prevented** | "Nor does it prevent an end user from signing in to the unmodified Claude Code binary with their own Claude subscription". `-p` is a documented feature of that same binary, and the usage limits "assume ordinary, individual usage of Claude Code **and the Agent SDK**". |
| Your app shows its own "Sign in with Claude" button, or reads, stores or forwards the OAuth token | **Prohibited** | "does not permit third-party developers to offer Claude.ai login into their own applications"; "may not collect, store, or intermediate Claude.ai credentials or session tokens". |
| Building with the Agent SDK and relying on the subscription | **Unclear, leaning discouraged** | The SDK docs say "Unless previously approved … does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK". "Developers … should use API key authentication." The support article says open-source projects are "preferred" on API keys. On the other side: the auth docs document Agent SDK claude.ai logins, and Orca, Zed's adapter (co-authored by Anthropic per the ACP registry) and Conductor all ship this way. |
| Non-coding use (chatting about a podcast) on Claude Code | **Unclear** | OAuth is "designed to support ordinary use of Claude Code and other native Anthropic applications". A podcast Q&A front end isn't obviously "ordinary use of Claude Code". |
| Hosting it for other people (a SaaS) on their subscriptions | **Prohibited / needs Commercial Terms** | The "intermediate" and "on behalf of their users" language. Pod_Convo is local, so this doesn't apply as long as it stays local. |

### 3.2 OpenAI: Codex and ChatGPT sign-in

- App-server auth ([App Server docs](https://learn.chatgpt.com/docs/app-server), "Auth endpoints"): "If you've built a local or open-source application using Codex app-server authentication, you can continue using it, though we recommend migrating to Sign in with ChatGPT so users have greater control over and visibility into their usage. … App-server authentication has never been permitted for commercial or hosted services. We launched Sign in with ChatGPT to support these use cases …"
- Automation ([Auth docs](https://learn.chatgpt.com/docs/auth)): "Use API key authentication for programmatic Codex CLI workflows, such as CI/CD jobs." Also: "API keys are still the recommended default for automation." And: "Don't expose Codex execution in untrusted or public environments."
- `exec` ([Non-interactive docs](https://learn.chatgpt.com/docs/non-interactive-mode)): "`codex exec` reuses saved CLI authentication by default."
- Sign in with ChatGPT for open-source apps: "your open-source app can request permission to use the user's ChatGPT plan for eligible Responses API requests … These docs explain ChatGPT plan usage for open-source and locally hosted apps. If you're interested in offering it in a paid or remotely hosted app, complete the interest form" ([overview](https://developers.openai.com/siwc/token-sharing-open-source)).
- [OpenAI Terms of Use](https://openai.com/policies/terms-of-use/) (effective Jan 1, 2026):
  - "You may not share your account credentials or make your account available to anyone else."
  - Prohibited: "Automatically or programmatically extract data or Output (defined below)."
  - The Terms don't carve out the official Codex CLI or app-server, so how they apply to an app driving the official CLI is **unclear**. OpenAI's own docs (above) explicitly tolerate local and open-source app-server use.

**Assessment:**
- Local open-source app spawning `codex app-server` or `codex exec` on the user's ChatGPT login: **explicitly tolerated ("can continue using it"), but not the recommended path**.
- Sign in with ChatGPT plan usage for an open-source local app: **explicitly supported** (preview).
- Hosted or commercial use of app-server auth: **prohibited**.

---

## 4. Recommendation for Pod_Convo

### 4.1 Simplest compliant design ("do what Orca does, minus the IDE parts")

```
 Browser (chat panel UI)
   │  HTTP POST /chat {episodeId, message}         ▲ SSE / WebSocket: token deltas, tool rows, done
   ▼                                               │
 Local Pod_Convo server  (binds 127.0.0.1 only, random port, per-launch secret token)
   │  1. resolve user's installed `claude` (PATH)  — never bundle/patch it
   │  2. cwd = ~/.pod_convo/episodes/<id>/  (transcript.md, summary.md)
   │  3. spawn child; keep one process per open chat (or one per turn, v0)
   │  4. map stream-json events → UI events; persist session_id per episode
   ▼
 claude -p --input-format stream-json --output-format stream-json --verbose
        --include-partial-messages --session-id <uuid> | --resume <uuid>
        --tools "Read,Grep,Glob"   --permission-mode dontAsk
        --append-system-prompt-file ./chat-instructions.md
   │  (uses the user's own /login → Keychain / ~/.claude/.credentials.json)
   ▼
 Anthropic (billed to the user's own plan)
```

Concrete choices, each traceable to a source above:

1. **Backend selection.**
   - Detect `claude` and `codex` on PATH.
   - Show the active account by running `claude auth status --text` and `codex login status`, and display that before the first message.
   - If the user isn't logged in, show the instruction "open a terminal and run `claude` (or `codex login`)". **Don't** build your own login button. That satisfies "sign-in … must complete through Anthropic's own flow" and keeps your app from "offer[ing] Claude.ai login".
2. **Transport.**
   - *v0 (smallest):* one `claude -p "<msg>" --resume <id> --output-format stream-json --verbose --include-partial-messages` per turn. This is opcode's pattern.
   - *v1 (Orca-like):* one long-lived process with `--input-format stream-json`, which supports interrupt, queued follow-ups and permission prompts. Use the Agent SDK (`@anthropic-ai/claude-agent-sdk` for Node, or the Python SDK), setting `pathToClaudeCodeExecutable` to the user's installed `claude`, as Orca does. Pinning to the user's binary avoids shipping a second Claude Code copy.
3. **Scope the agent to the transcript.**
   - Use a read-only tool set (`--tools`, or `--allowedTools` plus `--permission-mode dontAsk`) in a dedicated episode folder.
   - **No** `--dangerously-skip-permissions`. Pod_Convo isn't a coding tool, and the transcript is untrusted input.
   - Don't use `--bare` on the subscription path, because it ignores OAuth. Note the docs' warning: without `--bare`, `-p` "runs the hooks in a project's `.claude/settings.json` and connects the MCP servers in its `.mcp.json` … You see no workspace trust dialog". Keep the cwd a folder your app creates, and consider `--setting-sources user` or `--strict-mcp-config`.
4. **Billing hygiene.** Because `-p` "always" uses `ANTHROPIC_API_KEY` when present, either:
   - strip it from the child's environment unless the user picked "API key" mode (Orca does a narrower version of this), or
   - warn clearly when it's set. Conductor's docs flag the same trap.
5. **Branding.** Label the backend "Claude (via your Claude Code login)" or "Powered by Claude". Don't name the feature "Claude Code …".
6. **Codex backend.**
   - *v0:* `codex exec --json "<msg>"` and then `codex exec resume <id>` (Crystal's pattern).
   - *v1:* `codex app-server` over stdio (`initialize` → `thread/start` → `turn/start` → render `item/agentMessage/delta`), as Orca and codex-acp do. Run it with a read-only sandbox.
   - *Most compliant OpenAI path:* implement **Sign in with ChatGPT (open-source plan usage)** and call the Responses API directly. There's no agent loop to manage, which suits a transcript Q&A. It's a preview with limits.
7. **Optional unification.** If you later want "any agent", speak ACP once with `@agentclientprotocol/sdk` and launch `claude-agent-acp` / `codex-acp` from the ACP registry. Zed does this. It's more moving parts, so it isn't recommended for v0.

### 4.2 Fallbacks

- **Anthropic or OpenAI API key** (BYO key). Unambiguously allowed, and the vendors' "preferred" path. Simplest form: call the Messages or Responses API directly with the transcript in the system prompt, using prompt caching. No CLI is needed. The same `claude` child also works with `ANTHROPIC_API_KEY` (and `--bare` for speed).
- **Local model.** Any OpenAI-compatible local endpoint, such as Ollama or llama.cpp server. Free, private, works offline, but lower quality on 3-hour transcripts unless you chunk or retrieve.
- **Linked billing** (Anthropic beta). Users link a Console org, not a subscription; it requires Anthropic app review. Not a fit for a local open-source app today.

### 4.3 Open risks

1. **Anthropic policy ambiguity and enforcement.**
   - The SDK docs say no "claude.ai login … including agents built on the Claude Agent SDK" "unless previously approved".
   - The support article prefers API keys "including open-source projects" and may move third-party use onto paid usage credits.
   - Anthropic "may [enforce] without prior notice".
   - Mitigation: keep the API-key backend first-class, never touch tokens, spawn only the unmodified user-installed binary, tag the entrypoint honestly (Orca sets `CLAUDE_CODE_ENTRYPOINT=orca`), and consider asking Anthropic sales or partners for approval before a public launch.
2. **Use-case fit.** OAuth is for "ordinary use of Claude Code". A non-coding podcast chat is a weaker fit than an ADE. OpenAI's Sign in with ChatGPT is a cleaner legal fit for this use case than Codex is.
3. **Silent API billing.** `ANTHROPIC_API_KEY` in the user's environment overrides the subscription in `-p`. Codex similarly honours `CODEX_API_KEY`.
4. **Prompt injection and local exposure.**
   - Transcripts are third-party text. With Bash or Write tools, a malicious transcript could act on the user's machine. Use read-only tools and an isolated cwd.
   - The local server can launch an agent, so bind it to 127.0.0.1, require a per-launch token, and check `Origin` (DNS-rebinding and CSRF). OpenAI: "Don't expose Codex execution in untrusted or public environments."
5. **Protocol churn.** The stream-json and app-server event schemas change with CLI versions. Orca has hundreds of files handling edge cases. Read `system/init` `capabilities` for feature detection rather than comparing versions, as the docs advise, and pin a minimum CLI version.
6. **Preview status.** OpenAI's Sign in with ChatGPT plan usage is a preview with request restrictions: `store:false`, no hosted tools, full history sent each request.

---

## 5. Verified vs unverified

**Verified from source code (commits in Appendix A) or live observation:**
- Orca structured chat: Agent SDK → user's `claude` with stream-json in and out, `--permission-prompt-tool=stdio`, `CLAUDE_CODE_ENTRYPOINT=orca`, rejected-API-key scrubbing, Codex over `codex app-server`, PTY terminal mode. The live process was observed running on a Claude Max login.
- The Agent SDK spawns the Claude Code binary with `--output-format stream-json --verbose --input-format stream-json` (shipped `sdk.mjs` 0.3.330) and bundles a platform binary as an optional dependency (`package.json`).
- claude-agent-acp: built on the Agent SDK; subscription login via `claude auth login --claudeai`.
- codex-acp: spawns `codex app-server`; ChatGPT login via `account/login/start`.
- Sculptor, opcode and Crystal: direct `claude` stream-json spawns. Crystal: `codex exec --json`.
- Herdr: PTY only.
- Codex TS SDK: spawns `codex exec --experimental-json`.
- `codex mcp-server` is absent in 0.172.0.

**Verified from official docs only (internals not inspected):**
- Zed's use of ACP registry agents and its auth wording.
- Conductor's bundled or system Claude Code binary and its use of the saved login or API key.
- All quoted terms.

**Unverified / inferred:**
- **Conductor's transport** (PTY vs stream-json vs SDK). It's closed source.
- **Nimbalyst** internals.
- **Zed's own source.**
- **Whether Anthropic treats a local open-source app spawning `claude -p` as "offering claude.ai login".** No first-party source answers this directly; see §3.1.
- **Whether OpenAI's ToU "programmatically extract … Output" clause applies to driving the official CLI.** Not addressed by OpenAI.
- **The Orca docs line "Agents whose chat runs on a program Orca downloads, such as Claude and Codex"** ([native-chat.mdx L18](https://github.com/stablyai/orca/blob/12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381/docs/site/content/docs/agents/native-chat.mdx?plain=1#L18)). This may refer to a managed CLI download. On this machine the chat ran `~/.local/bin/claude`, the user's own install. Which binary is used may depend on settings.

---

## Appendix A: source snapshots

| Repo | Commit (HEAD, shallow clone on 2026-12-09) | Licence (GitHub) |
|---|---|---|
| [stablyai/orca](https://github.com/stablyai/orca) | `12f2b7852e7a0da3d0eff3062c5dd4ad00b3e381` (installed app: 1.4.300) | MIT |
| [agentclientprotocol/claude-agent-acp](https://github.com/agentclientprotocol/claude-agent-acp) | `06f79a8516c2b17ed8c4c4036a317e2c4ede920c` (v0.116.0) | Apache-2.0 (registry says "proprietary") |
| [agentclientprotocol/codex-acp](https://github.com/agentclientprotocol/codex-acp) | `0c4a5880b400d73396b1b821625418537940350a` (v2.13.0) | Apache-2.0 per registry |
| [agentclientprotocol/agent-client-protocol](https://github.com/agentclientprotocol/agent-client-protocol) | `3d12a9dcf004e2669d89d3420c9ff0f863c37561` | Apache-2.0 |
| [openai/codex](https://github.com/openai/codex) | `e8bc202b80b2866430bbbc45fae4bceafd507b9f` (files read via GitHub API) | Apache-2.0 |
| [imbue-ai/sculptor](https://github.com/imbue-ai/sculptor) | `363de3a829772dc3ff4d691b19d04efb7fc23c72` | MIT |
| [winfunc/opcode](https://github.com/winfunc/opcode) (was getAsterisk/claudia) | `c24004d3bbc910bd30b49d402daec254dac26ab2` | AGPL-3.0 |
| [stravu/crystal](https://github.com/stravu/crystal) (now Nimbalyst) | `1e18e0bc981225f75b5226f82a300fa741970c6f` | MIT |
| [herdrdev/herdr](https://github.com/herdrdev/herdr) | `fc0f99a5c54e40e60270c4f91c20ebaef03bb924` | Apache-2.0 |

Local tool versions checked: Claude Code 2.1.333, codex-cli 0.172.0, `@anthropic-ai/claude-agent-sdk` 0.3.330 (bundled in Orca.app; npm latest 0.3.337).
