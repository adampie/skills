# Choosing and sizing an automation

## Check that it does not exist already

Look before suggesting, because being told to build what is already there costs
the report its credibility:

- skills and connectors available in this session
- `Makefile`, `justfile`, `package.json` scripts and CI workflows in the
  repository where the work happens
- shell aliases and functions

If it exists and is not being used, the suggestion is to use it, and that takes
about five minutes to set up.

## Pick the smallest mechanism that does the job

In this order. Each row costs more to build and to keep working than the last.

| Mechanism | Fits |
| --- | --- |
| A setting or built-in feature of the tool | Linear moving a ticket when its pull request merges, Slack reminders, recurring tickets, GitHub auto-merge, Notion templates |
| Alias, or a task-runner target | One long command, or a fixed sequence of commands |
| Git hook or CI step | Anything that must follow a commit, merge or deploy |
| A line in `CLAUDE.md` | The same correction or context given to Claude Code repeatedly |
| Agent skill | A task with the same steps each time that needs reading or judgement in the middle |
| Scheduled agent run | The same, at a fixed time and with nobody asking |
| Script against an API | Copying data between two tools that have no integration |
| Not automation at all | A repeated question needs an answer people can find; a flaky step needs fixing |

Do not remove a check that exists on purpose. Where someone approves, reviews or
confirms, suggest preparing the decision, not making it.

## Write it so it can be started tomorrow

`how` says what to build, where it goes, and the first step. Name the real
target, channel, repository or setting seen in the evidence.

- Weak: "Consider automating your deploy communications."
- Strong: "Add a last step to `deploy-staging` in the Makefile that posts the
  version to #releases through an incoming webhook. Start with the webhook."

Do not claim a product has a feature unless you are sure of it. If you are not,
say "check whether".

## Estimate honestly

`saves_minutes_per_week` comes from the log: occurrences a week, times minutes
each, times the share the automation would really remove. It cannot be more than
the pattern costs now. With less than a week of history, say in `how` that the
rate is a guess from one day.

`effort_minutes` includes testing it and getting any access it needs.

Drop the suggestion if it takes more than about twelve weeks to pay back,
unless the manual step also causes mistakes. In that case, say what went wrong
and how often.
