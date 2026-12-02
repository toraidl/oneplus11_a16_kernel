# E5as offline build: bounded wait for the backlight node, then write

**Result: all gates PASS. No blocker.**

| Artifact | SHA-256 | Size |
|---|---|---|
| `E5as-helper-backlight-wait.img` | `e63dafa425fb46e6a7809b85448f52549e3a926d2fe631896d9b5da4f62ce41e` | 79,908,864 |
| `work/initramfs-e5as.cpio.gz` | `f59c5b6dcdf17ce17b03e47307410472b3a2644f065acd27ccbc0a3be755adfb` | 37,448,220 |
| `work/fx3-drm-test` (packed helper) | `746a6352c8dee404c8e4371bceaa14d5611590e83417f1e993e15732dff0a688` | 2,166,080 |
| `src/fx3-drm-test.c` (patched) | `f4ef249ff60b8a855d6c12b225abdfd17c2c118fd5dd0bb95eaaab68c930393e` | |
| `PATCHES/0001-helper-backlight-wait.patch` | `1464d7aa7a0f84368db97db3c56b1ebc2aa830a0c507f2b564bf2833ba8c396a` | |

The base is E5ar (`49a5d4f0…`, helper `b114f43f`, source `8016b241`).
Checksums are in [SHA256SUMS](SHA256SUMS) and the delta in
[delta-manifest.tsv](delta-manifest.tsv). The full run is in
[build-and-gate.sh](build-and-gate.sh) and
[build-and-gate.log](build-and-gate.log).

No device was accessed and nothing was flashed. Only this directory was
written. Nothing was committed. There is no kernel-side 0x29 fallback and
no retry after the wait.

## Why

In E5ar, `backlight_on level=400 write_errno=2` fired at `t_ms=3141`. All
three readbacks returned errno 2, because
`/sys/class/backlight/panel0-backlight` did not exist yet. By T+14 s it
existed (brightness 4095, bl_power 0). The ESD check then read 0x99 at
8.177 s, because 0x29 was never sent. The fix is to wait for the node.

## Exact change (`backlight_on()` only, [logs/applied-diff.txt](logs/applied-diff.txt))

```c
#define BL_WAIT_MS 4500
#define BL_POLL_MS 100
...
	int64_t start = boot_ms(), waited;
	bool ready;

	mark("backlight_wait start path=%s timeout_ms=%d poll_ms=%d", ...);
	for (;;) {
		ready = access(BL_DIR "/brightness", W_OK) == 0;
		waited = boot_ms() - start;
		if (ready || waited >= BL_WAIT_MS)
			break;
		(void)sleep_until(boot_ms() + BL_POLL_MS);
	}
	if (!ready) {
		mark("backlight_wait ready=0 waited_ms=%d errno=%d", BL_WAIT_MS, errno);
		return;
	}
	mark("backlight_wait ready=1 waited_ms=%" PRId64, waited);
	/* unchanged E5ar body: read bl_power, open/write "400\n", read brightness/actual */
	mark("backlight_on level=%d waited_ms=%" PRId64 " write_errno=%d ...", ...);
```

### Wait and timeout

- `start` is taken at the call site, immediately after the
  `post_commit_crtc` mark.
- **The check:** each pass runs `access(…/brightness, W_OK)`; the node
  counts as ready when that succeeds.
- **The loop is bounded:**
  - it exits on `ready` or on `waited >= 4500` ms (`CLOCK_BOOTTIME`);
  - each sleep is an absolute 100 ms `clock_nanosleep`, retried only on
    EINTR;
  - it runs at most about 46 passes and cannot loop forever.
- **On timeout:** one `ready=0` line (with the last `access` errno), then
  return. No write and no retry. `run_kms` returns 0 as before, the worker
  keeps master until 12 s, and the kernel ESD check runs on its own
  schedule.
- **On success:** one `ready=1 waited_ms=<n>` line. Then the E5ar
  write/readback runs once, and its `backlight_on` marker now includes
  `waited_ms`.
- `actual_brightness=0` is not treated as failure: nothing branches on
  the readbacks.

### Call-site ordering

These are unchanged from E5ar ([helper-gate.txt](helper-gate.txt)):

- `fx3-drm-test.c:551`: the `post_commit_crtc` mark.
- `:553` `if (match)` → `:554` `backlight_on();` → `:555`
  `return match ? 0 : 2;`.
- Exactly one call site.

### Timeline effect

The wait runs inside the worker, so `run_kms` returns later, by at most
about 4.6 s, roughly 7.7 s boot time.

- The supervisor's `KMS_DEADLINE_MS` (8000) only logs; it never kills the
  worker, and `WATCH_END_MS` is 53 s.
- The 5.4 s `clock_count phase=idle` sample is skipped if the wait runs
  past 5.4 s.
- The 9.8 s `after_esd_window` sample and the 12 s master release are
  unaffected.

### Debugfs guard

The applied diff touches nothing outside the `BL_*` defines and
`backlight_on()`. `open_debugfs`, `write_u32_dbg` and `debugfs_guard` are
byte-identical to E5ap/E5ar: private mount namespace, `enable=0`,
`panic=0`.

## Gates

| # | Gate | Result | Evidence |
|---|---|---|---|
| 1 | E5ar image `49a5d4f0` and ramdisk `f34d3885`. Helper `b114f43f`, mdss-pll `8c081250`, msm_drm `45ab9c59`, dispcc `dd866fe9`, options `d8de2285`. The E5ar source `8016b241`, the patch `1464d7aa` and the new source `f4ef249f`. Image, DTB, cmdline and r47m-sg. | PASS | [logs/gate1-input-hashes.txt](logs/gate1-input-hashes.txt) |
| 2 | `patch --fuzz=0 -p1` on the E5ar source applies with no offset or fuzz, and the result equals `PATCHES/fx3-drm-test.c`. | PASS | [logs/patch-0001.log](logs/patch-0001.log) |
| 2 | Static AArch64 build, NDK r28c, `-static -O2 -Wall -Wextra -Werror`. Zero diagnostics, and two builds are byte-identical (`746a6352`). The strings include the three `panel0-backlight` paths, `backlight_wait start …`, `backlight_wait ready=0 waited_ms=%d`, `backlight_wait ready=1 waited_ms=` and `backlight_on level=%d waited_ms=`. | PASS | [helper-build.log](helper-build.log), [helper-gate.txt](helper-gate.txt) |
| 3 | Strict newc delta: 94 records on both sides, with only `fx3-drm-test` replaced (only `c_filesize` changes in its header). The other 93 records are raw-byte identical, with the four pinned payloads re-hashed. Boot v2: Image, DTB and cmdline byte-for-byte, image length unchanged, only the ramdisk size field (37,447,876 → 37,448,220) and the payload differ. `offline-gate.py` GATE1–6 = 0 with `RESULT PASS`, and the output is identical to a fresh run on the E5ar image. | PASS | [strict-delta.txt](strict-delta.txt), [member-readback.tsv](member-readback.tsv), [payload-readback.txt](payload-readback.txt), [offline-gate.txt](offline-gate.txt) |
| 4 | Wait loop, timeout, ordering and guard audit, as above. The script asserts a single `for (;;)`, the `waited >= BL_WAIT_MS` bound, and that `ready=1` comes before `open()`. | PASS | [helper-gate.txt](helper-gate.txt) |

**Labelling note:** the build script was adapted from E5ar, and some names
were not updated:
- `payload-readback.txt` labels its two header columns "E5aq | E5ar";
  they are E5ar | E5as.
- The baseline gate files `logs/offline-gate-e5aq-baseline.txt` and
  `logs/offline-gate-diff-vs-e5aq.txt` were generated from the E5ar image.

The values are correct. Only the labels are stale.

## Residual risks

- **The node may register after the ESD check (~8.18 s).** If it appears
  later than 4.5 s after frame A, the run shows `ready=0`. If it appears
  between about 8.1 and 8.2 s, ESD may still fire before the 0x29 write.
  `waited_ms` records the actual latency either way.
- **0x29 may not take effect.** If the write succeeds and ESD still reads
  0x99, the next step is kernel-side post-on instrumentation/fallback, not
  another helper retry.
- No `.ko`, DTB or cmdline change, so the ABI and the stock recovery path
  are unchanged from E5ar.

I produced no `ALLOW_RUN` file. The one-boot plan is in
[TEST-PLAN.md](TEST-PLAN.md).
