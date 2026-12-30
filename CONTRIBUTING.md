# Contributing

## Layout

```
.claude-plugin/marketplace.json    # every plugin is registered here
plugins/<plugin>/
  .claude-plugin/plugin.json       # plugin manifest
  skills/<skill>/SKILL.md          # one directory per skill
  references/<topic>.md            # optional, shared by the plugin's skills
  agents/<agent>.md                # optional subagents
  evals/<case>/                    # optional, cases for claude plugin eval
scripts/                           # the validators and their vendored schemas
```

A skill's own `references/` sits inside its directory. Rules that several
skills in one plugin must apply identically go in the plugin-level
`references/` instead, which a skill reads at `../../references/<topic>.md`;
`plugins/pr` does this for commit messages and pull request bodies.

## Adding a plugin

Write and test the skill itself with Anthropic's `skill-creator` skill. It does
not know this repository, so the rules below win where the two differ.

Create `plugins/<name>/.claude-plugin/plugin.json` with `$schema`,
`name` matching the directory, `version`, and `description`, add the skills
under `skills/<skill>/SKILL.md`, then register the plugin in
`marketplace.json`. Add a skill to an existing plugin when it is a sibling of
the skills already there.

In each `SKILL.md`, `name` must match the skill's directory, and every
`metadata` value must be a quoted string.

Put test cases in `plugins/<plugin>/evals/`, not in the skill's own directory
where `skill-creator` puts them. `validate-versions` ignores only the plugin's
`evals/`, so a case anywhere else forces a version bump. Keep `skill-creator`
workspaces and packaged `.skill` files out of commits.

A change to a skill must raise `version` in its `plugin.json`, because installed
copies update only when the version does. Set `metadata.version` in each of the
plugin's `SKILL.md` files to match.

Run its [evals](#evals) first. Release with `claude plugin tag`, which checks that `plugin.json` and the
marketplace entry agree before creating the tag.

## Validation

Tooling comes from nixpkgs, pinned by `devenv.lock`. Inside `devenv shell`:

```sh
validate            # marketplace manifest and every plugin directory
validate-manifests  # the same manifests against the published schemas
validate-skills     # every SKILL.md against the Agent Skills spec
validate-versions   # every changed plugin raises its version
audit-workflows     # audit the GitHub Actions workflows with zizmor
```

`devenv test` runs the four validate scripts.

The four validate scripts check different things:

- `validate` runs `claude plugin validate` on the marketplace root, which reads
  only the manifests, and then on each plugin directory, which also reads each
  `SKILL.md`.
- `validate-manifests` checks the manifests against the
  [marketplace](https://www.schemastore.org/claude-code-marketplace.json) and
  [plugin](https://www.schemastore.org/claude-code-plugin-manifest.json)
  JSON Schemas, the ones editors use, and adds the cross-file rules no schema
  can express: registered sources exist, names match their directories, and no
  plugin directory is left unregistered. On the root,
  `claude plugin validate` walks only the plugins the marketplace lists, so an
  unregistered directory is invisible to it.
- `validate-skills` checks each skill against the Agent Skills format rules.
- `validate-versions` compares each plugin with the merge base with
  `origin/main`, or with the previous commit on a push to `main`. It ignores
  each plugin's own `evals/` directory, and fails when a plugin changed and its
  version did not go up.

`validate-manifests` and `validate-skills` run the checkers in `scripts/`. The
schemas are vendored under `scripts/schemas/` because the schemastore URLs are
unversioned; refresh them with the commands in `scripts/validate_manifests.py`,
run from the repository root.

CI runs these same scripts, with devenv installed from the nixpkgs revision in
`devenv.lock`. All four validate scripts run on pull requests and
pushes to `main`; `audit-workflows` runs only when a workflow or `devenv.lock` changes,
and in CI it gets a token, so it can run online audits a local run skips.

## Evals

Before releasing a skill change, run its cases inside `devenv shell`:

```sh
evaluate                                      # every plugin that differs from origin/main
evaluate pr                                   # one plugin
evaluate pr --case 'approved*' --runs 1 --ablation none   # one quick look
```

Each case runs three times with the plugin and three times without it. Keep a change only if `WITH`
holds up against `main`, and cut a rule when `Δ` shows Claude does as well without it.

Every run is a real model call on the account that `claude` is signed in to, so CI does not run
this. The script uses the `opus` model with a `sonnet` judge, stops starting runs at an estimated 20
US dollars per plugin, and fails when a case scores below 0.8. Any `claude plugin eval` flag after
the plugin names overrides these.

On Linux the script keeps each run in `~/.cache/plugin-evals`, because the eval sandbox makes a
workspace under `/tmp` read-only and every case that writes a file then fails.

With `focus: trace` a judge sees only the first and last 12 messages, so it misses most of a run.
Point an `llm` grader at `last_message` to check the reply. To check what a run did, point it at
a file such as `state.txt` or `calls.log`, which the fixtures write, or use a grader that needs no
judge.

The `pr` cases also need `betterleaks` and the gh-stack extension installed.
