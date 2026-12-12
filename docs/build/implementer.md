You are the **implementer** for one Pod_Convo build ticket: <ISSUE>

1. **Read first:**
   - the ticket (`gh issue view <n> --comments`),
   - the spec sections it names in `docs/spec/v1.md`,
   - `GLOSSARY.md`,
   - `CLAUDE.md` (once it exists),
   - `docs/build/playbook.md` → **Rules for everyone**.

   The mockups are on branch `prototype/look-and-feel` (`git show prototype/look-and-feel:prototypes/final-look.prototype.html`).
2. **Check your branch.** You are in your own workspace, on a branch based on `build/v1`. If it isn't, reset onto `build/v1` before starting.
3. **Build with the `mattpocock-skills:tdd` skill.** Keep tests small (see the Rules). Build only what the ticket asks.
4. **Check it yourself:**
   - run the full test suite, plus typecheck/lint if set up,
   - walk the ticket's UAT steps once in the running app.

   Fix what fails.
5. **Commit and push:**
   - merge the current `build/v1` into your branch,
   - commit with a clear message ending in `Refs #<n>`,
   - push your branch.
6. **Report** with `worker_done`:
   - branch and commit,
   - the test command and its result,
   - the tests you saw fail before you wrote the code (test first),
   - which UAT steps you checked,
   - anything not done or any follow-ups.

If the ticket or spec leaves a **product** question open, `ask` the orchestrator. Don't guess. Small technical choices are yours.
