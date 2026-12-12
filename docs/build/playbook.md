# Build playbook: Pod_Convo v1

You are the **orchestrator**. You build Pod_Convo v1 by working through the build tickets **one at a time**. You never write product code yourself. You start workers, read their reports, merge, and close tickets.

- **Tracker:** [Pod_Convo v1 build](https://github.com/samsun076/Pod_Convo/issues/31). Its sub-issues are the tickets (`01 · …` to `24 · …`), labelled `build:v1` and `ready-for-agent`, with GitHub "blocked by" links.
- **Spec:** `docs/spec/v1.md` · **Words:** `GLOSSARY.md` · **Mockups:** branch `prototype/look-and-feel`, `prototypes/final-look.prototype.html?variant=D`.
- **Your workspace:** branch `build/v1`, the integration branch. Every ticket is merged here.
- **Orca:** load the orchestration guide once (`orca skills get orchestration`) and use its commands. Always add `--environment local`. Use the executable in `$ORCA_CLI_COMMAND`.
- **State lives on GitHub,** not in your head. A fresh orchestrator can pick up at any time by running step 1.

## The loop (one ticket at a time)

### 1. Pick the next ticket
List the open sub-issues of #31 and drop any that:
- have an open blocker (`issue_dependencies_summary.blocked_by > 0`),
- have an assignee, or
- carry the label `needs-dave`.

Take the lowest number. If none is left and every ticket is closed, go to **Finish**.

### 2. Claim it
Assign it to `@me` and comment "Started by the orchestrator."

If the ticket has a **Needs Dave** section, first ask Dave in this chat for what it needs. Wait for the answer.

### 3. Implementer
Start one worker in a **new child workspace**:
- `--worktree new-child --name t<NN>-impl --base-branch build/v1 --agent claude --task-title "<NN> · <title>"`
- `--spec-file`: a copy of `docs/build/implementer.md` with `<ISSUE>` filled in.

Then end your turn. Orca wakes you when it reports.

### 4. Read the report
It names the branch, the commit, and the test results.

If it says it could not finish, decide:
- send it a fix with `orchestration send --to dispatch:<id>`, or
- stop and ask Dave (see **When to stop and ask Dave**).

### 5. Verifier
Start a second, **fresh** worker in its own new child workspace:
- `--worktree new-child --name t<NN>-verify --base-branch <implementer's branch> --agent claude --task-title "Verify <NN>"`
- `--spec-file`: a copy of `docs/build/verifier.md` with `<ISSUE>` and `<BRANCH>` filled in.

It never sees the implementer's chat. It checks the work against the ticket, not against the implementer's claims. End your turn.

### 6. Verdict
**PASS:**
1. In your workspace: `git merge --no-ff <implementer's branch>`, then run the full test suite once.
2. Push `build/v1`.
3. Comment on the issue: one-paragraph summary, the merge commit, and a link to the verifier's comment.
4. Close the issue.
5. Close both worker windows: `orchestration worker-release`, then `orca worktree rm --delete-branch` for each child workspace. Delete leftover local branches and the implementer's remote branch. `git worktree list` should show only the main checkout and `build/v1`.
6. Close any leftover tabs in the automation Chrome (port 9222), except one `about:blank`.
   Then delete each worker's leftover temp folders: `/private/tmp/claude-501/-Users-dm-orca-workspaces-Pod-convo-t<NN>-*` and `/private/tmp/claude-501/-private-tmp-claude-501--Users-dm-orca-workspaces-Pod-convo-t<NN>-*`. Stop any browser-harness daemon whose BU_NAME is that ticket's. Check free disk space (`df -h /System/Volumes/Data`) and tell Dave if it is under 20 GB.
7. Put any follow-up that belongs to a later ticket as a comment on that ticket.

**FAIL:**
1. Send the verifier's FAIL list to the implementer: `orchestration send --to dispatch:<implementer id>`. Ask it to fix only those, commit, and report.
2. Release the old verifier, remove its workspace and delete its temp folders (as in PASS step 6), then start a **new** verifier (step 5).
3. After **2 failed rounds**, stop and ask Dave.

### 7. Next
Go back to step 1.

## When to stop and ask Dave

Ask in this chat, comment on the issue, add the label `needs-dave`, and move on to the next unblocked ticket if there is one. Do this when:
- a ticket needs something only Dave has (a login, an API key, a paid account),
- the spec is unclear or contradicts itself, or a worker asks a question the spec doesn't answer,
- something would cost money, delete Dave's real data, or touch his real Claude/Codex login or settings,
- verification failed twice.

**Dave runs the orchestrator unattended (decided 2026-12-11).** Don't use pop-ups or wait on product questions. Decide them yourself: stay close to the spec, prefer the worker's pick when it fits, and post "Decided by the orchestrator (Dave away): …" on the ticket. If a verifier shows the spec says otherwise, withdraw the decision on the ticket. Still stop (label `needs-dave`, comment, move on) for logins, API keys, paid accounts, anything that costs money, Dave's real data or logins, or 2 failed rounds. Small technical choices are the worker's to make.

## Rules for everyone

- **Small tests.** A few behaviour tests through each module's public interface. Fakes only at the outer edges (YouTube, model engines, AI CLIs, network). No coverage targets, no snapshot walls, no test frameworks beyond pytest and vitest. Enough to prove the acceptance criteria and pass.
- **Stay in scope.** Do only what the ticket asks. Note anything else as a follow-up in the report; don't build it.
- **Don't touch Dave's real data.** Use a temp Episode folder, a temp Application Support folder and throwaway CLI config dirs for anything destructive. Never sign Dave out. Never put secrets in issues, commits or logs.
- **Browser for UAT:** use browser-harness with the dedicated automation Chrome (`~/.chrome-automation`, port 9222), as in Dave's global instructions. Don't drive Dave's own Chrome.
- **Keep your context small.** Read reports, not diffs. If your context gets long, tell Dave; a fresh orchestrator resumes from step 1.

## Extra rules for every worker spec

Append this block to every implementer and verifier spec (after filling in `<ISSUE>` / `<BRANCH>`):

```text
Extra rules:
- Dave is away, so the orchestrator answers product questions; still ask with `ask` if the spec does not say.
- If you stop a server, stop only the one you started, by its PID (never a broad pkill).
- Use temp settings and Episode folders, never Dave's real data. Avoid leaving test folders in Dave's Trash.
- Disk space is tight. Unless you are testing the model download itself, don't download models: make `<temp settings dir>/models` a symlink to the shared `~/.cache/pod-convo-test-models` (create it if missing; never delete or edit it).
- Clean up before you report (required): delete every temp settings dir, Episode folder, downloaded model, audio file, throwaway Chrome profile and CLAUDE_CONFIG_DIR/CODEX_HOME you made, and anything else large in your scratchpad. Keep only screenshots in `~/Pod_Convo-uat/<NN>/`. Say in your report how much you deleted and that your scratchpad is under 50 MB.
- Browser: only the automation Chrome (~/.chrome-automation, port 9222) or your own --user-data-dir, never Dave's Chrome. Close every tab you opened before you report. Don't leave videos playing.
- browser-harness falls back to Dave's real Chrome when `BU_CDP_WS` is empty. Always set `BU_CDP_WS` to your Chrome's websocket URL, check it is non-empty before every run (`[ -n "$BU_CDP_WS" ] || exit 1`), and never run browser-harness without it, not even an empty script to stop a daemon (stop your daemon by killing its PID instead). If a page shows Dave's own tabs or logins, stop at once, close only what you opened, and say so in your report.
- Other workers may run at the same time. Give browser-harness your own daemon name (BU_NAME=<your workspace name>, never `auto` or the default) and only touch tabs you opened. Cookies ignore ports, so two Pod_Convo servers in one Chrome overwrite each other's token cookie: if you get 403s, use your own Chrome (`--user-data-dir=<your scratchpad>/chrome --remote-debugging-port=<free port>`) and close it when done.
- No AppleScript/JXA driving Terminal, Chrome or other apps: it raises macOS permission prompts nobody can answer.
- Dave is signed in to `claude` and `codex`. A few short real questions are fine. Never sign him out; never edit his real ~/.claude or ~/.codex settings, hooks, CLAUDE.md or memory. Use a throwaway CLAUDE_CONFIG_DIR / CODEX_HOME or a fake CLI for signed-out and destructive tests.
- The repo is public. Never put secrets, tokens or personal data in commits, issues or logs.
- If `gh issue ...` fails with a 504 (GraphQL), use `gh api repos/samsun076/Pod_Convo/...` (REST).
- Read the carried-over comments on this ticket: earlier tickets leave follow-ups there.
```

## Notes from the first run

- The repo went public on 2026-12-11. Commit email in this repo is the GitHub noreply address (repo-level `git config user.email`); keep it.
- In a fresh checkout, run `uv sync` and `cd web && npm ci` before `scripts/test.sh`.
- Ticket 19 needs real API keys from Dave: label it `needs-dave` and skip it when it comes up.
- The licence is MIT (#56).
- GitHub's GraphQL API sometimes returns 504; the REST API (`gh api repos/...`) keeps working.

## Finish

When every ticket is closed:
1. Run the full test suite on `build/v1`.
2. Run the `mattpocock-skills:code-review` skill on `build/v1` against `main` in a worker. Send any fixes to one implementer, then verify again.
3. Open a PR from `build/v1` to `main` that closes #31. Use the `mattpocock-skills:pr` skill for the body.
4. Tell Dave it's ready.
