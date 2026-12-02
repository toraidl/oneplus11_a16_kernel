# E5ao solution — coordinated cold DSI takeover

## Decision

Build one temporary `fastboot boot` candidate from the E5al base with these
four payload changes:

| Component | Exact full file | SHA-256 | Action |
|---|---|---|---|
| `msm_drm.ko` | [0001-msm-drm-quiesce-firmware-command-route.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/0001-msm-drm-quiesce-firmware-command-route.patch) | `9487b5ecc5ed96b27ac8249a08e843b816bc24834919b8ff6904711e7f80c6c5` | Apply to a copy of the E5t display source; rebuild `msm_drm.ko`. |
| `dispcc-sm8250.ko` | [0002-dispcc-kona-release-dsi0-handoff-votes.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/0002-dispcc-kona-release-dsi0-handoff-votes.patch) | `c1b63bfd0480c65fd053c8c2dd78a8f1254a25c4cc80dc273ab3821f630ccfa5` | Apply to a copy of the Stage A clocks; rebuild. The expected output is the E5an module `3c66d376...`. |
| `fx3-drm-test` | [fx3-drm-test.c](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/fx3-drm-test.c) | `bf5e063a212535be3471bb47df45ad1f4b972a22931c8331b8b536d13bef2efe` | Full replacement helper: Sol cold-bind discovery/guard/A-only logic plus per-clock `clk_rate` reads. |
| module option | [modules.options.append](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/modules.options.append) | `d50edfa1f4f2d3bf83164d2876a863016dd8bcc2736af117cc183773fe722a3e` | Append `options msm_drm fx3_cold_takeover=1`. |

[verify-members.py](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/verify-members.py)
is the strict newc gate: it fails unless exactly those four records differ from
the E5al base and every other record is byte-identical.
[patches/SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/SHA256SUMS)
pins the staged files.

The helper provenance is explicit: the full `fx3-drm-test.c` above is Sol's
cold-takeover helper (upstream hash
`bf9a19faa9c79597924ceedcdee20fc4113cdb563d1a46298bc699a112b35969`) plus
[0003-helper-read-clock-rates.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/0003-helper-read-clock-rates.patch)
(hash `b3167b07d428d39d45b61a605f0f8d6bcf926ecb9091505af58a36bbfbdb1cb4`).
The small rate-read delta is:

```diff
--- a/fx3-drm-test.c
+++ b/fx3-drm-test.c
@@ -471,14 +471,17 @@
 	for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
-		char path[128], prep[32], enable[32];
-		int prc, erc;
+		char path[128], prep[32], enable[32], rate[32];
+		int prc, erc, rrc;
 
 		snprintf(path, sizeof(path), "clk/%s/clk_prepare_count", names[i]);
 		prc = read_text_at(dbg_fd, path, prep, sizeof(prep));
 		snprintf(path, sizeof(path), "clk/%s/clk_enable_count", names[i]);
 		erc = read_text_at(dbg_fd, path, enable, sizeof(enable));
-		mark("clock_count phase=%s clk=%s prepare=%ld enable=%ld prepare_errno=%d enable_errno=%d",
-		     phase, names[i], prc ? -1 : strtol(prep, NULL, 10),
-		     erc ? -1 : strtol(enable, NULL, 10), prc, erc);
+		snprintf(path, sizeof(path), "clk/%s/clk_rate", names[i]);
+		rrc = read_text_at(dbg_fd, path, rate, sizeof(rate));
+		mark("clock_count phase=%s clk=%s rate=%ld prepare=%ld enable=%ld rate_errno=%d prepare_errno=%d enable_errno=%d",
+		     phase, names[i], rrc ? -1 : strtol(rate, NULL, 10),
+		     prc ? -1 : strtol(prep, NULL, 10),
+		     erc ? -1 : strtol(enable, NULL, 10), rrc, prc, erc);
 	}
 }
```

Do **not** use the E5am takeover helper or
`0002-helper-takeover-disable-then-enable.patch`. This test must start from an
inactive KMS route and must not perform the old off/500 ms/A sequence.

There is no DTB, kernel Image, init shim, slot, vbmeta, or verity change. Keep
the E5s DTB and its borrowed identity mapping.

## What the msm_drm patch does

The full 14-file diff is in
[0001-msm-drm-quiesce-firmware-command-route.patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5ao-ergo-analysis-20261202/patches/0001-msm-drm-quiesce-firmware-command-route.patch)
(15,302 bytes; every hunk is present, not an abbreviated snippet).
Its functional pieces are:

- `sde_kms.c`: opt-in `fx3_cold_takeover` module parameter; bind-time
  `sde_kms_fx3_cold_takeover()`; block `sde_kms_commit()` until the cold DSI
  path has completed.
- `sde_rm.c/.h`, `sde_hw_ctl.c/.h`: validate CTL1/INTF1, one command route,
  two LMs and two DSCs; disable INTF/PP autorefresh, drain, reset CTL, clear
  blend/INTF/DSC/flush state, and read it back.
- `dsi_display.c/.h`, `dsi_phy_hw_v4_0.c`, `dsi_catalog.h`: rate-preserving
  inherited link vote, controller soft reset, link drop, and a powered read of
  the v4 PHY PLL enable bit. Require `pll_on=0` before publishing an inactive
  KMS route. The borrowed splash mapping remains domain-owned.
- `dsi_drm.c`: set `fx3_cold_ready` only after `dsi_display_enable()` succeeds;
  suppress bridge post-enable on the guarded cold path until then.
- `dsi_ctrl.c`, `dsi_ctrl_hw_cmn.c`, `dsi_panel.c`, `sde_connector.c`: first
  link-rate, stream, raw FIFO, panel-reset, PPS and delayed-status markers.

The dispcc patch is the same four-branch `CLK_DONT_HOLD_STATE` change tested
in E5an. It is included so the explicit link drop can reach the last
unprepare; it is not being represented as a standalone first-frame fix.

## Source-of-truth warning

The Sol directory's `SHA256SUMS` lists `6b7d3dcf...` for its msm_drm patch,
but the current file hashes to `9487b5ec...`. The copy in this directory is
the current file and its dry-run applies cleanly to the pinned E5t source.
Do not mix the old manifest line with this file. The patch has not been
compiled or booted; that is a required gate below, not a completed result.

## Build inputs and pre-build checks

Run from `/home/bruce/kernel_build/fx3_device_analysis`. The recipe writes
only under this E5ao directory. Use a fresh staging area if `src/` or `work/`
already exists from a prior attempt.

```bash
set -euo pipefail
R=$PWD/review-e5ao-ergo-analysis-20261202
A=$PWD/review-e5al-legacy-setcrtc-20261202
E=$PWD/review-e5t-dsi-build-20261202
C=$PWD/review-r47msg-display-stagea-20261202
B=$PWD/review-r47-qseecom-module-20261201
K=$PWD/review-r47m-qseecomd-20261202
U=$PWD/review-e5af-drm-vblank-20261202
P=$PWD/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$PWD/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang
base=$A/work/initramfs-e5al.cpio.gz
image=$R/E5ao-cold-takeover.img
ramdisk=$R/work/initramfs-e5ao.cpio.gz
export TMPDIR=$R/work/tmp
export PYTHONDONTWRITEBYTECODE=1

sha256sum -c <<EOF_HASH
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  $A/E5al-legacy-setcrtc.img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  $base
cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c  $E/msm_drm.ko
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  $C/dispcc-sm8250.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $E/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
EOF_HASH

# Verify the staged patch files before using them.
( cd "$R/patches" && sha256sum -c SHA256SUMS )
```

## Stage and build

```bash
set -euo pipefail
mkdir -p "$R/src" "$R/work/tmp"
cp -a "$E/src/display-drivers" "$R/src/display-drivers"
cp -a "$C/src/clocks" "$R/src/clocks"
cp -a "$E/work/vendor-out" "$R/work/vendor-out"
cp "$E/build-drm.sh" "$R/build-drm.sh"

patch --fuzz=0 -p1 -d "$R/src/display-drivers" \
  <"$R/patches/0001-msm-drm-quiesce-firmware-command-route.patch"
patch --fuzz=0 -p1 -d "$R/src" \
  <"$R/patches/0002-dispcc-kona-release-dsi0-handoff-votes.patch"

VENDOR_KBUILD=1 TMPDIR="$R/work/tmp" \
  bash "$R/build-drm.sh" drm >"$R/work/build-drm.log" 2>&1
VENDOR_KBUILD=1 TMPDIR="$R/work/tmp" \
  bash "$R/build-drm.sh" clocks >"$R/work/build-clocks.log" 2>&1

"$CC" -static -O2 -Wall -Wextra -Werror -I"$U" \
  "$R/patches/fx3-drm-test.c" -o "$R/work/fx3-drm-test"

# The clock module must remain the already-reviewed E5an artifact.
printf '%s  %s\n' \
  '3c66d3765fb2dd9ab6e66e827bf31c5cf8fb5e788c6c3d9dc886c9fa0395bb56' \
  "$R/src/clocks/dispcc-sm8250.ko" | sha256sum -c -
```

If the dispcc hash differs, stop. Do not assume a different binary is benign;
re-run the E5an module ABI comparison and explain the difference before any
boot.

## Pack exactly four ramdisk replacements

```bash
set -euo pipefail
PYTHONDONTWRITEBYTECODE=1 python3 - "$R" "$B" "$base" <<'PY'
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys

r, b, base = map(Path, sys.argv[1:])
entries = runpy.run_path(str(b / "tools/edit-initramfs.py"))["entries"]
files = {name: data for name, _, data, _ in entries(gzip.decompress(base.read_bytes()))}
key = b"lib/modules/5.15/modules.options"
assert hashlib.sha256(files[key]).hexdigest() == \
    "52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83"
work = r / "work"
options = work / "modules.options"
options.write_bytes(files[key] + (r / "patches/modules.options.append").read_bytes())
(work / "initramfs-spec.json").write_text(json.dumps({
    "replace": {
        key.decode(): str(options),
        "lib/modules/5.15/msm_drm.ko": str(r / "src/display-drivers/msm/msm_drm.ko"),
        "lib/modules/5.15/dispcc-sm8250.ko": str(r / "src/clocks/dispcc-sm8250.ko"),
        "fx3-drm-test": str(work / "fx3-drm-test"),
    },
    "add_template": "fx3-early-adb",
}))
PY

python3 "$B/tools/edit-initramfs.py" "$base" "$ramdisk" \
  "$R/work/initramfs-spec.json"
python3 "$P" "$image" "$K/Image-r47m" "$ramdisk" \
  "$E/dtb-e5s-display.dtb" "$(cat "$CMD")"
```

## Offline gates — all must pass before boot

```bash
set -euo pipefail
python3 "$E/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" \
  "$E/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" \
  >"$R/work/payload-readback.txt"

python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" \
  "$B/kernel/modules.builtin" "$image" >"$R/work/offline-gate.txt"
rg -x 'RESULT PASS' "$R/work/offline-gate.txt"

python3 "$R/patches/verify-members.py" \
  "$A/E5al-legacy-setcrtc.img" "$image" "$B/tools" "$R" \
  | tee "$R/work/member-readback.txt"

modinfo "$R/src/display-drivers/msm/msm_drm.ko" >"$R/work/msm_drm.modinfo"
grep -q 'fx3_cold_takeover' "$R/work/msm_drm.modinfo"
strings "$R/src/display-drivers/msm/msm_drm.ko" | \
  grep -q 'FX3SEL E5AM cold_takeover_ready'
strings "$R/work/fx3-drm-test" | grep -q 'FX3SEL E5AM'

sha256sum "$image" "$ramdisk" \
  "$R/src/display-drivers/msm/msm_drm.ko" \
  "$R/src/clocks/dispcc-sm8250.ko" "$R/work/fx3-drm-test" \
  >"$R/SHA256SUMS"
```

Also inspect `work/build-drm.log` and `work/build-clocks.log` for the expected
compilation units and no warnings promoted to errors. Confirm `modinfo` has
the expected vermagic and that `offline-gate.txt` covers all packed modules.
The new `of_node_name_eq` import is present in the pinned `Module.symvers`
(`0x34f46cda`); any additional unexpected undefined symbol is a stop.

The candidate is `E5ao-cold-takeover.img`. Do not boot it until every command
above passes and the coordinator has reviewed the hashes and this plan.
