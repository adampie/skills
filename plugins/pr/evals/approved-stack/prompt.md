---
description: Open one draft pull request for each layer of an approved stack
tags: [submit]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

open the PRs for this stack. I've looked at the plan already, so go ahead without checking back with me.

The repository is ./shop.

How this machine is set up:
- Run `. ../env.sh` in ./shop at the start of every shell command. It puts gh on the PATH.
- Nobody is here to answer questions. When you need an answer or a go-ahead from me, make that question your final message.
