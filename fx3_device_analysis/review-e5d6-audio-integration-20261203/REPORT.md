# E5D6-audio integration spec (stripped hold + full-boot + vendor DLKM rebuild)

Offline spec only. No phone boot, reboot, flash, fastboot, partition
write, commit or push was performed or is authorized by this package.
No image was built: this directory is an analysis + build plan, and its
scripts are the executable form of that plan for a future reviewed run.

## 1. Mandate and name

Open a parallel audio integration line per the Sol closeout committed
as `3dec543ee` ("stripped QMI-first GLINK hold + full-boot branch +
27 vendor audio DLKM 896-vs-960 rebuild + daemon/HAL/playback
verification").

- Audio line name: **E5D6-audio**. The display line already owns the
  name E5D6 at `review-e5d6-display-prod-20261203/`
  (`E5D6-kona-display-prod.img`, SHA re-read `55225f7d…`); this audio
  line lives in its own review dir
  `review-e5d6-audio-integration-20261203/` and never collides with it.
- Base kernel image referenced throughout: E5D4
  `E5D4-kona-audio-glinkhold.img`, SHA re-read from
  `review-e5d4-audio-glinkhold-20261203/SHA256SUMS`:
  `bd3a90ce47cdd36ac0888ce1729f29e8839c627cd38d9f590a8b58e751c57cad`.

## 2. What E5D4 proved (M1 closed) and what it is NOT

E5D4 run 1 (see `review-e5d4-audio-glinkhold-20261203/RUN-1-FINDING.md`):
gate start 6.87 s, 5 APR holds, `listener_match txn=0` at 6.967 s,
wire reply, `pdr_listener_result result=0 state=0x1FFFFFFF
origin=remote`, `ispdup=1`, `apr_allow reason=listener+6s` at 17.13 s,
post-gate APR answered `rc=0`. QMI-first ordering works; kernel
ordering work is CLOSED.

**E5D4 itself is NOT a full-boot image and cannot be the runtime
base.** Its ramdisk is the audio-diagnostic lineage (E5D1: 98 DLKMs,
audio transport + trace). On every audio-line boot, init reaches
`post-fs` and then `vold` stalls in `mountFstab` waiting on
`keystore2`, so class main is never reached, `vendor.pd_mapper`
(class core) never starts under init supervision (only the
mechanism-(c) helper spawn at ~6.9 s works around it), and
`vendor.adsprpcd_audiopd` / `vendor.audio-hal` / `audioserver` can
never launch. The Sol closeout states this explicitly: "E5D4 cannot
reach Audio HAL itself (vold/keystore2 stall blocks class main;
vendor DLKM modprobe fails)". Any plan that re-uses E5D4's ramdisk
as the runtime base repeats that stall by construction.

## 3. Ramdisk/init differences: E5D4 lineage vs full-boot lineage

Verified offline in this session by unpacking both images with their
own review tooling (hashes below re-read from files, never memory):

| Item | E5D4 lineage (E5D1 base `1748aed4…`) | Full-boot lineage (E5D0 base `e9207919…`) |
|---|---|---|
| Kernel Image | `94c4cc16…` (41,875,968 B) | `94c4cc16…` byte-identical — same kernel, transplant keeps ABI |
| DTB | `8292b299…` (audio-diag lineage) | `b38ae4b5…` (E5BJ lineage, display/GPU). DIFFER — keep E5D0 DTB; gate FDT audio/LPASS nodes offline (risk §9) |
| Ramdisk DLKMs | 98, incl. 11-entry audio transport set in `modules.load` (idx 67–84: `qcom_glink`, `qcom_glink_smem`, `qcom_glink_spss`, `glink_probe`, `qrtr`, `qrtr-smd`, `qmi_helpers`, `qcom_sysmon`, `pdr_interface`, `frpc-adsprpc`, `q6core`) | 71, **zero** audio transport modules (verified: no glink/qrtr/pdr/adsprpc/q6core/sysmon/apr/audio entry; full `modules.load` quoted in build plan). Audio must be transplanted in |
| `fstab.qcom` | `572fa747…`, 11,129 B | `572fa747…` byte-identical — "fstab byte-identical" holds trivially |
| `init`, `init.stock`, `oplus.fstab`, `fx3-early-adb` | `90d0087e…` / `8773fd85…` / `dfddad1b…` / `f8506cdb…` | byte-identical across branches |
| Helper `fx3-drm-test` | `97eef80b…` (= E5C4, mechanism c) | `89707478…` — DIFFERENT build. Carry the E5D1 helper byte-identically (`97eef80b…`), gate it |
| bootconfig footer | none | `kernel.firmware_class.path="/vendor/firmware"` (52 B, xbc `0x1170`) — keep; vendor firmware path needed by GPU/audio firmware loads |
| TEE (`qseecom.ko`+`sg.ko`), `msm_drm`/`msm_kgsl` | absent | present (r47m-sg lineage): `keystore2` AIDL found, `/data` mounted, `vold`/`zygote`/`system_server` start |
| Userspace reach (device evidence) | `post-fs` then vold/keystore2 stall; class main never reached | E5D0 run2/run3: `system_server` from ~26 s, SurfaceFlinger up, bootanim attempted (framework crash-restarts around media/camera HALs — expected pre-audio state, not a blocker for audio bring-up) |

Init delta summary: same `init`/`fstab`/early-adb; the full-boot
lineage additionally carries the TEE/display module set and the
firmware bootconfig that unblock `vold`→`keystore2`→class main.
**Integration base: `E5D0-kona-kgsl-full.img`, SHA re-read from
`review-e5d0-kgsl-full-20261203/SHA256SUMS`:
`e92079192ddc89a2cef32e4848497c230879d9e349d83e64c55ba6dcea4ae262`.**
Not E5D5 (unbooted single-cell DT experiment) and not E5D6-display
(run 1 M2: preemption-postamble page fault, display dead — orthogonal
line, keep separate). E5D5's UBWC cell is display-only and stays out
of the audio image (E5D0 DTB kept byte-identical).

## 4. Stripped hold: exact delta vs E5D4

Only ONE module is rebuilt. Everything else in the transplant set is
carried byte-identical from the E5D1 ramdisk:

- **Rebuilt: `qcom_glink.ko` (stripped).** Sources: pristine tree +
  E5C7 + E5C9 deltas (provenance chain per `build.sh`), then the
  stripped hold patch (to be authored as `src/qcom_glink_native-e5d6.patch`):
  KEEP the QMI-first hold (`__qcom_glink_send`, lpass +
  `apr_audio_svc` only, `return -EAGAIN` before intent selection/FIFO
  write; gate `min(listener+6s, lpass_start+30s)`, one-shot
  `apr_allow`), KEEP the listener matcher (TX-success-gated,
  `ret==0 && left_size==0`), KEEP the E5C9 `glink_tx_corr` /
  `glink_rx_done_corr` decodes (listener-entry + consumption proof
  without per-write spam), KEEP exactly five marker lines
  (`gate=start`, `gate=armed`, `listener_match`, `apr_hold`,
  `apr_allow`). DELETE the FIFO throttle block
  (`fx3_e5d4_fifo_*`, `fifo_throttle` lines), the RX_DONE throttle
  block (`fx3_e5d4_rxd_*`, `rxd_throttle` lines), and all E5D1
  per-write `fifo_tx` / `intent_sel` / `intent_dsp` / `rx_done_raw`
  spam. Net: hold + gate + 5 markers + corr decodes, zero throttles.
- **Reverted, not rebuilt: `frpc-adsprpc.ko`.** E5D4's throttle was
  TRACE ONLY (no behavior change), so the stripped image uses the
  E5D1 binary byte-identically — no `adsprpc_throttle` strings, no
  rebuild needed. Verified by gate (E5D1 hash).
- **Carried byte-identical from E5D1 ramdisk (9):**
  `qcom_glink_smem.ko`, `qcom_glink_spss.ko`, `glink_probe.ko`,
  `qrtr.ko`, `qrtr-smd.ko`, `qmi_helpers.ko`, `qcom_sysmon.ko`,
  `pdr_interface.ko` (keeps +15/+20 s PDR retries AND the
  listener-send/wait/result/indication + SSCTL markers the runbook
  needs), `q6core.ko` (E5D1 original, NOT E5D3 — unchanged).
- **Kept, not lengthened:** 6 s start floor (mechanism-(c) helper
  timing, unchanged binary), +15/+20 s PDR retries (carried
  `pdr_interface.ko`), watchdog TRIMMED (host-runner `WATCHDOG_S`:
  130 s → 90 s; M1 completes in <100 ms post-gate, 70 s ADB window
  is the evidence bound; shorter watchdog shortens the stock-return
  tail without touching the evidence window).

Stripped-hold verification markers (build gate, see `verify.sh`):
`qcom_glink.ko` MUST contain `FX3` hold strings
(`glink_hold gate=`, `listener_match`, `apr_hold`, `apr_allow`) and
MUST NOT contain `fifo_throttle`, `rxd_throttle`,
`adsprpc_throttle`, `FX3E5D1 fifo_tx`, `FX3E5D1 rx_done_raw`;
`frpc-adsprpc.ko` byte-identical to E5D1; imports/exports/CRC maps
unchanged vs E5D1 (zero import/export/CRC drift, same as every prior
audio package).

## 5. Transplant onto the full-boot base (build plan)

`build.sh` + `pack.py` in this dir implement the plan; exact gates in
`offline-gate.txt` (expected values, NOT RUN — no image built):

1. Verify bases: E5D0 image `e9207919…`, E5D1 image `1748aed4…`
   (`sha256sum -c` against their own `SHA256SUMS`, re-read at pack
   time). Verify shared kernel Image `94c4cc16…` in both.
2. Rebuild stripped `qcom_glink.ko` with pinned
   `clang-r450784e`, `LLVM=1`, frozen symvers (same provenance
   asserts as E5D4 `build.sh`: pristine→E5BV, +E5C7/E5C9→E5C9,
   +stripped→new; E5D1-intermediate assert dropped, replaced by the
   stripped-marker assert).
3. Transplant into the E5D0 ramdisk: 71 base + 11 audio entries = **82
   modules**. NOTE on the "71-module ABI" phrase in the tasking: the
   E5D0 base genuinely has 71 modules and zero audio transport, so a
   literal 71-file ceiling would delete audio entirely. This spec
   reads "71-module ABI" as the full-boot branch's ABI gate
   (vermagic `5.15.197-o-g5f6c469e916c-dirty`, `this_module` 960,
   zero CRC/load-order errors) and pins the file count at 82 =
   71 + 11, with `modules.load` = E5D0's 71 in order + the 11 audio
   entries in E5D1 relative order, and `modules.dep`/`modules.alias`
   spliced from E5D1 lines for the 11. Coordinator to confirm the
   reading before build.
4. Replace helper with E5D1 `fx3-drm-test` (`97eef80b…`, mechanism c
   byte-identical); keep E5D0 `fstab.qcom`, `init`, `fx3-early-adb`,
   DTB (`b38ae4b5…`), kernel Image, bootconfig footer.
5. Offline FDT gate: E5D0 DTB must expose the LPASS/IPCRTR-relevant
   nodes the hold depends on (compare against E5D1 DTB
   `8292b299…`; audio patches were module-only, no DT edits in the
   E5D1–E5D4 line, so any missing node is a base-difference risk —
   see §9).
6. Gates: vmlinux exports/CRC collision 0; `this_module`≠960 0;
   `__versions` mismatches/unresolved 0; load-order errors 0;
   payload readback (Image/DTB/bootconfig/helper/fstab/66 shared
   modules byte-identical to E5D0; 11 audio payloads = 10×E5D1 +
   1 stripped rebuild); stripped-marker assert; helper/fstab asserts.

## 6. Vendor DLKM rebuild (27 audio DLKMs, 896 vs 960)

- **Inventory (read-only, from
  `fx3_device_analysis/vendor_meta/vendor-file-list.txt`):** 31
  `audio_*.ko` ship on stock `/vendor/lib/modules`:
  `audio_adsp_loader`, `audio_ak4376`, `audio_apr`, `audio_bolero_cdc`,
  `audio_extend`, `audio_hdmi`, `audio_machine_kona`, `audio_max98937`,
  `audio_mbhc`, `audio_native`, `audio_pinctrl_lpi`, `audio_pinctrl_wcd`,
  `audio_platform`, `audio_q6`, `audio_q6_notifier`, `audio_q6_pdr`,
  `audio_rx_macro`, `audio_snd_event`, `audio_stub`, `audio_swr`,
  `audio_swr_ctrl`, `audio_tfa98xx-v6`, `audio_tx_macro`, `audio_usf`,
  `audio_va_macro`, `audio_wcd938x`, `audio_wcd938x_slave`,
  `audio_wcd9xxx`, `audio_wcd_core`, `audio_wsa881x`, `audio_wsa_macro`.
  Sol scope is 27 (`audio_q6_pdr` … `audio_machine_kona`); the exact
  27 are pinned at build time by an on-device `/vendor/lib/modules`
  + `modules.dep` audit (which of the 31 the audio path actually
  loads; codec extras such as `ak4376`/`max98937`/`tfa98xx` are the
  likely out-of-scope delta — stated as audit item, not assumed).
- **Mismatch source:** stock vendor DLKMs are built for the 4.19
  kernel ABI (`struct module` 896 B); the 5.15 kernel expects 960 B
  (`module_layout` CRC `0x0222dd63`, vermagic
  `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload
  modversions aarch64`). `strict_abi` rejects them at load
  (`this_module_size=896 expected=960`), so every `modprobe` of the
  audio path fails, `kona-mtp-snd-card` never probes, and
  `/proc/asound/cards` stays `--- no soundcards ---` (E5BV run
  evidence). Rebuild does NOT touch the kernel: it rebuilds the
  DLKMs against 5.15.
- **Source (present in checkout, read-only):**
  `oneplus11_a16/vendor/qcom/opensource/audio-kernel/` (`dsp/`
  incl. `audio_pdr.c`, `asoc/` incl. `kona.c` machine driver,
  `ipc/`, `soc/`, `config/`). Board mapping via
  `audio_kernel_vendor_board.mk` / `audio_kernel_modules.mk`;
  exact `.c`→`audio_*.ko` name mapping is a build-time audit item.
- **Toolchain (same pin as every gated package):**
  `kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e`,
  `LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`, frozen
  kernel output + symvers of the integration kernel (`94c4cc16…`
  Image), `KBUILD_EXTRA_SYMBOLS` chained as in E5D4 `build.sh`.
  Targets per module: vermagic match, `this_module` 960,
  `module_layout` CRC `0x0222dd63`, zero `__versions` mismatches
  against the 5.15 vmlinux CRC set (13,717 entries).
- **Delivery (NOT in the boot image):** vendor DLKMs live on the
  `/vendor` partition and cannot ship inside a `fastboot boot`
  ramdisk. Plan: stage the 27 rebuilt DLKMs via ADB to a staging
  dir, `insmod` in `modules.dep` order (or `modprobe -d` against a
  staged dep tree), then verify `kona-mtp-snd-card` probe +
  `/proc/asound/cards` non-empty (RUNBOOK.md PASS/FAIL). A
  vendor-overlay repack is explicitly out of scope for E5D6-audio.
- **Order dependency:** vendor DLKM staging is meaningless before
  the integration image reaches class main + UP + audiopd handoff;
  it runs AFTER the daemon-handoff markers (§7) go green.

## 7. Runbook summary (full sequence in RUNBOOK.md)

1. Boot integration image (own future `ALLOW_RUN`, one-shot rule,
   stock #155 identity pre/post, `STOP_ALL_TESTS` honored).
2. Kernel markers: `gate=start/armed` → `listener_match` →
   `pdr_listener_result … origin=remote` + `ispdup=1` →
   `apr_allow reason=listener+6s`.
3. Daemon handoff (logcat + kmsg): `pd-mapper` alive (mechanism c),
   `vendor.adsprpcd_audiopd` INIT TX/RX, `audiopd` INIT, APR CORE RX
   reaching userspace. PASS/FAIL per marker.
4. Audio HAL + playback smoke (only after 3 green):
   `vendor.audio-hal` registered, `audioserver` up, speaker test
   tone, mic record; `/proc/asound/cards` shows `kona-mtp-snd-card`.
5. Stock #155 recovery + identity re-check; single boot per image
   hash (one-shot rule); preserve first-run evidence before any
   reboot.

## 8. Gates (offline, must all PASS before any run)

- 82-module ABI + load order (71 E5D0 order preserved + 11 audio in
  E5D1 relative order), CRCs (0 mismatch / 0 unresolved / 0
  collisions), payload readback, helper `97eef80b…`, fstab
  `572fa747…`, stripped-hold marker asserts. Expected values in
  `offline-gate.txt`; `verify.sh` re-checks manifest + hashes.

## 9. Risks

1. **DTB gap (load-bearing):** E5D0 DTB `b38ae4b5…` ≠ E5D1 DTB
   `8292b299…`. Audio bring-up was proven only under the E5D1 DTB.
   If the E5BJ-lineage DTB drops/renames an LPASS/GLINK/APR node the
   transplanted modules bind to, the integration image fails before
   any hold logic runs. Mitigation: offline FDT node-compare gate
   (§5.5) BEFORE build; if nodes differ, the DTB delta becomes a
   reviewed micro-package of its own (never silently merged).
2. **"71-module" reading:** if the coordinator meant a literal
   71-file ramdisk, audio cannot be included (§5.3 documents the
   proof). This spec proceeds on the 82-file reading pending
   confirmation.
3. **Helper swap:** E5D0's helper (`89707478…`) is replaced by the
   E5D1 mechanism-(c) binary. If the E5D0 helper carries
   display-line duties beyond pd-mapper spawn, the swap regresses
   them. Mitigation: diff helper behavior strings offline at build
   time; display line keeps its own image either way.
4. **`-EAGAIN` propagation (inherited from E5D4):** held APR callers
   see immediate `-EAGAIN`; drivers that give up permanently on
   first failure stay down until the gate opens. Same class as the
   existing no-space path; PDR retries still fire. Unchanged risk,
   accepted for the stimulus.
5. **Vendor DLKM source drift:** `audio-kernel` in this checkout
   tracks a newer (OnePlus 11 / SM8550-era) tree; Kona-era
   compatibility (machine driver `kona.c`, WCD938x/SWRsap) must be
   confirmed at build time — wrong board config bricks the probe
   silently (no card, no crash). The `kona-mtp-snd-card` + asound
   check is the acceptance, not the build log.
6. **Display state:** E5D0 reaches `system_server` but E5D6-display
   run1 shows the display line itself is still M2-broken; audio
   verification uses ADB/logcat, never the screen. No display
   dependency is taken.

## 10. What this spec does NOT do

No image built, no phone operation, no commit/push, no vendor
partition write, no DTB edit, no kernel Image change, no display
change, no indication investigation (Rank 3 CLOSED per closeout).
