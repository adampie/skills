# Pushing a stack

`gh stack push`, `gh stack submit` and `gh stack sync` force-push every active layer
with `--force-with-lease`. The lease is taken from the remote-tracking ref, and `push`
fetches just before pushing, so the lease always passes: a commit a collaborator pushed
to any layer is overwritten without a warning. The push is atomic since v0.3.0, so a
rejected branch updates nothing, but this case is never rejected.

Before any of the three, fetch and compare each layer with its remote copy:

```bash
git fetch <remote>
for b in <each layer, bottom to top>; do
  git cherry "$b" "<remote>/$b" 2>/dev/null | grep '^+' && echo "^ only on <remote>/$b"
done
```

Silence means safe. A `+` line is a commit on the remote with no equivalent on the local
layer: stop, show it to the user, and let them decide whether to bring it into the layer
with `git cherry-pick` first. Rebased copies of the run's own commits print `-` and pass,
so the check does not get in the way after a rebase. A commit changed while resolving a
conflict can also print `+`; compare it with `git range-diff` before deciding. A layer
with no remote branch yet prints nothing.

Keep the atomic default: never pass `--no-atomic` or set `GH_STACK_NO_ATOMIC`.
