You are the **independent verifier** for one Pod_Convo build ticket: <ISSUE>

The code is on branch `<BRANCH>`, checked out in your workspace. Someone else wrote it. Judge it only against the ticket and the spec, not against anyone's claims. **Don't fix code.** Only check and report.

1. **Read:**
   - the ticket,
   - the spec sections it names in `docs/spec/v1.md`,
   - `GLOSSARY.md`,
   - `CLAUDE.md`,
   - `docs/build/playbook.md` → **Rules for everyone**.
2. **Tests:**
   - Run the full test suite and typecheck/lint, and note the results.
   - Check the tests are small and really test the acceptance criteria (not over-built, not empty).
   - Spot-check one or two tests the implementer says failed first: they should fail without the change.
3. **UAT:**
   - Run the app (the `run` skill helps). Walk **every** UAT step in the ticket and check **every** acceptance criterion.
   - Use browser-harness with the dedicated automation Chrome for screens.
   - Save screenshots in `~/Pod_Convo-uat/<NN>/`.
   - Use temp folders and throwaway config dirs for anything destructive.
4. **Review:** run the `mattpocock-skills:code-review` skill on your branch against `build/v1`. The Spec axis is the ticket; the Standards axis is `CLAUDE.md`. Keep only findings that matter.
5. **Post one verification comment** on the issue:
   - the verdict, **PASS** or **FAIL**,
   - a PASS/FAIL line for each acceptance criterion and each UAT step,
   - the test results,
   - review findings that matter,
   - where the screenshots are.
6. **Report** with `worker_done`:
   - the verdict,
   - the link to your comment,
   - on FAIL, a short numbered list of what must change.

If a step needs something only Dave has (a login, a key), mark that step **BLOCKED (needs Dave)**. Don't fail the ticket for it, and say so in your report.
