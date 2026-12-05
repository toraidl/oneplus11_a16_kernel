# PEDM00 5.15 notification-shade blur analysis

## Finding

The supplied Android capture shows a gray shade background. Its elapsed time from shade opening is unknown. The first boundary to investigate is the Oplus blur input and composition path, from SurfaceFlinger’s BlurShot layer selection through the BlurService texture and SystemUI’s tint and scrim. The stage that loses chroma remains unverified. The historical `empty layers after pop` warning identifies a failed capture request. It occurs on both 5.15 and stock #155, followed by a later capture allocation on both kernels. Whether that failure affects the reported gray image remains open.

The KGSL-fix image already contains the validated UBWC version encoding. The current shade trace shows no recurrence of the KGSL aggregate-list rejection for this workload. Keep the kernel, DTB, gralloc and composer unchanged for the first comparison. The first candidate fix is a userspace change only if the paired capture confirms which stage fails. No source change is established well enough to ship as a patch.

## Evidence from the recorded runs

| Evidence | Observation and limit |
|---|---|
| [Launcher PNG](/tmp/opencode/fx3live/home2.png) and [shade PNG](/tmp/opencode/fx3live/blur2.png) | Both are 1080×2412 sRGB-tagged RGBA PNGs. In the region `x=60..1019, y=1150..1349`, the median and 90th percentile of per-pixel `max(R,G,B) - min(R,G,B)` are `32/94` on home and `0/0` in the shade. At `y=1500..1949` they are `51/128` and `1/1`. The shade retains a colored notification icon. PNG alpha is 255 everywhere in both files and provides no per-layer alpha information. |
| Timing and optical evidence | The two PNGs show 18:29 and 18:34. They bracket the 18:30 trace and lack an immediate before/after view of the same foreground content. `home.png` and `blur.png` are wholly black, including the UI. Use a matched optical recording and PNGs to qualify the capture path. |
| [Shade trace](/tmp/opencode/fx3live/kgsl-shade/trace.txt) and [summary](/tmp/opencode/fx3live/kgsl-shade/shade-summary.json) | At uptime 898.12–912.16 s, all 726 `GPU_COMMAND` returns are zero, including 55 from threads named `Blur`, 30 from `RenderEngine`, and 641 from `RenderThread`. There are zero aggregate-list requests, 67 waits with max 7.644 ms, and zero observed GPU or cmdbatch faults. This rules down the prior submission failure for these frames. The trace covers request handling and execution events, without identifying texture contents, buffer modifiers or the selected screenshot frame. [`run.log`](/tmp/opencode/fx3live/kgsl-shade/run.log) shows missing-event errors during initial cleanup. The raw trace contains the subsequently installed entry and return probes. |
| [Earlier 5.15 log](/tmp/opencode/logcat.4.txt:15668) | At 04:41 UTC on Dec 5, `openWindowBlurSession`, `VRI-NotificationShade` → `empty layers after pop, uid=-335` → BlurService `ScreenCaptureInternal -22`. The first shade frame commits 9 ms after the failed capture. A `[BlurShot] alloc legacy buffer size=270x603` line appears 58 ms after the failure. The same sequence repeats with a 70 ms gap at [logcat.4.txt](/tmp/opencode/logcat.4.txt:18566) and a 93 ms gap at [logcat.5.txt](/tmp/opencode/logcat.5.txt:8038). These logs precede the PNG and trace by hours. Later allocation shows progress past the empty-list check. It does not prove the new buffer reached the shade or contained the wallpaper. |
| Stock #155 control | The archived log identifies `4.19.325-perf+ #155` at `1796397860.741`. In the same process cohort (SF PID 1611, BlurService PID 4002), one shade opening reaches allocation and service draw. A later opening at `1796397889.269` yields the same `-335` and `-333` empty-layer exits, both with `-22`, followed by an allocation at `1796397890.663`. The first shade buffer predates even that session open. This warning cannot be used as a 5.15 discriminator or treated as a simple wait-for-first-shade-buffer condition. No matching stock image is preserved for these events. [Stock identity](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage5/run1/logcat.txt:249580) · [Stock draw](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage5/run1/logcat.txt:237417) · [Stock failed request](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage5/run1/logcat.txt:287409) · [Stock later allocation](/home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage5/run1/logcat.txt:289546) |

`UserAwareMgr` logs the missing `GaussianBlur` thread before an actual BlurService session opens. The tag and sequence fit a thread lookup for scheduling or boosting. The lookup does not identify a missing blur implementation. `PlatformBlurManagerImpl` selects `AUTO`, and the panel logs `blurFraction=1.0`. An `OplusViewBackgroundRenderEffect` message about `anim_level` appears around a keyguard transition, on the tilt-shift container path. Treat it as a separate policy clue until it reproduces on the same failed shade frame. [Thread lookup](/tmp/opencode/logcat.4.txt:15398) · [Mode selection](/tmp/opencode/logcat.4.txt:15645) · [Fraction](/tmp/opencode/logcat.4.txt:16235) · [Tilt-shift path](/tmp/opencode/logcat.4.txt:13277)

## Userspace pipeline and buffer contract

1. SystemUI requests an Oplus window blur session keyed to `VRI-NotificationShade`. SurfaceFlinger classifies and captures eligible layers behind the blur target. The logs show BlurShot can return `-EINVAL` during layer selection, before a captured buffer exists. A later legacy capture allocates at quarter dimensions, `270×603` for the `1080×2412` display.
2. The available C17 comparison APK is `com.oplus.blur` 17.0.8 (`versionCode=170000008`, SHA-256 `8b7bad151a27486121c7a780fdff23de9e122d251cce5da9d65c18ef1c16bf11`). PJZ110 17.0.1.202 and PYB110 17.0.1.201 ship identical APK bytes. PEDM00 17.0.1.203 is documented in the earlier capture and its APK hash is still needed. The APK declares `com.oplus.blur.BlurService` and requests `READ_FRAME_BUFFER`. `ScreenCapture.h()` chooses negative Oplus capture-mode sentinels, including `-335` and `-333`, and passes a format value of `1` to the builder. `CaptureLayerUtils.b()` sets the frame scale, pixel format and `uid` field. `CaptureLayerUtils.a()` retrieves the screenshot’s `HardwareBuffer` when one exists. In `c/b0.n()`, the buffer can become a RenderKit `SharedTexture`, with `librenderkit.so` behind that interface. The sentinels are part of the private capture protocol. They should be preserved in any production fix. The requested format is Android `RGBA_8888`, independent of the eventual allocator layout or composer output. [Comparison APK](</home/bruce/coloros_port/build/PJZ110_17.0.1.202(CN01)/extracted/system_ext/priv-app/BlurService/BlurService.apk>) · [PEDM00 system identity](/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/capture-20261205-1/launcher-props.txt:2010)
3. The comparison PJZ110 SurfaceFlinger ELF contains the same warning and allocation strings and explicit blur material fields (`blendColor`, `mixColor`, `arcylicBlurColor`). REA/Ghidra evidence `ev_64e227f423e230af06ec9d54997f48cd02361c93c372cf4f20c2af535f84fa5c` places the warning at `0x16402e` in the rebased analysis. The ELF `.rodata` VA is `0x6402e` and the code xref is `0x286e24`. The branch at `0x286748` follows a layer-list removal and an equality check on the new list bounds. The warning block loads `-22` at `0x286e38`. This independently places this failure before allocation or pixel conversion. It does not identify the exact backing layers, active material values, or PEDM00 binary address. SHA-256 `a700aec4be6177b04d4fec019392a02f1706c8bb873b81007a5a5701b08720dd`. [Comparison SurfaceFlinger](</home/bruce/coloros_port/build/PJZ110_17.0.1.202(CN01)/extracted/system/system/bin/surfaceflinger>)
4. An earlier PEDM00 5.15 SurfaceFlinger dump identifies the **full-size shade UI buffer** as `req fmt:1`, FourCC `875708993` (`AB24`, DRM `ABGR8888`), `compressed: true`, R/G/B/A, and `stride:4352`. The layer has `PREMULTIPLIED`, plane alpha `1`, `isOpaque=false`, `V0_SRGB`, an identity layer color transform and `backgroundBlurRadius=0`. It has a vendor `VFXANIMATION` force-client flag. The gralloc entry shows `fourcc/mod .../0` and allocator compression metadata set. Verify the DRM modifier at HWC/KMS before interpreting the zero mapper modifier. This dump is historical and reports the shade UI allocation, distinct from the 270×603 intermediate capture and any final client target. The intermediate capture’s format, usage, compression, dataspace and alpha are all unmeasured on the gray frame. [Shade layer](/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/capture-20261205-1426-live/extracted-5.15/launcher-cap-20261205-1426/sf-before.txt:321) · [Gralloc allocation](/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/capture-20261205-1426-live/extracted-5.15/launcher-cap-20261205-1426/sf-before.txt:3273)

A gray scrim at high opacity, zero saturation in the material, or a luma-only or wrong input can each preserve faint shapes. An RGBA output can carry gray pixels. sRGB versus Display P3 or RGB range alone generally changes colors while preserving chroma. RGB channel swapping changes hues. Neither pattern accounts for an almost neutral result without a further transform, blend or missing source. Treat YUV chroma loss as a hypothesis only if the actual intermediate buffer or sampled source is YUV and its chroma planes are missing or read incorrectly.

The supplied capture is stronger evidence against a *panel-only* defect than against all kernel involvement. AOSP `screencap` goes through `ScreenshotClient::captureDisplay`; the reference SurfaceFlinger capture uses RenderEngine to compose into a capture buffer. A vendor capture extension or a shared import/format fault can still affect both capture and panel. Record a same-frame optical view and preserve the effects and buffer dumps. [AOSP screencap](https://android.googlesource.com/platform/frameworks/base/%2B/5d32c60217be/cmds/screencap/screencap.cpp) · [AOSP SurfaceFlinger capture](https://android.googlesource.com/platform/frameworks/native/%2B/21c49252bf1039465ca5654fcdd3335f40c7ac49/services/surfaceflinger/SurfaceFlinger.cpp)

## 4.19 versus 5.15 display paths

- The base `.kernel-sources/e5-src` config leaves `CONFIG_DRM_MSM` unset. The candidate uses Qualcomm’s out-of-tree display module, with the source under `oneplus11_a16/vendor/qcom/opensource/display-drivers/msm` and the earlier diagnostic snapshot used to cross-check the port. The 4.19.325 comparison source lives under `techpack/display/msm`. Both SDE format tables cover RGB(A) and YUV, distinguish UBWC and linear via modifier, and compute buffer-plane layout before programming SSPP. Both have a YUV CSC path and mixer alpha programming. Those paths act on the buffers handed down by HWC, and the DRM source does not define the Oplus blur material. [5.15 base config](/home/bruce/kernel_build/.kernel-sources/e5-src/.config:3892) · [5.15 modifier lookup](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_formats.c:1200) · [4.19 modifier lookup](/home/bruce/android_kernel_oneplus_sm8250/techpack/display/msm/sde/sde_formats.c:1227) · [5.15 CSC](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_plane.c:3385) · [5.15 mixer](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_crtc.c:826)
- In 4.19 the catalog parses the legacy compact DT revision via `SDE_HW_UBWC_VER()`. In 5.15 it stores the cell raw and checks the major in bits 31:28. This drove a real boot-animation fix. A fresh read of the KGSL-fix boot image gives SHA-256 `31bff422c55f3921ff2448d2560fef0159e3ad678aadc776780f53584d0318e2`; its header-v2 DTB at byte `98267136`, length `576210`, hashes to `3157c2de649fd5fe1124e6203709c13b57244a2445235947d4e8803ca38160d2`. Its FDT has `/soc/qcom,mdss_mdp@ae00000/qcom,sde-ubwc-version=<0x40000000>`. The property selects the expected 4.0 path for 5.15; effective DT and decoder registers on the gray frame are still unrecorded. [4.19 DT parser](/home/bruce/android_kernel_oneplus_sm8250/techpack/display/msm/sde/sde_hw_catalog.c:3249) · [5.15 DT parser](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_hw_catalog.c:3984) · [5.15 MDP setup](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_hw_top.c:369) · [E5D5 optical result](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/RUN-1-FINDING.md) · [KGSL-fix image readback](/home/bruce/kernel_build/fx3_device_analysis/review-launcher-20261205/kgsl-fix/pack-validation.json)
- The port still carries a single-cell SDE highest-bank-bit `<3>` and KGSL `<0x10>`. The 5.15 SDE catalog expects pairs, and prior register review found agreement between the effective SDE default and A650 selector. The Linux DRM and allocator can still disagree on an individual buffer’s metadata, modifier, stride or blend/CSC. Scope such a finding to a specific buffer and pipe. The known UBWC revision defect and the bank-bit property are poor reasons for a blind DT edit for this symptom. [5.15 bank parser](/home/bruce/kernel_build/oneplus11_a16/vendor/qcom/opensource/display-drivers/msm/sde/sde_hw_catalog.c:596)

## Minimal change by verified outcome

| Paired observation | Appropriate change |
|---|---|
| Stock #155 and 5.15 show equivalent settled gray in the same shade mode and settings | No regression patch. If more color is desired, change the specific SystemUI material/tint setting or overlay as an appearance change. |
| 5.15 alone has no valid backdrop capture through settle, or keeps showing a fallback despite a later valid capture | In matching Oplus `BlurService` (`ScreenCapture` callback/session state), reschedule capture on the next relevant eligible-layer latch if it currently gives up or suppresses retry. Reuse the same live session and filter, bound retries, and replace the fallback on the first successful capture. If logs show the valid layer is being popped or excluded by mistake, fix the predicate in the Oplus SurfaceFlinger BlurShot path instead. Preserve secure-layer exclusion, crop and session-generation checks. A fixed delay after `openWindowBlurSession` is insufficient. |
| Capture has color; texture import or post-effect loses it | Compare received buffer layout/dataspace and import status to stock. If import succeeds and pre-effect pixels retain color, fix only the matching SystemUI/RenderKit material parameter or premultiplied blend. If a proven imported buffer layout is wrong, correct its allocation/import contract. A linear RGBA/sRGB quarter-size intermediate can be a single-buffer workaround if the same scene A/B isolates compression on that buffer. |
| Pre-HWC composition and PNG are colored; optical result alone is gray on 5.15 | Identify the client target or direct HWC layer and its DRM plane. Repair only the confirmed modifier/layout, CSC or alpha mismatch, using the corresponding stock property and SDE register values. |

The comparison APK reads `persist.sys.oplus.blur.async_capture`, `ro.oplus.sf.blurshot_double_buffer`, `persist.sys.oplus.blur.capture_crop` and `persist.sys.oplus.blur.dirty_skip`. Record these values first. If the exact PEDM00 APK and a paired capture implicate asynchronous capture, a separately approved, reversible `persist.sys.oplus.blur.async_capture=false` A/B is smaller than a binary patch. An existing `alloc legacy buffer` trace gives this test lower priority and does not establish how the Java callback was invoked. If a proven UBWC import fault needs an A/B, prefer one intermediate allocation over a global gralloc property. `vendor.gralloc.disable_ubwc` occurs in the compared Kona `libgrallocutils.so`, but its availability, point of use and restore behavior require checking on the target before any experiment. Global disabling changes allocation bandwidth and composition behavior throughout Android.

## Coordinator capture plan

Use an already-running authorized kernel, and then the already-approved stock #155 comparator when available. Use the same launcher screen or a non-sensitive saturated red/green/blue test backdrop, same shade depth (first pull), same orientation, theme, brightness, battery saver and accessibility settings. Capture home immediately before the gesture and the shade just after open and again after it has settled for at least two seconds. Keep it open for the SF and DRM dumps. An external view should show whether the PNG matches the panel. Keep one capture directory per boot and preserve all errors. Use one additional shade depth only if QS is a separate reported symptom.

Commands for the coordinator’s host or existing bridge shell, after selecting the verified PEDM00 serial. These collect data and write output on the console running ADB.

```bash
SERIAL=7f95dee9
ADB_BIN=${ADB_BIN:-adb}
"$ADB_BIN" devices -l
A=("$ADB_BIN" -s "$SERIAL")
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fx3-shade.XXXXXX")
"${A[@]}" shell 'getprop ro.product.model; getprop ro.board.platform; getprop ro.boot.slot_suffix; getprop ro.build.fingerprint; getprop ro.vendor.build.fingerprint; uname -a; cat /proc/sys/kernel/random/boot_id; cat /proc/uptime; date +%s' >"$OUT/identity.txt"
# Confirm PEDM00, kona, the intended slot and kernel before collecting the scene.
T0=$("${A[@]}" shell 'date "+%m-%d %H:%M:%S.000"' | tr -d '\r')
"${A[@]}" shell getprop >"$OUT/properties.txt"
"${A[@]}" shell dumpsys package com.oplus.blur >"$OUT/blur-package.txt"
"${A[@]}" shell dumpsys activity services com.oplus.blur >"$OUT/blur-services.txt"
"${A[@]}" shell 'pm path com.oplus.blur; pm path com.android.systemui; service list; lshal' >"$OUT/services.txt" 2>&1
"${A[@]}" shell 'settings get global disable_window_blurs; settings get global low_power; settings get secure accessibility_display_daltonizer_enabled; settings get secure accessibility_display_inversion_enabled; dumpsys color_display' >"$OUT/visual-settings.txt" 2>&1

snapshot() {
  local stage=$1
  "${A[@]}" shell 'date +%s; cat /proc/uptime; dumpsys window | grep -E "mCurrentFocus|mFocusedApp"' >"$OUT/$stage.time-focus.txt"
  "${A[@]}" exec-out screencap -p >"$OUT/$stage.png"
  "${A[@]}" shell dumpsys SurfaceFlinger --list >"$OUT/$stage.sf-layers.txt"
  "${A[@]}" shell dumpsys SurfaceFlinger >"$OUT/$stage.sf.txt"
}
snapshot home
# Open the first shade stage by hand, taking an optical photo/video as it opens.
"${A[@]}" exec-out screencap -p >"$OUT/shade-open.png"
# After two seconds with identical content and depth, leave the shade open.
snapshot shade-held
"${A[@]}" shell dumpsys window windows >"$OUT/shade-held.wm.txt"
"${A[@]}" logcat -b all -d -T "$T0" -v epoch >"$OUT/logcat.txt" 2>"$OUT/logcat.err"

rg -in 'BlurShot|Blur_BlurServiceImpl|Blur_ScreenCapture|ScreenCaptureInternal|settleCapture|GaussianBlur|VRI-NotificationShade|PlatformBlurManagerImpl|OplusViewBackgroundRenderEffect|gralloc|EGL_BAD|AHardwareBuffer|drm|sde|SMMU|kgsl' "$OUT/logcat.txt" >"$OUT/blur-log-selection.txt"
rg -in 'blurParam|blurshot|scrim|colorTransform|NotificationShade|wallpaper|launcher|Imported gralloc|compressed:|fourcc/mod|LegacyFramebufferSurface|composition type|clientTarget|dataspace' "$OUT"/*.sf.txt >"$OUT/layer-selection.txt"
rg -in 'async_capture|blurshot_double_buffer|capture_crop|dirty_skip|anim_level|disable_ubwc|window_blur' "$OUT/properties.txt" >"$OUT/blur-props.txt"
```

Use both the HWC table and SurfaceFlinger output layers to associate `CLIENT`, `DEVICE` and `SOLID_COLOR` with the exact layer ID and frame. Record crop, z-order, alpha/opaque flag, blend mode, material colors, active color transform, allocated format, FourCC, compression, modifier, dataspace, usage, size and stride for the wallpaper, foreground app, shade and client target. An offscreen BlurShot allocation may appear only in the producer’s capture logs or in instrumentation. The absence of a named blur layer in the SF layer tree is compatible with texture-backed composition. For individual `IComposer`/allocator services, use the exact names discovered by `service list` or `lshal` and query `dumpsys <service>` when supported. Hash the exact device APK path from `pm path` and `/system/bin/surfaceflinger` with the device’s `sha256sum` if readable.

If the existing root channel and mounted debugfs are available, run this while the shade is held. On stock use the already-authorized read path for root. Preserve permission errors rather than mounting debugfs, changing SELinux or writing register offsets.

```bash
"${A[@]}" shell '/system/bin/su -c '\''
  for f in /proc/device-tree/soc/qcom,mdss_mdp@ae00000/qcom,sde-ubwc-version \
           /proc/device-tree/soc/qcom,mdss_mdp@ae00000/qcom,sde-highest-bank-bit; do
    if [ -r "$f" ]; then printf "%s\n" "$f"; od -An -tx1 "$f"; fi
  done
  for d in /sys/kernel/debug/dri/[0-9]*; do
    for f in name state framebuffer; do
      if [ -r "$d/$f" ]; then printf "\n%s\n" "$d/$f"; cat "$d/$f"; fi
    done
  done
  printf "\nSDE debug files\n"
  ls -l /sys/kernel/debug/dri/[0-9]*/debug
'\''' >"$OUT/shade-held.drm.txt" 2>&1
```

The DRM `state` and `framebuffer` files on 5.15 can associate a plane with its FB ID, FourCC, modifier, pitches, offsets and crop. On stock collect corresponding outputs if exposed. If the optical/capture split implicates scanout, obtain existing readable MDP/SSPP diagnostic values for the **identified** pipe (`SRC_FORMAT`, `SRC_OP_MODE`, `FETCH_CONFIG`, payload/meta addresses, stride, CSC and `UBWC_STATIC_CTRL`), and MDP `UBWC_CTRL_2` / `UBWC_PREDICTION_MODE` (`2` / `1` expected on the corrected 4.0 path). Read only through an approved diagnostic interface. Cross-reference the same buffer and plane on both kernels. [DRM FB output](/home/bruce/kernel_build/.kernel-sources/e5-src/drivers/gpu/drm/drm_framebuffer.c:1184)

If 5.15 alone stays gray and the normal dumps cannot split the userspace branches, add metadata-only instrumentation to the matching userspace builds. Log one capture session ID and request generation across these points:

1. Oplus SurfaceFlinger BlurShot at layer enumeration and after its pop: root, candidate and surviving layer IDs, z/crop, source format/dataspace, request timestamp, status and capture buffer ID. Log whether the successful result arrived during the still-open session.
2. `com.oplus.blur` after capture and at RenderKit import: same buffer ID, `HardwareBuffer` format/size/usage, allocator FourCC/modifier/plane layout if available, dataspace, acquire-fence status and import result. Check the capture result’s color space versus the shared texture’s import color space.
3. SystemUI/RenderKit output before HWC: record the selected material, scrim alpha, color matrix/saturation, output target ID, and RGB channel ranges at the same synthetic backdrop coordinates before and after the material. Use only the controlled test content if pixels must be read back.

Changing developer **Allow window-level blurs** is a separate authorized diagnostic. AOSP exposes a read-only `wm disable-blur` query on rooted builds and a toggle with an argument. If a later A/B changes it, restore the exact prior state. Observe whether the proprietary session closes or the blur effect changes before interpreting the result. AOSP’s control may not govern Oplus BlurShot. [Android window blur validation](https://source.android.com/docs/core/display/window-blurs#validation)

## Risks and limits

- The current screenshots and trace lack a same-frame composition dump and an optical match. Current screenshot capture time, SF activity and process CPU usage are insufficient to assign a failed texture to the settled gray result. A stock visual A/B may show the effect is expected for this mode.
- The exact PEDM00 APK and SurfaceFlinger were unavailable offline. REA’s APK decompiler rejected the installed JADX 0.7.1 engine because it requires 0.8.0. The comparison APK findings use `aapt` and existing baksmali 3.0.5, and the comparison ELF uses AArch64 instruction cross-references. Confirm both artifacts by hash before using addresses, flags or method locations on PEDM00.
- Altering capture filtering risks exposing protected content or recapturing the shade. Global saturation, blend or UBWC changes can regress HDR, video, startup and power. A validated fix needs a normal colored shade on the controlled backdrop, matching PNG and optical output, unchanged stock-equivalent protected-content behavior, stable collapse/reopen and no new KMS or GPU faults.
- This was offline analysis. Device evidence commands and candidate configurations were documented for the coordinator. No device operation, main source edit, image change or commit was performed.
