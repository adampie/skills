{ pkgs, ... }:
{
  packages = [
    pkgs.claude-code
    pkgs.uv
    pkgs.python3
    pkgs.zizmor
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
      exec = ''cd "$DEVENV_ROOT" && uv run plugins/upskill/skills/upskill/scripts/validate_manifests.py .'';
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
        uv run plugins/upskill/skills/upskill/scripts/validate_skill.py $skills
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
