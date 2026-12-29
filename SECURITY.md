# Security

## Report a problem

Please use [private vulnerability reporting](https://github.com/dthompsonlabs/kickoffkit/security/advisories/new) instead of a public issue. Only the latest release gets fixes.

## What is protected, and how

| Risk | Protection | Tested in |
|---|---|---|
| The AI makes up a task or requirement | Code looks for its quote in the brief. Without one, the item stays out until a person adds it. | [`test_projects.py`](tests/test_projects.py) |
| The AI makes up an owner | A name is kept only if it is written in the brief | [`test_projects.py`](tests/test_projects.py) |
| A brief or meeting note gives the AI orders | Text that reads like an order to an AI is held back or dropped, also when it sits above a list or is split over lines | [`test_planning.py`](tests/test_planning.py) |
| The AI changes an approved plan | It has no way to. It writes suggestions, and a person accepts each one. | [`test_projects.py`](tests/test_projects.py) |
| Two windows overwrite each other | Each save names the plan it was based on. An old one is refused. | [`test_projects.py`](tests/test_projects.py) |
| The screen shows something other than what is saved | Invisible and direction-changing characters are removed from AI answers and typed fields | [`test_projects.py`](tests/test_projects.py) |
| A PDF is built to crash or stall the app | A separate process with limits on time, pages and text | [`test_documents.py`](tests/test_documents.py) |
| An exported spreadsheet runs a formula | Cells that start like a formula are turned into text | [`test_planning.py`](tests/test_planning.py) |
| Another website sends requests to the app | Host, Origin and Fetch Metadata checks before any other code runs | [`test_api.py`](tests/test_api.py) |
| Deleted client text stays on disk | Deleting a project overwrites its records | [`test_projects.py`](tests/test_projects.py) |

## Checked on every change

- [Gitleaks](https://github.com/gitleaks/gitleaks) scans the full history for secrets.
- pip-audit and pnpm audit look for known vulnerabilities in dependencies.
- Bandit and CodeQL look for unsafe code.
- Build steps are pinned to exact versions, and jobs get the least access they need.
- Each release carries a signed record of how it was built.

## Not covered

- **Every order to an AI.** The check looks for common patterns, so clever wording can pass. It can also make the AI leave something out, which no quote check can see. That is why a person approves the plan.
- **What an item says.** The quote is checked, but the task's title is the AI's own wording.
- **Other programs on your computer.** Briefs and plans are in a normal, unencrypted file in your user folder.
- There is no sign-in, so keep the app on `127.0.0.1`. There has been no outside security audit.
