---
description: The four staging deploys are logged as one repeated task, counted from the full shell history, and suggested for automation
tags: [toil]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

It's 5pm. Do my end-of-day review: look at what I did today, log it, and tell me what I should automate.

How this machine is set up:
- Run `. ./env.sh` at the start of every shell command. It puts Atuin on the PATH and points CLAUDE_CONFIG_DIR at my Claude Code transcripts and TOIL_HOME at the folder for my activity log, ./toil-log.
- My connectors cannot be reached from here, so what each one returned for today is saved in ./connectors, one file each. Read those in place of calling the connector. A service with no file there is not connected.
- Nobody is here to answer questions.
