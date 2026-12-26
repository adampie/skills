set -euo pipefail

python3 "$(dirname "${BASH_SOURCE[0]}")/../fixture.py" secret-in-one-change
