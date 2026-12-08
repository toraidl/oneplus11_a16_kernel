#!/usr/bin/env bash
# Fail closed: never report ABI/ELF checks as passed when Kbuild made no .ko.
set -euo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
ko="$here/artifacts/module-scratch/fx3_oplus_gauge.ko"
ev="$here/evidence"

if [[ ! -f "$ko" ]]; then
	cat > "$ev/module-verify-checks.txt" <<'EOF'
GATE FAILED: no gauge .ko exists; Kbuild stopped in C compilation before modpost.
ELF/architecture: NOT RUN
vermagic: NOT RUN
CFI/ThinLTO linked artifact: NOT RUN (compile command flags observed; no gauge link)
strict modpost: NOT RUN for the gauge module
kernel import symbols and CRCs: 0 checked; no gauge artifact
module_layout CRC: NOT CHECKED
module exports: 0 checked; no gauge artifact
symbol namespaces: NOT CHECKED
module aliases/dependencies/firmware: NOT CHECKED
probe reachability at ELF level: NOT CHECKED
EOF
	for file in module-modinfo.txt module-nm-all.txt module-nm-undefined.txt \
		module-readelf-header.txt module-file.txt module-sha256.txt \
		modprobe-show-modversions.txt module-crc-comparison.txt module-exports.txt; do
		cat > "$ev/$file" <<EOF
NOT PRODUCED: $ko is absent because strict Kbuild failed before object compilation completed.
EOF
	done
	cat > "$ev/verify-command.log" <<EOF
verification_status=NOT_RUN
reason=gauge object compilation failed before an ELF module was linked
artifact=$ko
EOF
	cat "$ev/module-verify-checks.txt"
	exit 2
fi

modinfo "$ko" > "$ev/module-modinfo.txt"
llvm-nm -a "$ko" > "$ev/module-nm-all.txt"
llvm-nm -u "$ko" > "$ev/module-nm-undefined.txt"
readelf -h "$ko" > "$ev/module-readelf-header.txt"
file "$ko" > "$ev/module-file.txt"
modprobe --show-modversions "$ko" > "$ev/modprobe-show-modversions.txt"
modprobe --show-exports "$ko" > "$ev/module-exports.txt"
sha256sum "$ko" > "$ev/module-sha256.txt"

cat > "$ev/module-verify-checks.txt" <<'EOF'
ELF/architecture, vermagic, strict modpost, symbol CRC, exports, namespaces,
aliases, dependencies, and probe reachability require the independent parser
and pinned output comparisons. This script invocation collected the raw files.
EOF
printf 'raw ELF/module metadata collected; run the report-specific verifier before claiming PASS\n'
