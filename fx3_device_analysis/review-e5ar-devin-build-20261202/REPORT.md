# E5ar offline build: helper sends DISPLAY_ON via the first backlight write

**Result: all gates PASS. No blocker.**

| Artifact | SHA-256 | Size |
|---|---|---|
| `E5ar-helper-backlight.img` | `49a5d4f08dfb1da446ab71bdadfb87d85993347563fe3ad4b025c6f0d8d02f34` | 79,908,864 |
| `work/initramfs-e5ar.cpio.gz` | `f34d3885a87df8466877165e4391533ba16c900af9343b6e62cda43d5b7692a0` | 37,447,876 |
| `work/fx3-drm-test` (packed helper) | `b114f43fc1999f8a798638535e65ca24e61f817a9a53f467700b551d251fb743` | 2,165,440 |
| `src/fx3-drm-test.c` (patched) | `8016b241839b6d16d2a80e6283c78d0f72961689680785d5e3091ef611ef6a4c` | |

Checksums are in [SHA256SUMS](SHA256SUMS) and the delta in
[delta-manifest.tsv](delta-manifest.tsv). The full run is in
[build-and-gate.sh](build-and-gate.sh) and
[build-and-gate.log](build-and-gate.log).

No device was accessed and nothing was flashed or mounted. Only this
directory was written. Nothing was committed. The kernel 0x29 fallback
was not used.

## What changed

There is exactly one newc record difference against E5aq (`60541ea9…`):
`fx3-drm-test` goes from `129ed89e…` (2,161,960 B) to `b114f43f…`
(2,165,440 B). The source is the reviewed E5ar patch: E5ap helper
`464d37db` + `0001` (`54fb5b19`) = `8016b241`.

After `post_commit_crtc match=1`, `backlight_on()` writes `400` to
`/sys/class/backlight/panel0-backlight/brightness`. It logs
`backlight_on` with readbacks of `bl_power`, `brightness` and
`actual_brightness`, and then `run_kms` returns.

**Naming correction:** the brief calls the member
`lib/modules/5.15/fx3-drm-test`. In the E5al, E5ap and E5aq ramdisks the
record is `fx3-drm-test` at the ramdisk root, which is what `init`
executes. That is the record replaced here. No `lib/modules/5.15/fx3-drm-test`
exists.

## Gates

| # | Gate | Result | Evidence |
|---|---|---|---|
| 1 | E5aq image `60541ea9` and ramdisk `c6837f45`. The five member binaries: mdss-pll `8c081250`, msm_drm `45ab9c59`, dispcc `dd866fe9`, helper `129ed89e`, options `d8de2285`. The patch set (`464d37db`, `54fb5b19`, `8016b241`), Image, DTB, cmdline and r47m-sg. The in-image members are re-hashed in gate 4. | PASS | [logs/gate1-input-hashes.txt](logs/gate1-input-hashes.txt) |
| 2 | `patch --fuzz=0 -p1` on the E5ap helper source applies with no offset or fuzz, and the result is byte-equal to `PATCHES/fx3-drm-test.c` `8016b241`. | PASS | [logs/patch-0001.log](logs/patch-0001.log), [logs/applied-diff.txt](logs/applied-diff.txt) |
| 3 | Helper audit, details below. | PASS | [helper-build.log](helper-build.log), [helper-gate.txt](helper-gate.txt) |
| 4 | Strict newc delta: 94 records on both sides, same names and order. Exactly `fx3-drm-test` is replaced, with only `c_filesize` changed. The other 93 records are raw-byte identical, and msm_drm, dispcc, mdss-pll and options are re-hashed to their pinned values. Boot v2 readback: Image, DTB and cmdline byte-for-byte, header equal to E5aq outside the size fields, kernel size unchanged, image length unchanged (79,908,864). Only the ramdisk size field (37,446,698 → 37,447,876) and the payload differ. | PASS | [strict-delta.txt](strict-delta.txt), [member-readback.tsv](member-readback.tsv), [payload-readback.txt](payload-readback.txt) |
| 5 | `offline-gate.py` GATE1–6 = 0 with `RESULT PASS` (69 modules, 4,772 CRCs, `options msm_drm: fx3_cold_takeover=1`). The output is **identical** to a fresh gate run on the E5aq image. | PASS | [offline-gate.txt](offline-gate.txt), [logs/offline-gate-diff-vs-e5aq.txt](logs/offline-gate-diff-vs-e5aq.txt) |
| 6 | One-boot plan: 34 s / 90 s, video mandatory, pass and stop rules as specified. | done | [TEST-PLAN.md](TEST-PLAN.md) |

### Gate 3 detail (helper audit)

- **Build:** static AArch64, NDK r28c, `-static -O2 -Wall -Wextra -Werror`
  with the E5af DRM UAPI headers. Zero diagnostics, and two builds are
  byte-identical (`b114f43f`).
- **Strings present:**
  - `/sys/class/backlight/panel0-backlight/brightness`
  - `/sys/class/backlight/panel0-backlight/actual_brightness`
  - `/sys/class/backlight/panel0-backlight/bl_power`
  - `backlight_on level=%d …`
- **Call site:** exactly one call, `fx3-drm-test.c:553-555`:
  `if (match)` / `backlight_on();` / `return match ? 0 : 2;`. It comes
  after the `post_commit_crtc` mark at `:551`.
- **ESD/debugfs guard:** `open_debugfs`, `write_u32_dbg` and
  `debugfs_guard` are byte-identical to E5ap. The private
  `unshare(CLONE_NEWNS)` mount, `dri/0/debug/enable`=0, `panic`=0 and the
  readback check are present. The applied diff touches no
  debug/unshare/mount/panic line.

## Build-script note

The first run stopped with a false `string missing` in gate 3. The cause
was `strings | rg -q` under `pipefail`: `rg -q` exits on its first match,
so `strings` gets SIGPIPE and the pipeline reports failure. The strings
were present. I changed the check to grep a saved `strings` dump. I then
deleted only this script's outputs and re-ran from clean. All gates
passed, with the same helper hash `b114f43f`.

## Risks

These are unchanged from
[../review-e5ar-esd-analysis-20261202/RISKS.md](../review-e5ar-esd-analysis-20261202/RISKS.md):

- ESD stays enabled. PANEL_DEAD is benign in this userspace.
- Brightness is 400/4095, the DTS default, through the vendor path.
- The apollo deferral is not expected, because the DTS has no
  sync-brightness level. If it happens, the new marker shows it: the panel
  stays dark and the next ESD check reads 0x99 after `write_errno=0`.
- No `.ko`/ABI change.
- The panel is now really lit, so any latent DSC/LM layout error becomes
  visible. That is why video is mandatory.

I produced no `ALLOW_RUN` file.
