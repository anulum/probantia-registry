#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# PROBANTIA-REGISTRY — Semgrep rules, tested and applied
#
# First each local rule must find its planted violation and admit the planted safe form. Then every tracked Python file
# must be free of findings. The container is selected by digest and has no network, a read-only file system and
# read-only inputs. Given directories in a Git checkout, Semgrep leaves out the tests by default; so the files are named
# one by one, and the number it reports as scanned must equal their number. The version it reports must be the one that
# workflow-provenance.json records for the image.
set -euo pipefail

IMAGE=semgrep/semgrep@sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$ROOT/.tool-cache/semgrep
mkdir -p "$WORK"
USER_ID=$(id -u)
GROUP_ID=$(id -g)

contained() {
  docker run --rm --network none --read-only --tmpfs /tmp --user "$USER_ID:$GROUP_ID" \
    -e HOME=/tmp -e SEMGREP_ENABLE_VERSION_CHECK=0 -e SEMGREP_SEND_METRICS=off \
    -v "$ROOT:/src:ro" -w /src "$IMAGE" "$@"
}

cat > "$WORK/house.py" <<'PLANTED'
import os, pickle, subprocess, tempfile, yaml

# ruleid: no-shell-true
subprocess.run("ls", shell=True)
# ok: no-shell-true
subprocess.run(["ls"], check=False)
# ruleid: no-eval-or-exec
eval("1")
# ruleid: no-eval-or-exec
exec("1")
# ruleid: no-unsafe-yaml-load
yaml.load("a: 1")
# ok: no-unsafe-yaml-load
yaml.load("a: 1", Loader=yaml.SafeLoader)
# ruleid: no-pickle
pickle.load(open("x", "rb"))
# ruleid: no-pickle
pickle.loads(b"")
# ruleid: no-insecure-temp-name
tempfile.mktemp()
# ok: no-insecure-temp-name
tempfile.mkstemp()
# ruleid: no-os-system
os.system("ls")
PLANTED
contained semgrep scan --test --metrics off --config .semgrep.yml .tool-cache/semgrep/house.py

cd "$ROOT"
git ls-files -z -- '*.py' > "$WORK/files"
mapfile -d '' -t FILES < "$WORK/files"
test "${#FILES[@]}" -gt 0
contained semgrep scan --oss-only --config .semgrep.yml --error --metrics off --disable-version-check \
  --json -- "${FILES[@]}" > "$WORK/findings.json"
python3 -I - "$WORK/findings.json" "${#FILES[@]}" workflow-provenance.json <<'COUNT'
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
recorded = json.load(open(sys.argv[3], encoding="utf-8"))["semgrep_image"]["version"]
if report["version"] != recorded:
    raise SystemExit(f"semgrep {report['version']} ran, but workflow-provenance.json records {recorded}")
scanned, expected = len(report["paths"]["scanned"]), int(sys.argv[2])
if scanned != expected or report["errors"]:
    raise SystemExit(f"semgrep scanned {scanned} of {expected} files with {len(report['errors'])} errors")
print(f"semgrep: no finding in {scanned} files")
COUNT
