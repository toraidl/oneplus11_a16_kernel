#!/usr/bin/env bash
# v2.7 verification: v2.6 package + per-child q6core markers + post-populate
# all-kmsg capture (sscrpcd filtered).  Every gate must be green.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
LLVM=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objdump

bash -n build-q6-dlkm-v2.7.sh
bash -n providers/build.sh
bash -n tools/run-capture-validation-v27.sh
python3 -c "import ast; ast.parse(open('pack-combined-v27.py').read())"
python3 -c "import ast; ast.parse(open('tools/check-capture-validation-v27.py').read())"
[[ $(find ko -maxdepth 1 -name '*.ko' | wc -l) -eq 32 ]]
rg -q 'MODPOST .*Module.symvers' logs/strict-modules-build.log
! rg -q 'ERROR: modpost|undefined!' logs/strict-modules-build.log
[[ $(modinfo -F vermagic ko/q6_dlkm.ko) == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
[[ $(modinfo -F depends ko/q6_dlkm.ko) == 'mhi,q6_notifier_dlkm,qcom_apr,snd_event_dlkm' ]]
# PDR UNINIT guard preserved from v2.3 byte-identically.
[[ $(modinfo -F vermagic ko/q6_pdr_dlkm.ko) == '5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64' ]]
[[ $(modinfo -F depends ko/q6_pdr_dlkm.ko) == 'pdr_interface' ]]
strings ko/q6_pdr_dlkm.ko > logs/q6-pdr-module-strings.txt
rg -q 'FX3E5D9 pdr_uninit_ignored service=%s state=0x%x' logs/q6-pdr-module-strings.txt
# The v2.3 PDR-only staging must not be reused: only q6_dlkm is staged.
rg -q 'cp "\$W/dsp/q6_dlkm.ko" "\$here/ko/q6_dlkm.ko"' build-q6-dlkm-v2.7.sh
! rg -q 'cp "\$W/dsp/q6_pdr_dlkm.ko"' build-q6-dlkm-v2.7.sh

# v2.7 source scope: q6core.c only (plus the new init-v27.c logger).
[[ $(grep -c '^+++ ' source-delta-v27.patch) -eq 1 ]]
rg -q '^\+\+\+ .*q6core\.c' source-delta-v27.patch
[[ $(grep -c '^+++ ' init-delta-v27.patch) -eq 1 ]]
rg -q '^\+\+\+ .*init-v27\.c' init-delta-v27.patch
# The opaque nested populate is replaced by the strict direct-child loop.
rg -q 'for_each_available_child_of_node\(pdev->dev.of_node, child\)' work/source/dsp/q6core.c
rg -q 'of_platform_device_create\(child, NULL, &pdev->dev\)' work/source/dsp/q6core.c
rg -q 'of_node_set_flag\(pdev->dev.of_node, OF_POPULATED_BUS\)' work/source/dsp/q6core.c
! rg -q 'of_platform_populate\(pdev->dev.of_node, NULL, NULL, &pdev->dev\);' work/source/dsp/q6core.c
rg -q 'q6core_child_enter name=%pOFn' work/source/dsp/q6core.c
rg -q 'q6core_child_exit name=%pOFn dev=%d rc=0' work/source/dsp/q6core.c

# v2.7 ramdisk /init: unchanged bounded layout, new selection rules.
rg -q '#define DISK_BLOCK_COUNT 445U' tools/init-v27.c
rg -q '#define CKP_SLOT_COUNT 64U' tools/init-v27.c
rg -q '#define CKP_MAGIC "FX3CKP01"' tools/init-v27.c
rg -q '#define CKP_HB_MAGIC "FX3HBT01"' tools/init-v27.c
rg -q 'static int ckp_capture_all;' tools/init-v27.c
rg -q 'FX3E5BQ dev_open comm=sscrpcd' tools/init-v27.c
rg -q 'FX3E5D9 populate_enter' tools/init-v27.c
rg -q 'is_sscrpcd_dev_open\(rbuf, \(u32\)n\)' tools/init-v27.c
rg -q 'else if \(ckp_capture_all &&' tools/init-v27.c
rg -q 'persist_checkpoint\(rbuf, \(u32\)n\)' tools/init-v27.c
rg -q 'persist_heartbeat\(rbuf, \(u32\)n\)' tools/init-v27.c
strings work/init-v27 > logs/init-v27-strings.txt
rg -q 'FX3CKP01' logs/init-v27-strings.txt
rg -q 'FX3HBT01' logs/init-v27-strings.txt
rg -q 'FX3E5BQ dev_open comm=sscrpcd' logs/init-v27-strings.txt
rg -q 'FX3E5D9 populate_enter' logs/init-v27-strings.txt
[[ $(stat -c%s work/init-v27) -lt 65536 ]]

# Population worker/CORE markers (q6_dlkm only, markers only).
strings ko/q6_dlkm.ko > logs/q6-dlkm-v27-strings.txt
for m in 'FX3E5D9 populate_setter_accept' 'FX3E5D9 populate_latch_consumed' \
	 'FX3E5D9 core_send opcode=' 'FX3E5D9 core_send_rc' \
	 'FX3E5D9 core_wait_rc' 'FX3E5D9 core_reply' \
	 'FX3E5D9 populate_of_entry' 'FX3E5D9 populate_return rc=' \
	 'FX3E5D9 populate_adsp_up' 'FX3E5D9 q6core_probe avs_up' \
	 'FX3E5D9 q6core_nested_populate_enter' \
	 'FX3E5D9 q6core_nested_populate_return' 'FX3E5D9 child_bind' \
	 'FX3E5D9 q6core_child_enter name=' 'FX3E5D9 q6core_child_exit name='; do
	rg -qF "$m" logs/q6-dlkm-v27-strings.txt
done
# The Kbuild still compiles the canonical APR bus TU in both INTF/VM blocks.
rg -q 'Q6_OBJS \+= q6-apr-bus.o' work/source/dsp/Kbuild
[[ $(grep -c 'Q6_OBJS += q6-apr-bus.o' work/source/dsp/Kbuild) -eq 2 ]]
# No shadow structs / __asm__ aliases remain in the APR shim.
! rg -q '__asm__\("apr_send_pkt"|__asm__\("__apr_driver_register"|__asm__\("apr_driver_unregister"' work/source/dsp/q6-apr-compat.c work/source/dsp/q6-apr-bus.c
! rg -q 'struct q6_native_apr_' work/source/dsp/q6-apr-compat.c work/source/dsp/q6-apr-bus.c
# Canonical header discipline: bus ONLY canonical, compat NEVER canonical.
rg -q '#include <linux/soc/qcom/apr.h>' work/source/dsp/q6-apr-bus.c
! rg -q '#include <linux/soc/qcom/apr.h>' work/source/dsp/q6-apr-compat.c
! rg -q '#include <ipc/apr.h>' work/source/dsp/q6-apr-bus.c
rg -q '#include <ipc/apr.h>' work/source/dsp/q6-apr-compat.c
# Rank-2 forbidden: locking across apr_send_pkt preserved, no unlock-before-send.
rg -q 'mutex_lock\(&q6_apr_lock\);' work/source/dsp/q6-apr-compat.c
rg -q 'ret = q6_apr_bus_send_pkt\(h->adev_dev, buf\);' work/source/dsp/q6-apr-compat.c
! rg -q 'put_device|get_device' work/source/dsp/q6-apr-bus.c
# CFI transition markers must not add function-pointer/type changes in q6_apr_* callbacks.
rg -q 'static int q6_apr_probe\(struct apr_device \*adev\)' work/source/dsp/q6-apr-bus.c
rg -q 'static int q6_apr_callback\(struct apr_device \*adev,' work/source/dsp/q6-apr-bus.c

# MANDATORY OFFLINE CFI PROOF GATE: llvm-objdump, offset-independent.
python3 - <<'PY'
import re, subprocess
from pathlib import Path
llvm = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objdump"
ko = Path("ko/q6_dlkm.ko")
out = subprocess.check_output([llvm, "-dr", str(ko), "--disassemble",
                               "--disassemble-symbols=__cfi_check"], text=True)
ids = set()
lines = out.splitlines()
i = 0
while i < len(lines):
    m = re.search(r'mov\s+x8,\s+#(\d+)\s*$', lines[i])
    if m:
        low = int(m.group(1))
        vals = [low]
        ok = True
        for k in range(1, 4):
            if i+k >= len(lines):
                ok = False
                break
            mk = re.search(r'movk\s+x8,\s+#(\d+),\s+lsl #(\d+)', lines[i+k])
            if not mk:
                ok = False
                break
            vals.append((int(mk.group(1)), int(mk.group(2))))
        if ok:
            v = vals[0]
            for imm, sh in vals[1:]:
                v |= (imm << sh)
            ids.add(v)
            i += 4
            continue
    i += 1
need = {0xa6ff7d7aa39faa30, 0xd0150f4c9621c42a}
gone = {0x1afeeaa186328f58, 0x5938f464871e6245}
assert need <= ids, f"CFI canonical IDs missing: {[hex(x) for x in need-ids]}"
assert not (gone & ids), f"stale shadow IDs present: {[hex(x) for x in gone & ids]}"
syms = subprocess.check_output([llvm, "-t", str(ko)], text=True)
def jt(prefix):
    for line in syms.splitlines():
        parts = line.split()
        if len(parts) >= 6 and parts[-1].startswith(prefix + ".") and parts[-1].endswith(".cfi_jt"):
            return int(parts[0], 16), parts[-1]
    raise AssertionError(f"missing {prefix} .cfi_jt")
rm_addr, rm_name = jt("q6_apr_remove")
cb_addr, cb_name = jt("q6_apr_callback")
assert f".text+0x{rm_addr:x}" in out and f".text+0x{cb_addr:x}" in out, "cfi_jt targets missing"
thunk = subprocess.check_output([llvm, "-dr", str(ko), "--disassemble",
                                 "--disassemble-symbols=" + rm_name + "," + cb_name], text=True)
rel = [l for l in thunk.splitlines() if "R_AARCH64_JUMP26" in l]
assert any("q6_apr_remove." in l for l in rel), "remove thunk target"
assert any("q6_apr_probe." in l for l in rel), "probe thunk target"
assert any("q6_apr_callback." in l for l in rel), "callback thunk target"
for s in ("q6_apr_probe", "q6_apr_remove", "q6_apr_callback"):
    assert s in syms, s
Path("logs/cfi-check-v27.txt").write_text(out)
print(f"CFI GATE PASS: IDs {[hex(x) for x in sorted(need)]}; probe/remove thunk "
      f".text+0x{rm_addr:x} (2 entries), callback thunk .text+0x{cb_addr:x}; shadow absent")
PY

# Single-module delta vs v2.6: exactly q6_dlkm.ko.
python3 - <<'PY'
from pathlib import Path
import hashlib
old = Path('../slice-combined-v2.6/ko')
new = Path('ko')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p.name: sha(p) for p in old.glob('*.ko')}
after = {p.name: sha(p) for p in new.glob('*.ko')}
assert before.keys() == after.keys()
assert {name for name in before if before[name] != after[name]} == {'q6_dlkm.ko'}
print('v2.6 module delta: q6_dlkm.ko only')
PY

# Capture-retention gate: recorded flood + synthetic 520-record stream +
# per-child enters + non-FX3 WARN/oops + interrupted write.
bash tools/run-capture-validation-v27.sh > logs/capture-gate-v27.log 2>&1
rg -q 'CAPTURE RETENTION GATE PASS' logs/capture-gate-v27.log
rg -q 'CAPTURE VALIDATION PASS' logs/capture-gate-v27.log
rg -q 'main ring full: PASS' logs/capture-gate-v27.log
rg -q 'main stream no sequence gaps: PASS' logs/capture-gate-v27.log
rg -q 'entire post-populate sequence recovered from FX3CKP01: PASS' logs/capture-gate-v27.log
rg -q 'recovered checkpoint dump contains every expected line: PASS' logs/capture-gate-v27.log
rg -q '520-record synthetic sequence generated: PASS' logs/capture-gate-v27.log
rg -q 'literal 520-block sscrpcd flood generated: PASS' logs/capture-gate-v27.log
rg -q 'sscrpcd dev_open churn present in the synthetic input: PASS' logs/capture-gate-v27.log
rg -q 'all 11 child-enter markers recovered: PASS' logs/capture-gate-v27.log
rg -q 'fault line recovered: WARNING: CPU:: PASS' logs/capture-gate-v27.log
rg -q 'sscrpcd dev_open excluded from every checkpoint page: PASS' logs/capture-gate-v27.log
rg -qF 'pre-latch untagged line excluded (latch boundary): PASS' logs/capture-gate-v27.log
rg -q 'heartbeat reports the interrupted checkpoint write: PASS' logs/capture-gate-v27.log
rg -q 'boot-ID binding rejects a foreign page: PASS' logs/capture-gate-v27.log

python3 pack-combined-v27.py --verify > logs/verify-script.log 2>&1
rg -q '^VERIFY PASS$' logs/verify-script.log
rg -q 'DT V2 PASS: raw \+ overlay, 9 APR services, UBWC 0x40000000' logs/verify-script.log
rg -q 'RESULT PASS' logs/offline-gate-final.log
rg -q 'ramdisk delta vs v2.6: .*exactly two changed \(init \+ lib/modules/5.15/q6_dlkm.ko\)' logs/verify-script.log
rg -q 'package module delta vs v2.6: q6_dlkm.ko only' logs/verify-script.log
rg -q 'capture-retention evidence: CAPTURE VALIDATION PASS' logs/verify-script.log
rg -q 'kernel Image byte-identical to v2.6 and pinned E5D9 \(94c4cc16\)' logs/verify-script.log
rg -q 'bootconfig readback exactly matches v2.6' logs/verify-script.log
rg -q 'depends/vermagic/exports/export-CRCs/' logs/verify-script.log
rg -q 'CFI IDs 0xa6ff7d7aa39faa30/0xd0150f4c9621c42a present' logs/verify-script.log

sha256sum --strict -c SHA256SUMS
printf '%s\n' 'VERIFY PASS (v2.7 per-child populate markers + post-populate all-kmsg capture, CFI proof, Image identity, DT raw+overlay, bootconfig, offline gate, packed readback, hashes)'
