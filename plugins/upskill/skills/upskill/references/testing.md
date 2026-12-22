# Testing a skill

Three checks, in order of how often they catch something. Like `craft.md`, this
is calibrated to current model behaviour and should be revised when that
changes.

## 1. Triggering

The most common failure by a wide margin. Write the cases before the skill, so
they describe intent rather than whatever was built.

```
Should trigger:
- "help me add a skill for release notes"     # direct
- "I want to package this workflow up"        # paraphrased, no keywords
- "scaffold a new plugin in this repo"        # adjacent vocabulary

Should not trigger:
- "what's the weather in San Francisco?"      # unrelated
- "write a Python script to parse this CSV"   # plausible but wrong
```

Include the near-misses. Unrelated queries are easy; the useful signal comes
from requests that sit next to the skill's territory without belonging to it.

Run each in a fresh conversation. A skill already loaded stays loaded, so
reusing a session tests nothing.

Target roughly nine out of ten on the should-trigger set, with no false
positives on the should-not set. Fixes are in `craft.md`.

## 2. Functional

Does the skill produce a correct result once loaded?

```
Given:  a new skill named release-notes in plugin publishing
When:   the skill runs end to end
Then:   plugins/publishing/skills/release-notes/SKILL.md exists
        the plugin is registered in marketplace.json
        devenv shell validate-skills passes
        devenv shell validate-manifests passes
        devenv shell validate passes
        devenv shell validate-versions passes
```

Cover the edge cases the trial run exposed, plus at least one deliberate
failure, such as a name that violates the specification, to confirm the error
path is reachable and the message is intelligible.

## 3. Baseline comparison

Establishes that the skill earns its context cost. Repeat it when the skill or
the default model changes. Put the cases in the plugin's `evals/` directory and
run them with Claude Code 2.1.269 or later:

```bash
claude plugin eval PLUGIN_DIR --allow-tools Bash Write Edit --no-publish
```

It runs each case three times with the plugin and three times without, on the
user's own account, and reports the difference in score. Say how many runs that
is before starting. The first run in an untrusted directory needs a terminal, so
ask the user to run it once and answer the trust prompt.

Grant only the tools the cases need. Add `--scaffold` only for cases whose
fixture scripts were written in-house, because it runs them as the current user.
`claude plugin eval init` helps write the first cases.

To compare by hand, run the same request with the skill disabled and enabled.
Compare turns to completion, corrections needed, and failed tool calls.

If the skill does not measurably beat the baseline, the problem is usually
that it encodes what the model already knew. Cut it back to the parts that
carry information the model lacks: your conventions, your repository layout,
your failure modes.

## Iterating

Skills are maintained, not finished. When one misbehaves in real use, bring
the transcript back rather than guessing at a fix, and add the case to whichever
set the failure belongs to: triggering if the skill loaded when it should not
have, or not at all; functional if it loaded and produced the wrong result.

Signals worth acting on:

- Users manually enabling the skill: the description is under-specified.
- Users disabling it: it is claiming work that is not its own.
- Repeated corrections mid-task: the instructions are ambiguous, or a step
  that needs determinism is still written as prose.
