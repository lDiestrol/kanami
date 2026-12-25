#!/usr/bin/env bash
# Bootstrap only in a fresh, writable engineering directory.
set -euo pipefail
export PIP_CONFIG_FILE=/dev/null

toolchain=${1:?Specify a new toolchain directory}
mkdir -- "$toolchain"
python -m venv "$toolchain/venv"
pip=("$toolchain/venv/bin/python" -m pip --isolated --disable-pip-version-check)
cat > "$toolchain/frontend.txt" <<'REQ'
uv==0.13.15 --hash=sha256:58264a947daa2a6da71cd7d63542c0cb3369e70aec905fa13d936d7c67c93b28
REQ
cat > "$toolchain/backend.txt" <<'REQ'
uv-build==0.11.32 --hash=sha256:a9c64f4139a05fa45a38f2a646e130b9b79fdd1110de5c54218b378100ae4d9d
REQ
"${pip[@]}" install --index-url https://pypi.org/simple --no-cache-dir \
  --require-hashes --only-binary=:all: --no-deps -r "$toolchain/frontend.txt"
"${pip[@]}" download --index-url https://pypi.org/simple --no-cache-dir \
  --require-hashes --only-binary=:all: --no-deps -r "$toolchain/backend.txt" \
  -d "$toolchain/backend"
"$toolchain/venv/bin/python" --version
"${pip[@]}" --version
"$toolchain/venv/bin/uv" --version
