{ lib, pkgs, ... }:
{
  packages = [
    pkgs.claude-code
    pkgs.uv
    pkgs.python3
    pkgs.zizmor
  ]
  ++ lib.optionals pkgs.stdenv.hostPlatform.isLinux [
    pkgs.bubblewrap
    pkgs.socat
  ];

  env.UV_PYTHON_DOWNLOADS = "never";

  scripts = {
    validate = {
      description = "Validate the marketplace and every plugin directory";
      exec = ''
        set -eu
        cd "$DEVENV_ROOT"
        claude plugin validate . --strict
        for plugin in plugins/*/; do
          claude plugin validate "$plugin" --strict
        done
      '';
    };
    validate-manifests = {
      description = "Validate the manifests against the published JSON Schemas";
      exec = ''cd "$DEVENV_ROOT" && uv run scripts/validate_manifests.py .'';
    };
    validate-skills = {
      description = "Validate every SKILL.md against the Agent Skills format rules";
      exec = ''
        set -eu
        cd "$DEVENV_ROOT"
        skills=$(find plugins -mindepth 3 -maxdepth 3 -type d -path 'plugins/*/skills/*' | sort)
        if [ -z "$skills" ]; then
          echo "no skills found under plugins/*/skills/" >&2
          exit 1
        fi
        # shellcheck disable=SC2086
        uv run scripts/validate_skill.py $skills
      '';
    };
    validate-versions = {
      description = "Check that every changed plugin raises its version";
      exec = ''
        set -eu
        cd "$DEVENV_ROOT"
        if ! base=$(git merge-base origin/main HEAD); then
          echo "no merge base with origin/main; fetch its full history first" >&2
          exit 1
        fi
        if [ "''${GITHUB_EVENT_NAME:-}" = push ]; then
          base=$(git rev-parse HEAD^1)
        fi
        version() {
          python3 -c 'import json, sys; print(json.load(sys.stdin)["version"])'
        }
        failed=0
        for plugin in plugins/*/; do
          manifest="''${plugin}.claude-plugin/plugin.json"
          [ -f "$manifest" ] || continue
          git cat-file -e "$base:$manifest" 2>/dev/null || continue
          tracked=$(git diff --name-only "$base" -- "$plugin" ":(exclude,glob)''${plugin}evals/**")
          untracked=$(git ls-files --others --exclude-standard -- "$plugin" ":(exclude,glob)''${plugin}evals/**")
          [ -n "$tracked$untracked" ] || continue
          old=$(git show "$base:$manifest" | version)
          new=$(version < "$manifest")
          if [ "$old" = "$new" ] || ! printf '%s\n' "$old" "$new" | sort -VC; then
            echo "$manifest: the plugin changed, so its version must be above $old, not $new" >&2
            failed=1
          fi
        done
        exit "$failed"
      '';
    };
    evaluate = {
      description = "Run the evals of changed or named plugins, with paid model calls";
      exec = ''
        cd "$DEVENV_ROOT" || exit 1
        names=()
        while [ $# -gt 0 ] && [ "''${1#-}" = "$1" ]; do
          names+=("$1")
          shift
        done
        if [ ''${#names[@]} -eq 0 ]; then
          base=$(git merge-base origin/main HEAD) || exit 1
          for dir in plugins/*/; do
            changed=$(git diff --name-only "$base" -- "$dir" && git ls-files --others --exclude-standard -- "$dir") || exit 1
            [ -z "$changed" ] || names+=("$(basename "$dir")")
          done
        fi
        if [ ''${#names[@]} -eq 0 ]; then
          echo "No plugin differs from origin/main. Name one to evaluate it anyway."
          exit 0
        fi
        if [ "$(uname)" = Linux ]; then
          export TMPDIR="''${XDG_CACHE_HOME:-$HOME/.cache}/plugin-evals"
          mkdir -p "$TMPDIR" || exit 1
        fi
        failed=0
        for name in "''${names[@]}"; do
          dir=plugins/$name
          cases=$(find "$dir/evals" -name prompt.md 2>/dev/null)
          if [ -z "$cases" ]; then
            echo "$name: no cases in $dir/evals" >&2
            failed=1
            continue
          fi
          grants=()
          for tool in Bash Edit WebFetch WebSearch Write; do
            if grep -rqE --include=prompt.md "^allowed_tools:.*\b$tool\b" "$dir/evals"; then
              grants+=("$tool")
            fi
          done
          [ ''${#grants[@]} -eq 0 ] || grants=(--allow-tools "''${grants[@]}")
          echo "== $name"
          claude plugin eval "$dir" --trust-plugin --scaffold --no-publish \
            --concurrency 4 --model opus --judge-model sonnet --threshold 0.8 --max-cost-usd 20 "''${grants[@]}" "$@" || failed=1
        done
        exit "$failed"
      '';
    };
    audit-workflows = {
      description = "Audit the GitHub Actions workflows for security issues";
      exec = ''cd "$DEVENV_ROOT" && zizmor .github/workflows/'';
    };
  };

  enterTest = ''
    validate
    validate-manifests
    validate-skills
    validate-versions
  '';
}
