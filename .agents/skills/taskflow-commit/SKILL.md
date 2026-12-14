---
name: taskflow-commit
description: Review and publish completed, approved TaskFlow changes. Use at the end of a change task or when asked to commit or push this repository. Write specific commit messages in Russian.
---

# Commit and push TaskFlow changes

1. Check the branch, upstream, and working tree with `git status --short --branch`. Review the unstaged and staged diffs and identify new files. Select changes that belong to the approved task, including any user changes they explicitly asked to publish. Preserve unrelated edits and staging. If changes overlap in a file, stage only the intended hunks or use an isolated worktree.
2. Run checks relevant to the commit. Use an isolated test instance for application tests as required by `AGENTS.md`. Stage the intended paths or hunks explicitly. Read the entire staged diff, run `git diff --cached --check`, and check for secrets, generated files, and unrelated changes. Respect repository hooks. If a hook can modify unrelated files, run the commit in an isolated worktree. If checks or hooks change files, review the resulting diff before committing. Skip an empty commit.
3. Write one specific Russian sentence as the subject. Start with a capital letter and a verb that describes the result, check the spelling, and end with a period. Keep names such as TaskFlow, Allure Report, GitHub Actions, API, and UI in their usual form. Use a body in Russian when it adds essential context. Base the message on the staged diff.
4. Verify the commit subject and files. Before pushing, check that the target is the task's requested branch or the current branch's configured upstream and that the push includes only commits authorized for publication. Push normally and confirm that the remote branch contains the new commit. If the branch diverged, the target is ambiguous, or the remote rejects the push, report the specific blocker and the local commit hash. Preserve published history.

## Commit subjects

- Добавлены негативные тесты регистрации.
- Исправлена авторизация UI-тестов.
- Добавлена проверка изоляции задач пользователей.
- Настроена публикация Allure Report.
