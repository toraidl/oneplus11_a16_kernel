# E5ai patch and artifact gate

Apply the two complete replacement sources [fx3-drm-test.c](fx3-drm-test.c) and [init-r46-drm.c](init-r46-drm.c) to the E5ag ramdisk payload. The current deliverable is a helper-only diagnostic and a safer scanout path. A clock or panel patch requires more evidence. The next candidate inherits E5ag's Image-r47m, DTB, module bytes/order/options and init logger behavior. The init source changes the marker prefix to E5AI_INIT and still pins the helper, kmsg, proc and card descriptors before SwitchRoot. The helper remains a separate worker with a parent heartbeat.

## Exact KMS sequence

1. Acquire DRM master and atomic capability. Read cached DSI-1 connector and active encoder route, then GETCRTC. Log the complete initial mode and compare it against the same named/preferred mode E5ag would select from the cached list. Require a mode advertised by that connector, `mode_valid=1`, zero existing primary FB and zero source offsets. Bounded readiness retries end at 4.8 s of boot time.
2. Read connector CRTC_ID and CRTC ACTIVE and MODE_ID. Require the existing route and an active CRTC with a mode blob. Find the unique compatible primary plane. Require no existing FB and a free or already matching plane route. Build one full-screen linear XRGB8888 dumb buffer at the initial mode size. Paint wide vertical color bars.
3. Send only that plane's FB_ID, CRTC_ID, and its full-mode, unscaled source/destination rectangles. Run `ATOMIC(TEST_ONLY)` without ALLOW_MODESET. Re-read GETCRTC and require the same timing, zero FB and zero offsets. Send the identical one-object request with flags zero (blocking, no modeset allowance). Both submissions require boot time below 5.2 s, including time spent in discovery/checks. A rejected test, changed state or missed window stops the helper before a live commit. The kernel repeats atomic validation when applying. See `drm_atomic_uapi.c:1377,1459` and `drm_atomic.c:1365` in the r47 source for the modeset check. [DRM atomic UAPI](https://docs.kernel.org/gpu/drm-uapi.html)
4. Sample GETCRTC once for matching state. Hold the DRM FD to keep the FB alive and the normal evidence window free of the owner's automatic RMFB. The worker closes near 50 s as fallback. The operator recovers to stock well before that deadline. The parent reports an 8 s diagnostic threshold when the worker remains outstanding. A blocked ioctl or stalled kernel can outlive all userspace timers. The next candidate makes zero legacy SETCRTC calls, zero B flips, and zero blocking vblank ioctls.

TEST_ONLY establishes acceptance of the atomic check with modesets disallowed. The first live plane transaction can still exercise the vendor splash handoff, power votes, SDE kickoff and commit-side ESD check. Removing B removes the deliberately timed idle-to-active revote and reduces exposure to the repeat's terminal path. A quiet run can support the safer control and narrow subsequent work, but cannot by itself assign the difference to mode versus idle-exit timing. The tuple comparison and timestamps discriminate modes and code paths independently. The previous A already had underflows before B, so the A-window comparison is useful despite omission of B.

## Future build and offline readback

This is a procedure for the packager after review. Both sources passed Android AArch64 NDK `-fsyntax-only -Wall -Wextra -Werror`. No executables, kernel or image were built here. From `/home/bruce/kernel_build/fx3_device_analysis`:

```bash
set -euo pipefail
R=$PWD/review-e5ai-sol-hang-20261202
A=$PWD/review-e5ag-neon-vblank-20261202
U=$PWD/review-e5af-drm-vblank-20261202
B=$PWD/review-r47-qseecom-module-20261201
D=$PWD/review-e5t-dsi-build-20261202
K=$PWD/review-r47m-qseecomd-20261202
P=$PWD/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$PWD/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang
mkdir "$R/work"
sha256sum -c <<EOF_HASH
b480129913d7d59645eb674da8daac1b6058aa1409166171b42c5b5d0fa5ea8e  $A/E5ag-drm-ab.img
920c53332d08c4660a0d77c1169de12a0acf70cc6e79f86f8e2ddbfc3997bfe9  $A/work/initramfs-e5ag.cpio.gz
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  $K/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  $D/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  $CMD
EOF_HASH
"$CC" -static -O2 -Wall -Wextra -Werror -I"$U" \
  "$R/fx3-drm-test.c" -o "$R/work/fx3-drm-test"
"$CC" -nostdlib -static -fno-pie -fno-builtin -fno-stack-protector \
  -Wl,-e,_start -Wl,--build-id=none -O2 -Wall -Wextra -Werror \
  "$R/init-r46-drm.c" -o "$R/work/init-drm"
python3 - "$R/work" <<'PY' > "$R/work/initramfs-spec.json"
import json
import sys
from pathlib import Path
work = Path(sys.argv[1])
print(json.dumps({"replace": {
    "init": str(work / "init-drm"),
    "fx3-drm-test": str(work / "fx3-drm-test"),
}, "add_template": "fx3-early-adb"}))
PY
image=$R/E5ai-preserve-crtc.img
ramdisk=$R/work/initramfs-e5ai.cpio.gz
python3 "$B/tools/edit-initramfs.py" "$A/work/initramfs-e5ag.cpio.gz" \
  "$ramdisk" "$R/work/initramfs-spec.json"
python3 "$P" "$image" "$K/Image-r47m" "$ramdisk" "$D/dtb-e5s-display.dtb" "$(cat "$CMD")"
python3 "$D/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" \
  "$D/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" > "$R/payload-readback.txt"
python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" \
  "$image" > "$R/offline-gate.txt"
rg -x 'RESULT PASS' "$R/offline-gate.txt"
sha256sum "$image" "$R/work/init-drm" "$R/work/fx3-drm-test" > "$R/SHA256SUMS"
```

Also enumerate entries from the actual packed ramdisk using the same newc reader as `edit-initramfs.py`. Compare baseline and new archives by pathname, metadata and data hash. Require the only data deltas to be `init` and `fx3-drm-test`, these payloads to match both new ELFs, and all remaining files including `init.stock`, logger boot dependencies, permissions and the complete module set to match. Require ARM64 statically linked executables, expected entry points and E5AI markers. Review the actual probe and watchdog procedure against that readback before the one boot. [Prior payload gate](../review-e5ag-neon-vblank-20261202/payload-readback.txt)

Expected marker order is E5AI_INIT `card_ready` and `helper_fds`, then E5AI `task_start`, `initial_crtc`, `initial_mode`, optionally `e5ag_target`, `mode_compare`, `atomic_route`, `buffer`, `test_only_begin`, `test_only_result rc=0`, `commit_begin`, `commit_result rc=0`, `post_commit_crtc … match=1`, and `worker_idle ret=0 holding_card=1`. A `probe_stop step=… errno=…` instead is a gated outcome. Positive scanout additionally requires the full bars visible.

## Evidence needed before a persistent fix

- If the preserved-mode A still underflows, instrument the first powered transfer before touching modes. Use narrow tracepoints around splash ownership, MDP/CTL kickoff, DSI error-status snapshot, current DSC/PPS and PHY/RCG vote transitions. Record obtained vs requested byte/pixel rates, dynamic PLL lock and the independent GPIO TE, RDPTR and frame-done deltas. Use cached register snapshots or driver instrumentation at a verified powered point. A late, broad debug-bus dump can itself be involved in the stall.
- If the captured hardware mode disagrees with the software-preferred mode, fix the splash handoff so the initial driver tuple and PPS match trusted firmware/live state, or execute a sourced, explicit panel-off/reset/prepare/enable sequence with the matched resolution-switch commands. A raw hardcoded 1440×3216@120 request cannot substitute for that.
- If a later idle exit alone reproduces the RCG fault, verify post-splash PHY restore/PLL-toggle ordering in `dsi_clk_manager.c:663+` and validate a ready selected parent during HS start. Fail and unwind the transition on actual verification failure before kickoff, and stop status DMA after a failed vote. The CCF provider callback return can be lost, so instrument/verify the handshake before treating a propagated return as sufficient. Preserve normal ESD behavior and avoid hardcoding clock rates.
- If a terminal trace localizes the hang to synchronous timeout dumping, isolate that diagnostic path in a dedicated build. Use bounded retained snapshots and avoid unsafe debug-bus MMIO with an unhealthy link. Review the dump/panic policy with the stock recovery owner and verify the original hardware timeout still propagates. Disabling the delayed ESD worker would leave the synchronous check and timeout path in place.
