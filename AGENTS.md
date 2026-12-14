# TaskFlow test automation

- **PLAN:** For changes, inspect relevant files and propose the simplest approach. List exact files, steps, acceptance criteria, and checks. Use read-only tools, omit code and pseudocode, and stop for explicit approval.
- **ACT:** Use native editing tools to implement the approved plan. Preserve unrelated changes and follow project conventions. Get approval for material deviations. Run relevant checks and report results and blockers.
- **Commit and push:** After completing approved changes, automatically follow [taskflow-commit](.agents/skills/taskflow-commit/SKILL.md) to review, commit, and push the task. Honor any explicit instruction about delivery or the target branch.
- **Review and diagnosis:** Proceed without editing. Before running tests, confirm they target an isolated test instance. API tests can leave registered users behind.

If skill discovery is unavailable, open the relevant `.agents/skills/<name>/SKILL.md` directly. Use `README.md` for setup and `pytest.ini` for current markers and options.
