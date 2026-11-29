# Offline reproduction commands

All commands are host-only and confined writes to this R1 directory. Do not run device commands. Do not run `reviewed_run.py` except with `--help` unless separately authorized by root.

```sh
R=/home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129

# Input tree snapshots and proof
python3 "$R/scripts/tree_snapshot.py" \
  /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled \
  "$R/snapshots/src-controlled-pre.jsonl"
# ... after all build work ...
python3 "$R/scripts/tree_snapshot.py" \
  /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled \
  "$R/snapshots/src-controlled-post.jsonl"
python3 "$R/scripts/compare_snapshots.py" \
  "$R/snapshots/src-controlled-pre.jsonl" \
  "$R/snapshots/src-controlled-post.jsonl" \
  "$R/evidence/src-controlled-tree-comparison.json"

# Private controlled tree copy used for the external module build
mkdir -p "$R/work/kernel-controlled"
rsync -a --safe-links --exclude='/.git' \
  /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled/ \
  "$R/work/kernel-controlled/"
# Restore the one inside-tree selftests symlink omitted by rsync --safe-links if necessary:
# tools/testing/selftests/powerpc/primitives/asm/asm-compat.h

# Exact vendor input assembly and filtered peer symvers
python3 "$R/scripts/setup_module_build.py"

# Build; repeat from a fresh copy at the same path for byte reproducibility
cp -a "$R/work/module-src" "$R/work/build1"
"$R/scripts/run_module_build.sh" "$R/work/build1"

# Strict rebuilt-module ABI/binary/reproducibility audit
python3 "$R/scripts/audit_rebuilt_modules.py"

# Stage-A R1 package, second package reproducibility run, strict 34-module ABI audit,
# closure/order audit, boot-v2 readback and newc diff
python3 "$R/scripts/package_r1.py"

# Inspection only; never a device operation
python3 "$R/builder/reviewed_run.py" --help
```

Useful evidence files:

- `evidence/module-input-provenance.json`
- `evidence/rebuilt-module-audit.json`
- `candidate/module-abi-audit.json`
- `evidence/module-load-order-closure.json`
- `candidate/newc-readback-diff-vs-stagea.json`
- `candidate/build-provenance.json`
- `evidence/src-controlled-tree-comparison.json`
- `logs/reviewed-run-help.txt`
