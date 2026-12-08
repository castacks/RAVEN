#!/usr/bin/env bash
set -euo pipefail
extension_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python3 - "$extension_dir" "${1:-raven-robot-tasks.foxe}" <<'PY'
from pathlib import Path
from sys import argv
from zipfile import ZIP_DEFLATED, ZipFile

source = Path(argv[1])
artifact = Path(argv[2]).resolve()
with ZipFile(artifact, "w", compression=ZIP_DEFLATED) as archive:
    archive.write(source / "package.json", "package.json")
    archive.write(source / "extension.js", "dist/extension.js")
print(artifact)
PY
