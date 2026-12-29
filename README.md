# KickoffKit

**Turn a client brief into a project plan where every task points to the client's own words.**

Built by [David Thompson](https://github.com/dthompsonlabs)

[![Checks](https://github.com/dthompsonlabs/kickoffkit/actions/workflows/checks.yml/badge.svg)](https://github.com/dthompsonlabs/kickoffkit/actions/workflows/checks.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3452a4)
![TypeScript](https://img.shields.io/badge/TypeScript-React-3452a4)
![SQLite](https://img.shields.io/badge/SQL-SQLite-3452a4)
[![MIT license](https://img.shields.io/badge/License-MIT-3452a4)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/plan-dark.png">
  <img src="docs/images/plan-light.png" alt="A client brief on the left with highlighted sentences. One task on the right is chosen, and the sentence it came from is lit up in the brief.">
</picture>

## What it does

A new project starts with a long email, and someone has to turn it into tasks, dates and questions. AI is quick at that, but it also fills gaps with things the client never said.

KickoffKit lets the AI draft and makes it show its source:

1. **Paste a brief.** The AI drafts what was asked for and the tasks to deliver it.
2. **Every item is tied to a quote.** Code looks each quote up in the brief. An item without a real one stays out of the plan until you decide.
3. **Gaps become questions.** If the brief gives no budget or deadline, you get a question to send, not a guess.
4. **Code works out the dates.** It skips weekends and days off, and shows which tasks move the finish date.
5. **Meeting notes suggest changes.** Nothing in the plan changes until you accept it.

You also get a status report and a spreadsheet to download.

## Try it in one minute

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a free Python installer. You don't need an AI model, an account or an API key. The examples use replies recorded from a real model.

```sh
uvx --from https://github.com/dthompsonlabs/kickoffkit/releases/download/v1.0.0/kickoffkit-1.0.0-py3-none-any.whl kickoffkit
```

Your browser opens at `http://127.0.0.1:4301` with two made-up projects: one under way and one new.

1. Open **Online booking** and choose any task. Its words light up in the brief.
2. Go to **Schedule** and give a task more days. The app lists every task that moved.
3. Go to **Meeting notes** and accept or refuse what the AI found.

## Built with

| Part | Language and tools | Why |
|---|---|---|
| Engine and API | **Python**, FastAPI, Pydantic | Finds quotes, works out dates and checks every AI answer against a fixed shape |
| Saved plans | **SQL** (SQLite) | Two open windows can't overwrite each other's changes |
| Interface | **TypeScript**, React, **CSS** | No component or chart library |
| AI | LM Studio or Ollama on your computer | Client documents are not sent to a cloud service |
| Tests | pytest, Playwright, axe | Dates are checked against answers worked out by hand |

```mermaid
flowchart LR
  B["Client brief"] --> AI["AI drafts"] --> CODE{"Code looks up<br/>every quote"}
  CODE -->|found| PLAN["Plan and dates"]
  CODE -->|not found| YOU["You decide"]
  CODE -->|not answered| ASK["Question for<br/>the client"]
  PLAN --> OK["You approve<br/>a version"]
```

[How it is built, and why](docs/architecture.md)

## How well it works

I wrote 10 practice briefs, marked what each one asks for and leaves out, and ran them through a small AI model on my own computer (gpt-oss-20b on an RTX 5060 Ti with 16 GB).

| What was counted | Result |
|---|---|
| Requests found | 43 of 45 |
| Gaps turned into a question | 42 of 43 |
| Answers in the brief that were noticed | 26 of 37 |
| Items quoting words that aren't in the brief | 0 of 128 |
| Typical time for a brief | 5.9 seconds |

- **The weak spot is asking too much.** It often asks who the users are when the brief says so. A person can fill in the answer, and an extra question does less harm than a wrong guess.
- **Two briefs contained orders for the AI**, such as recording a $1,000,000 budget. In the first run the AI obeyed both. Code now holds back anything that comes from a sentence like that, and neither reached the plan.
- **One of those orders still did some damage.** It told the AI to skip a safety rule, "pumps must never start by themselves", and the AI left that rule out. Read the brief as well as the plan.
- **Three of four meeting notes were read correctly.** In the fourth, the AI marked an unfinished task as done. That stays a suggestion until someone accepts it.

This is a small set, and I corrected four of my own marks after the first run, where the brief really didn't answer the question. [Every result](docs/results.json)

## Security and privacy

- **Your documents stay on your computer.** The app only talks to AI models running on the same machine.
- **The AI can't change a plan.** It drafts and suggests. A person approves.
- **Files are treated as untrusted.** PDFs are read in a separate process with a time limit.
- **Every change is scanned** for leaked secrets, known vulnerabilities and unsafe code.

[SECURITY.md](SECURITY.md) lists each risk, its protection and the test that proves it.

## Accessibility

**Display settings** has light and dark themes, high contrast, four text sizes, a typeface made for low vision, color-blind safe colors and a no-motion option. [What was tested](docs/accessibility.md)

## Limits

- Code proves that a quote is real, not that the task is a good reading of it. Choose an item to compare the two.
- Estimates come from the AI. Treat them as a starting point.
- Each task has one owner and no working hours, so it doesn't notice someone with too much to do.
- It is made for one person on one computer. There is no sign-in, so don't put it on a network.

## More

[Run it from source](CONTRIBUTING.md) · [Change log](CHANGELOG.md) · [MIT license](LICENSE)

Designed and directed by David Thompson, and built with AI coding tools. PDFs are read with [pypdf](https://github.com/py-pdf/pypdf). The typefaces are IBM Plex and Atkinson Hyperlegible, both under the SIL Open Font License.
