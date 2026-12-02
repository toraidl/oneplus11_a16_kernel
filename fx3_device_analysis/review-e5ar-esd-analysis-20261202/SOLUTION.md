# E5ar solution: helper sends DISPLAY_ON through the first backlight

## Change

There is exactly one initramfs member delta relative to E5aq
(`60541ea94eb01b337e3bbb43eabf807e8fa60e23457eb3287121df11b06f6b20`):

| Member | E5aq SHA-256 | E5ar |
|---|---|---|
| `fx3-drm-test` | `129ed89e9a887a14c1e32f6f61373f999878d709b521875aa417cf0b72927a6c` | static rebuild of `PATCHES/fx3-drm-test.c` (`8016b241…`) |

Everything else stays byte-identical to E5aq:

- `msm_drm.ko` `45ab9c59…`
- `dispcc-sm8250.ko` `dd866fe9…`
- `mdss-pll.ko` `8c081250…`
- `modules.options` `d8de2285…`
- `init`, all other modules, Image-r47m `e1b813fd…`, DTB `8a3ff3f6…`, cmdline `7c6b20a4…`

No kernel module, DTB or ESD configuration changes.

### Files

- [PATCHES/0001-helper-backlight-display-on.patch](PATCHES/0001-helper-backlight-display-on.patch)
  (`54fb5b19…`): the diff against the E5ap/E5aq helper source `464d37db…`.
- [PATCHES/fx3-drm-test.c](PATCHES/fx3-drm-test.c) (`8016b241…`): the
  complete patched source.
- [PATCHES/fx3-drm-test.c.e5ap](PATCHES/fx3-drm-test.c.e5ap) (`464d37db…`):
  the base, for `patch --fuzz=0` verification.
- [PATCHES/SHA256SUMS](PATCHES/SHA256SUMS)

### Diff

```diff
--- a/fx3-drm-test.c
+++ b/fx3-drm-test.c
@@ -372,6 +372,8 @@
 
 /* ---- panic guard: debugfs evtlog/panic off in a private mount ns ---- */
 
+static void backlight_on(void);
+
 static int read_text_at(int dirfd, const char *path, char *buf, size_t cap)
 {
 	int fd = openat(dirfd, path, O_RDONLY | O_CLOEXEC);
@@ -548,6 +550,8 @@
 		same_mode(&current.mode, &out.mode);
 	mark("post_commit_crtc fb=%u valid=%u match=%u", current.fb_id,
 	     current.mode_valid, match);
+	if (match)
+		backlight_on();
 	return match ? 0 : 2;
 
 fail:
@@ -555,6 +559,42 @@
 	return 1;
 }
 
+/*
+ * The SDC FHD timing's on-command has sleep-out (0x11) and TE-on (0x35) but
+ * no DISPLAY_ON: the panel sends 0x29 only from DSI_CMD_POST_ON_BACKLIGHT,
+ * i.e. oplus_panel_post_on_backlight() on the first non-zero backlight
+ * (dsi_display_set_backlight).  Without a compositor nobody sets it, so the
+ * panel stays display-off (0x0A reads 0x99) and ESD reports PANEL_DEAD.
+ */
+#define BL_DIR "/sys/class/backlight/panel0-backlight"
+#define BL_LEVEL 400 /* qcom,mdss-brightness-default-level = <0x190> */
+
+static void backlight_on(void)
+{
+	char text[24], power[16] = "-", actual[16] = "-", bright[16] = "-";
+	int fd, rc = 0;
+	size_t len;
+
+	int prc = read_text_at(AT_FDCWD, BL_DIR "/bl_power", power, sizeof(power));
+	fd = open(BL_DIR "/brightness", O_WRONLY | O_CLOEXEC);
+	if (fd < 0) {
+		rc = errno;
+	} else {
+		len = (size_t)snprintf(text, sizeof(text), "%d\n", BL_LEVEL);
+		if (write(fd, text, len) != (ssize_t)len)
+			rc = errno ? errno : EIO;
+		close(fd);
+	}
+	int brc = read_text_at(AT_FDCWD, BL_DIR "/brightness", bright, sizeof(bright));
+	int arc = read_text_at(AT_FDCWD, BL_DIR "/actual_brightness", actual, sizeof(actual));
+	strtok(power, "\n");
+	strtok(bright, "\n");
+	strtok(actual, "\n");
+	mark("backlight_on level=%d write_errno=%d bl_power=%s power_errno=%d "
+	     "brightness=%s brightness_errno=%d actual=%s actual_errno=%d",
+	     BL_LEVEL, rc, power, prc, bright, brc, actual, arc);
+}
+
 static int supervise(pid_t worker)
 {
 	int status;
```

### Why the kernel path is safe and sufficient (5.15 source)

1. The worker writes `brightness`. That reaches
   `sde_backlight_device_update_status()`. `bd->props.power` is
   `FB_BLANK_UNBLANK` and `allow_bl_update` is true, both set in the bridge
   enable path (`sde_connector.c:1377-1380`). The brightness is ≤
   `brightness_max_level` 0xfff, so `bl_lvl = oplus_panel_mult_frac(400)`,
   which is nonzero.
2. `is_apollo_support && backlight_smooth_enable` may be true
   (`oplus,apollo_backlight_enable`). `is_spread_backlight()` needs
   `level <= sync_brightness_level`, but this DTS has no
   `sync-brightness-level` (it is 0), so it returns false. The else branch
   at `sde_connector.c:302-307` then calls
   `c_conn->ops.set_backlight()` → `dsi_display_set_backlight()`
   immediately. No kickoff is needed.
3. `dsi_display_set_backlight()` → `oplus_panel_post_on_backlight()`
   (`dsi_display.c:302`). `need_power_on_backlight` is true from
   `dsi_panel_enable`, so it sends `DSI_CMD_POST_ON_BACKLIGHT` = DCS 0x29
   inside a core-clock vote, then sets `post_power_on`. After that, the
   brightness DCS goes out through `dsi_panel_update_backlight()`.
4. The next ESD check, about 5 s after enable, should read 0x9f, and
   `delayed_status` returns `rc=1`.

It runs once, right after `post_commit match=1` (about 3.17 s). That is
about 5 s before the first ESD check and before `LAST_COMMIT_MS`. No
second commit, no DIRTYFB and no mode change are involved.

## Build (for the later reviewed build; do not run now)

Work in a new directory `review-e5ar-<owner>-build-20261202/`. Adapt
`review-e5aq-devin-build-20261202/pack.sh` and `verify-members.py`.

1. **Input gate.** `sha256sum -c` on all of these:
   - E5aq image `60541ea9…` and its ramdisk `c6837f45…`
   - E5aq members (msm_drm `45ab9c59`, dispcc `dd866fe9`, mdss-pll `8c081250`, helper `129ed89e`, options `d8de2285`)
   - Image-r47m, DTB, cmdline, r47m-sg
   - This directory's `PATCHES/SHA256SUMS`
2. **Patch gate.** Copy `fx3-drm-test.c.e5ap` and confirm it equals the
   E5ap patch-set helper `464d37db`. Run `patch --fuzz=0 -p1` with
   `0001-helper-backlight-display-on.patch` (exit 0, no offset or fuzz).
   The result must equal `PATCHES/fx3-drm-test.c` (`8016b241…`).
3. **Helper build.** Use the same toolchain and flags as E5ap:
   `aarch64-linux-android35-clang -static -O2 -Wall -Wextra -Werror -I review-e5af-drm-vblank-20261202`
   (NDK r28c). It must produce zero warnings and a byte-identical rebuild.
   Static audit:
   - the private `unshare(CLONE_NEWNS)` debugfs guard, with `enable`=0 and `panic`=0, still present;
   - `FX3SEL E5AO` prefix;
   - `strings` shows `backlight_on level=%d`, `/sys/class/backlight/panel0-backlight/brightness`, `actual_brightness` and `bl_power`;
   - `backlight_on()` called only under `if (match)`.
4. **Pack.** `edit-initramfs.py` must report
   `replace {fx3-drm-test} → entries 94 -> 94; replaced 1, added 0`. Then
   `pack_boot.py` with the unchanged Image, DTB and cmdline.
5. **Strict one-member delta against E5aq.** Exactly one record,
   `fx3-drm-test`, changes, and only in `c_filesize`. The other 93 are
   raw-byte identical. msm_drm, dispcc, mdss-pll and modules.options are
   re-hashed to the pinned values.
6. **Boot v2 readback** (`verify-boot.py`, reference image E5aq) and
   **`offline-gate.py` GATE1–6 = 0 with `RESULT PASS`**. The module set is
   unchanged, so expect 4,772 CRC records, the same as E5aq. Module ABI
   needs no per-module check because no `.ko` changes. Re-run
   `verify-target-abi` only as a regression check.
7. **Evidence.** `SHA256SUMS`, a one-member delta manifest, and
   `REPORT.md`/`TEST-PLAN.md`. No `ALLOW_RUN` file.

If any gate fails, write `BLOCKER.md` and stop. There is no fallback to
the E5aq helper, because that would only repeat E5aq.

## Fallback design (not proposed now)

If the run shows `backlight_on write_errno≠0`, or 0x99 again after a
successful write, the next step is kernel-side. In `dsi_bridge_enable()`
or right after `cold_dsi_enable rc=0` in the cold path, send
`DSI_CMD_POST_ON_BACKLIGHT` and clear `need_power_on_backlight`, guarded
by `fx3_cold_ready`. A second option is an `FX3SEL` diagnostic print of
`need_power_on_backlight`/`post_power_on` in `check_status`. Either one
changes `msm_drm.ko` (a two-member delta with the ABI gates).
