# What to ask each source

Connector tools differ in name and arguments between installations, so match on
what a tool does and read its schema. The services below are common ones, not
the full list: use any connected source that shows the user's own work.

Find the user's own identity first, from the connector's "me" or profile tool,
and filter by it. Without that, a team's activity gets logged as one person's.
If the identity cannot be established, mark the source `error`.

Fetch lists and metadata before full contents, and open an item only when the
list does not show what kind of work it was. Follow pagination to the end of
the window, or say in `evidence` that the count is a minimum.

| Source | Ask for | Repetition worth noticing |
| --- | --- | --- |
| Slack or Teams | Messages the user sent in the window, by channel | The same question answered again; status posts in a fixed form; reminders and chasing; approvals; text copied from another tool |
| Linear or Jira | Issues the user created, moved, commented on or closed | Status moves that follow a merge or deploy; tickets with the same shape; routine triage; labels applied by rule |
| Notion or Confluence | Pages the user created or edited | Pages built from the same outline; tables updated by hand from another system; weekly reports |
| Calendar | Meetings attended | Recurring meetings that only pass on status; the same preparation or notes each time. Log these as `work` unless a task around them is manual |
| Email | Messages the user sent | The same reply sent to different people; forwarding by rule |
| GitHub or GitLab | Pull requests opened, reviewed and merged; review comments | The same review comment on several pull requests, which a linter could make; version bumps; re-running flaky checks; release steps |

If a GitHub connector is missing but `gh` is signed in, `gh` will do.

## The collector's output

`collect.py` returns three sections, each with its own `status`.

- **`shell.commands`**: commands grouped by what they do, with the arguments
  dropped. `failed` that is high against `count` means a step that needs
  retrying or is easy to get wrong.
- **`shell.typed_identically`**: exactly the same long command three or more
  times, which an alias or a task-runner target would shorten.
- **`shell.sequences`**: steps that ran in the same order three or more times.
  This is the strongest sign of something ready to script.
- **`shell.agent_commands_run`**: commands an AI agent ran. They are left out
  of everything else, because they cost the user no time.
- **`sessions.sessions[].prompts`**: what the user typed to Claude Code. Look
  for the same instruction given in several sessions: a repeated request is a
  missing skill, and a repeated correction is a missing `CLAUDE.md` line.
- **`git.repositories`**: the user's commits, in repositories used during the
  window only.

`active_minutes` leaves out gaps longer than ten minutes. Sessions can overlap,
so adding them up can come to more than the time that passed.

A source seen through two tools is still one piece of activity. A pull request
in GitHub, its commits in git, and its Linear ticket should not become three
patterns.
