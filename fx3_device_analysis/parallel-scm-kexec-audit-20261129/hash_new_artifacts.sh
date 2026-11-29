#!/bin/sh
# Compute SHA-256 for the new artifacts in this directory.
# This session had no shell, so the new-file hashes were not generated and are
# not fabricated. Run this after the final review/edit and keep the output as
# SHA256SUMS.txt.
set -eu
cd "$(dirname "$0")"
find . -type f \
  ! -name 'SHA256SUMS.txt' \
  ! -name 'SHA256SUMS.inputs.txt' \
  ! -name 'hash_new_artifacts.sh' \
  -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt
cat SHA256SUMS.txt
