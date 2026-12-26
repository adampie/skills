# Setup

## Schedule it

The run has to happen on the machine that holds the Atuin history and the Claude
Code transcripts. A cloud schedule starts from an empty machine, so it would see
neither, and would lose the log.

In the Claude desktop app, open the Code tab, then Scheduled, and create a task
that runs only on this computer:

- **Instructions**: `/toil:toil`
- **Schedule**: daily at 17:00, or weekdays. Weekend activity is picked up by
  Monday's run either way.
- **Folder**: any trusted folder that is not a public repository.

Then use **Run now** once and choose "always allow" for each prompt. A scheduled
run that meets a new prompt waits until someone answers it. Allow only the
connectors' read tools.

The app must be open and the machine awake at the time. If it was not, the app
makes one catch-up run later, and the window stretches to cover the gap, up to
seven days.

Menu names change, so if these do not match, see
https://code.claude.com/docs/en/desktop-scheduled-tasks

## Where the log lives

`~/.local/share/toil`, or `$XDG_DATA_HOME/toil`, or wherever `TOIL_HOME` points.
Set `TOIL_HOME` under `env` in `~/.claude/settings.json` so that scheduled runs
see it too.

Its files are readable only by their owner. The script refuses to write inside a
git repository that does not ignore the folder. Nothing backs the log up, so
include it in the machine's own backups.

To move it, move the folder and change `TOIL_HOME`. To forget a day, delete its
files from `days/` and `reports/`.

## Atuin

Atuin needs no setup beyond recording history. If AI agents also run commands
through the user's shell, turn on Atuin's agent hooks so that it can tell the
two apart. Without them, agent commands count as the user's.
