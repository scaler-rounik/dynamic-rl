#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# The judge's Codex config. Without it the judge's file tools fail and every
# criterion silently scores "no". shared/rewardkit/run.sh does this; grade.py
# does not, and the bench runner used to provide it.
export CODEX_HOME="${REWARDKIT_CODEX_HOME:-/tmp/harbor-rewardkit-codex}"
mkdir -p "$CODEX_HOME"
printf '%s\n' \
  'approval_policy = "never"' \
  'sandbox_mode = "danger-full-access"' \
  'model_reasoning_effort = "high"' \
  > "$CODEX_HOME/config.toml"

# grade.py shells `uvx` directly and aborts the whole grade if it is absent
# (run.sh bootstraps uv; grade.py does not). The agent image ships neither uvx
# nor pip, so this is the checksum-pinned urllib installer lifted verbatim from
# shared/rewardkit/run.sh. No-op when uvx is already on PATH.
export PATH="${HOME}/.local/bin:${PATH}"
if ! command -v uvx >/dev/null 2>&1; then
  python3 - "${HOME}/.local/bin" <<'PY'
import hashlib
import io
import platform
import shutil
import sys
import tarfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


version = "0.11.29"
targets = {
    "x86_64": (
        "x86_64-unknown-linux-musl",
        "46711858adb2a3acaa9cee00f9060688ad1fd5706aecc005b96a6a7f285a00b7",
    ),
    "amd64": (
        "x86_64-unknown-linux-musl",
        "46711858adb2a3acaa9cee00f9060688ad1fd5706aecc005b96a6a7f285a00b7",
    ),
    "aarch64": (
        "aarch64-unknown-linux-musl",
        "593d79a797ece3f1dfaaf3e0a973263422a135d9262c7dbc6cd75d9c11acc0b4",
    ),
    "arm64": (
        "aarch64-unknown-linux-musl",
        "593d79a797ece3f1dfaaf3e0a973263422a135d9262c7dbc6cd75d9c11acc0b4",
    ),
}
machine = platform.machine().lower()
if platform.system() != "Linux" or machine not in targets:
    raise SystemExit(
        f"Unsupported uv installation platform: {platform.system()}/{machine}"
    )

target, expected_digest = targets[machine]
archive_name = f"uv-{target}.tar.gz"
url = (
    "https://github.com/astral-sh/uv/releases/download/"
    f"{version}/{archive_name}"
)
request = Request(url, headers={"User-Agent": "dreamliner-subjective-benchmark/1.0"})

try:
    with urlopen(request, timeout=60) as response:
        archive_data = response.read()
except (OSError, URLError) as error:
    raise SystemExit(f"Failed to download uv {version}: {error}") from None

actual_digest = hashlib.sha256(archive_data).hexdigest()
if actual_digest != expected_digest:
    raise SystemExit(
        f"Checksum mismatch for {archive_name}: "
        f"expected {expected_digest}, got {actual_digest}"
    )

bin_dir = Path(sys.argv[1])
bin_dir.mkdir(parents=True, exist_ok=True)

try:
    with tarfile.open(fileobj=io.BytesIO(archive_data), mode="r:gz") as archive:
        for executable in ("uv", "uvx"):
            matches = [
                member
                for member in archive.getmembers()
                if member.isfile() and Path(member.name).name == executable
            ]
            if len(matches) != 1:
                raise SystemExit(
                    f"Expected exactly one {executable} in {archive_name}"
                )
            extracted = archive.extractfile(matches[0])
            if extracted is None:
                raise SystemExit(f"Could not extract {executable} from {archive_name}")
            destination = bin_dir / executable
            with extracted, destination.open("wb") as output:
                shutil.copyfileobj(extracted, output)
            destination.chmod(0o755)
except (OSError, tarfile.TarError) as error:
    raise SystemExit(f"Failed to install uv {version}: {error}") from None
PY
fi
export PATH="${HOME}/.local/bin:${PATH}"

# The agent image ships no codex; the agent adapter installs it from the
# shared/codex mount. If it is absent the judge tries to install its own and
# fails on the missing curl, three retries and ~105s later. Same guard run.sh
# uses, so the real cause is named immediately.
if [ -s "${HOME}/.nvm/nvm.sh" ]; then . "${HOME}/.nvm/nvm.sh"; fi
command -v codex >/dev/null 2>&1 || {
  echo "codex CLI missing from main - the agent adapter must install it from shared/codex" >&2
  exit 1
}

exec python3 "$SCRIPT_DIR/grade.py" --tests-dir "$SCRIPT_DIR"
