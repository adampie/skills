set -euo pipefail

python3 "$(dirname "${BASH_SOURCE[0]}")/../fixture.py" collaborator-commit-on-branch
