#!/bin/sh
# Reviewable reproduction recipe for the controlled same-path pair. This file is
# documentation of the exact private offline sequence; it was not executed under
# this name as a single unattended driver, and it performs no device operation.
set -eu
TASK=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129
SRC=$TASK/builds/src-controlled

# 1. Read-only shared-input snapshot and private real-file source copy.
python3 $TASK/scripts/snapshot_shared.py scan $TASK/evidence/shared-pre-snapshot.jsonl
python3 $TASK/scripts/prepare_controlled_source.py

# 2. Exact embedded IKCONFIG; never shared common/.config and never gki_defconfig.
$TASK/scripts/run-olddefconfig.sh "$SRC" $TASK/logs/olddefconfig.log

# 3. First controlled core build: unpatched baseline.
$TASK/scripts/build-kernel-controlled.sh "$SRC" $TASK/logs/baseline-build.log baseline
python3 $TASK/scripts/capture_build_state.py baseline

# 4. Same absolute source path, only reviewed 0002 PHY patch.
(cd "$SRC" && patch -p1 --no-backup-if-mismatch < $TASK/patches/0002-usb-phy-capability-aware-charger-cables.patch)
cc -O2 -Wall -I$TASK/hosttest/include $TASK/hosttest/test_phy_extcon.c "$SRC/drivers/usb/phy/phy.c" -o $TASK/hosttest/out/test_phy_extcon
$TASK/hosttest/out/test_phy_extcon

# 5. Second controlled core build: incremental patched build, same path/config/toolchain/metadata.
# build-kernel-controlled.sh explicitly rewrites only the private .version counter to 3
# before each independent final link so both produced compile.h files are version #4.
$TASK/scripts/build-kernel-controlled.sh "$SRC" $TASK/logs/patched-build.log patched
python3 $TASK/scripts/capture_build_state.py patched

# 6. Offline audits/packages. No prepare/boot/device operation.
python3 $TASK/scripts/compare_controlled_builds.py
python3 $TASK/scripts/compare_critical_ir.py
python3 $TASK/scripts/build_controlled_boot_packages.py
python3 $TASK/scripts/snapshot_shared.py scan $TASK/evidence/shared-post-snapshot.jsonl
python3 $TASK/scripts/snapshot_shared.py compare $TASK/evidence/shared-pre-snapshot.jsonl $TASK/evidence/shared-post-snapshot.jsonl $TASK/evidence/shared-pre-post-compare.json

# 7. Offline audit commands that were run individually (not part of the build driver).
#    Frozen reference evidence is read-only outside this task directory.
FROZEN=/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/frozen
PEER=/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/source/kernel/peer-Module.symvers
CAND=/home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/candidate/initramfs-kcap.cpio.gz
# 7a. symvers: frozen-vs-baseline, frozen-vs-patched, baseline-vs-patched
python3 $TASK/scripts/compare_symvers.py $FROZEN/critical-artifacts/Module.symvers $TASK/builds/baseline-artifacts/Module.symvers > $TASK/evidence/frozen-vs-baseline-symvers.json
python3 $TASK/scripts/compare_symvers.py $FROZEN/critical-artifacts/Module.symvers $TASK/builds/patched-artifacts/Module.symvers > $TASK/evidence/frozen-vs-patched-symvers.json
python3 $TASK/scripts/compare_symvers.py $TASK/builds/baseline-artifacts/Module.symvers $TASK/builds/patched-artifacts/Module.symvers > $TASK/evidence/baseline-vs-patched-symvers.json
# 7b. 32-module import-CRC audit, once per arm (candidate CPIO payload, same modules both arms)
python3 $TASK/scripts/audit_module_abi.py "$CAND" --kernel-image $TASK/builds/baseline-artifacts/arch_arm64_boot_Image --kernel-symvers $TASK/builds/baseline-artifacts/Module.symvers --peer-symvers "$PEER" --report $TASK/evidence/baseline-32module-abi-audit.json
python3 $TASK/scripts/audit_module_abi.py "$CAND" --kernel-image $TASK/builds/patched-artifacts/arch_arm64_boot_Image --kernel-symvers $TASK/builds/patched-artifacts/Module.symvers --peer-symvers "$PEER" --report $TASK/evidence/patched-32module-abi-audit.json
# 7c. frozen kbuild .cmd records vs captured baseline/patched .cmd records
python3 $TASK/scripts/compare_frozen_cmds.py
# 7d. classify every changed output (reads the diff JSON written in step 6)
python3 $TASK/scripts/classify_output_diff.py
