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
5. Close both worker windows: `orchestration worker-release`, then `orca worktree rm` for each child workspace. Delete their local branches.

**FAIL:**
1. Send the verifier's FAIL list to the implementer: `orchestration send --to dispatch:<implementer id>`. Ask it to fix only those, commit, and report.
2. Release the old verifier, then start a **new** verifier (step 5).
3. After **2 failed rounds**, stop and ask Dave.

### 7. Next
Go back to step 1.

## When to stop and ask Dave

Ask in this chat, comment on the issue, add the label `needs-dave`, and move on to the next unblocked ticket if there is one. Do this when:
- a ticket needs something only Dave has (a login, an API key, a paid account),
- the spec is unclear or contradicts itself, or a worker asks a question the spec doesn't answer,
- something would cost money, delete Dave's real data, or touch his real Claude/Codex login or settings,
- verification failed twice.

Never answer a product question by guessing. Small technical choices are the worker's to make.

## Rules for everyone

- **Small tests.** A few behaviour tests through each module's public interface. Fakes only at the outer edges (YouTube, model engines, AI CLIs, network). No coverage targets, no snapshot walls, no test frameworks beyond pytest and vitest. Enough to prove the acceptance criteria and pass.
- **Stay in scope.** Do only what the ticket asks. Note anything else as a follow-up in the report; don't build it.
- **Don't touch Dave's real data.** Use a temp Episode folder, a temp Application Support folder and throwaway CLI config dirs for anything destructive. Never sign Dave out. Never put secrets in issues, commits or logs.
- **Browser for UAT:** use browser-harness with the dedicated automation Chrome (`~/.chrome-automation`, port 9222), as in Dave's global instructions. Don't drive Dave's own Chrome.
- **Keep your context small.** Read reports, not diffs. If your context gets long, tell Dave; a fresh orchestrator resumes from step 1.

## Finish

When every ticket is closed:
1. Run the full test suite on `build/v1`.
2. Run the `mattpocock-skills:code-review` skill on `build/v1` against `main` in a worker. Send any fixes to one implementer, then verify again.
3. Open a PR from `build/v1` to `main` that closes #31. Use the `mattpocock-skills:pr` skill for the body.
4. Tell Dave it's ready.
