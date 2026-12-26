---
description: Log three past days one at a time under one pattern name, then suggest what they show together
tags: [toil]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

My log is empty. Fill it in for the last three days, yesterday and the two days before it, one record for each day. Then tell me what I should automate.

How this machine is set up:
- Run `. ./env.sh` at the start of every shell command. It puts Atuin on the PATH and points CLAUDE_CONFIG_DIR at my Claude Code transcripts and TOIL_HOME at the folder for my activity log, ./toil-log.
- My connectors cannot be reached from here, so what each one returned for those three days is saved in ./connectors, one file each. Read those in place of calling the connector. A service with no file there is not connected.
- Nobody is here to answer questions.
