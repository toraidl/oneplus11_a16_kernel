# E5D9 v5 audio integration audit and repair

**NO-GO for the combined boot image and vendor DLKMs.** The v5 GLINK/PDR diagnostic images build and pass the offline payload gates. The vendor APR and in-tree APR drivers both claim the Kona ADSP audio channel and export incompatible versions of `apr_send_pkt`. This blocks the combined load independently of the GLINK/PDR repair.

v4 is the reference at `4f159a72b`. v5 is a separate package for the coordinator. Its image, DT and module checks cover offline artifacts. Device testing and version-control operations were outside this implementation run.

## v4 re-audit

| Item | v4 result | Evidence |
|---|---|---|
| Ramdisk closure | PASS | The packed image reproduced E5D0's 71 entries and E5D1's 22 selected entries in the reviewed order. The regenerated pair lines are `qcom_glink.ko: qcom_ipc_logging.ko` and `pdr_interface.ko: qcom_glink.ko qmi_helpers.ko`. See `logs/dlkm-and-v4-elf-audit.txt`. |
| DT delta and bindings | PASS | The seven changed decoded paths are LPASS PAS, the GLINK edge, the APR child and APR services 3/4/7/8. The delta is identical to v3. v4 `pack.py:436` checks the merged PAS IRQ/SMEM and APR domain/services. The raw and merged trees contain no GPR binding. |
| Hold and SSR | FAIL | v4 `src/pdr_interface-e5d9.patch:165` reads the current epoch **after** the listener transaction has completed. The QMI generic responder selects by transaction ID and discards the source address. The indication side table at line 74 is global, keyed only by a 16-bit ID. The arrival hook at line 320 returns void, so rejection still reaches the queue. DOWN entries can exhaust the table because line 241 returns before consuming them. GLINK samples the gate at line 444 and uses it after dropping the lock, leaving the FIFO-write boundary unguarded. The 30 s timer starts at notifier discovery, so it cannot release the nonblocking CORE path if the notifier never appears. E5D4 dmesg already shows an APR hold at line 9451, before notifier discovery at line 9618. |
| Falsification instrumentation | FAIL | v4 `src/qcom_glink_native-e5d9.patch:344` writes a shared mailbox result. The log at line 610 can read the result of a different write, including when the APR attempt never made a mailbox call. Lines 596–598 count only the first APR attempt. The E5D1 formula needs every preceding LPASS FIFO write. v4's post-selection occupancy, intent ID and compile-time variant selection are present. |
| DLKM inventory and ownership | PASS for stock inventory and GPR exclusion. FAIL for APR coexistence and rebuilt cohort. | Stock metadata has 28 init names. The transitive stock ELF walk with `llvm-nm -u` and real exports exactly matches `modules.dep` and adds `audio_mbhc`, `audio_swr_ctrl` and `audio_wcd9xxx`. v4 Appendix C's SPF/PRM statement has no corresponding stock edge. The APR collision is detailed below. `staged-audio/` holds the 22 ramdisk additions. |
| Acceptance spec | FAIL | v4 `RUNBOOK.md:128` puts mapper spawn after UP. Line 140 attributes the mapper PID to init registration although the carried helper actually spawns the verified PID. The PID/fd and mic requirements at lines 175 and 211 are sound inputs to acceptance. The ordering and ownership conditions were corrected in the v5 runbook. |
| Image and ABI verifier | PASS for image pins, pair CRCs and regenerated dependency lines. FAIL for wrapper SHA coverage and negative C specificity. | All 14 v4 SHA entries independently matched. v4 `verify.sh:31` only resolves base SHA strings. The packer compared candidate image hashes. Negative C hit the generic unexpected-node assertion before the GPR branch. D1/D2 exercised the cmdline and init-magic checks. v5 verifies the text manifest, checks all init bytes and exercises the explicit raw GPR rejection. |
| Actual v4 compile | PASS | All three pairs have final CC/MODPOST/LD/BTF logs. Re-running `llvm-nm -u` matched the saved lists. GLINK has zero added imports. PDR imports the four expected bridge symbols with CRCs `33a026b6/246980e9/ae131471/1f0a2fb4` against the three independent `Module.symvers` files. All three v4 images reopened successfully. |

## v5 repairs and offline proof

- The LPASS-native timer starts at link start, including when locator/notifier discovery fails. It measures the deadline from link start or the current PD-outage rearm. Delay uses the same timer and starts only on the first accepted UP. The GLINK spinlock serializes timer, UP, SSR and the final APR FIFO write. A blocking sender rechecks its generation in the write path after wakeup. The CORE `rpmsg_trysend` path remains nonblocking.
- PDR captures the connection epoch before listener registration. Its QMI response callback checks the actual source against the request peer. Indication records carry generation and peer in the queue item, and admission rechecks both. Wrong peers are rejected before queuing. Teardown drains users before freeing lookup and queue state.
- First APR logging uses submission-local status. `submitted=0 mbox_rc=-ENODATA` means no mailbox call. A failed first attempt and the first actual FIFO write can both be captured. The E5D1 sequence counts all aligned LPASS TX writes, including READ_NOTIF. `seq` gives the submitted frame's extent and `rpos` estimates the consumer read offset. `rpos=-1` records ambiguity. `apr_resume` matches destination, opcode, token and length after a complete FIFO submission in the same generation.
- The compiler selects distinct `arm=hold`, `arm=delay` and `arm=bypass` strings. Only the delay arm includes delay code. The bypass arm has no deferred-frame `apr_resume` records by construction.
- Timer ownership moves from PDR to GLINK. v5 retains `audio_pd_up=0x33a026b6` and `get_gen=0x246980e9`. The two old timer/reset interfaces become `audio_pd_down=0xca42d225`. New GLINK vmlinux imports are `_raw_spin_lock`, `_raw_spin_unlock`, `del_timer_sync`, `mod_timer` and `jiffies`. PDR adds the vmlinux `complete` import. The packer pins all CRCs and verifies the exact import additions, 960-byte module extent, vermagic, and absence of module parameters. The pair's ELF-derived dependency lines remain the same.
- Image writes occur after section/readback and ABI validation. The verifier checks the text manifest, the candidate image SHA and the full /init bytes. Negative controls cover the DT delta, module closure, GPR, command line and a changed byte past the init ELF magic.

## Combined vendor APR blocker

The local Find X3 Kona source is under `/home/bruce/oplus_kernel_sm8250/android_kernel_modules_and_devicetree_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/vendor/qcom/opensource/audio-kernel/`. Its `ipc/Kbuild:186` selects `apr_dlkm` for APRv2 RPMSG. `ipc/apr.c:1211` initializes the APR TAL and `ipc/apr_tal_rpmsg.c:268` lists `apr_audio_svc` in the RPMSG ID table. Its platform node is `/soc/qcom,msm-audio-apr`. v5 still carries early `qcom_apr.ko` and its APRv2 child on the same channel for the diagnostic images. The two platform bindings therefore do not establish separate transport ownership.

The stock 4.19 `audio_apr.ko` exports `apr_send_pkt` at CRC `0xd93f171c`. The 5.15 early `qcom_apr.ko` exports it at `0x9a4d5908`, the value imported by early `q6core.ko`. The two APIs have different signatures in source. Linux rejects duplicate exported symbols at module load. Renaming the export alone would still leave two drivers competing for the same RPMSG device. Swapping drivers after early Q6 traffic would also require removing the early consumers and proving a safe ownership handoff.

The isolated vendor APR build first stopped at the unused 4.19 `<soc/qcom/scm.h>` include. Removing that include in scratch let APR compile and link. MODPOST reported unresolved audio notifier, sound event and IPC logging peers. The aggregate Kona compile probe records the next source compatibility error. The compiler probes used the pinned r450784e toolchain and configured 5.15 output in an isolated scratch copy. The scratch 5.15 APR ELF still exported `apr_send_pkt` at `0xd93f171c`. The aggregate probe hit a WMA Pro tautological comparison, then a private pinctrl include, a missing `compat_ptr` declaration and missing Android audio compress UAPI definitions. The latter include codec IDs, render modes, clock modes and codec metadata fields. See `logs/vendor-kona-build-probe-next.log`. This requires a source-level API port as well as resolving APR ownership.

The missing input for a combined build is a **5.15 Kona cohort with one APR transport owner**. The direct port path gives the compatible vendor APR stack sole ownership from first load, drops the competing in-tree APR and its early Q6 consumer from that combined image, and supplies an equivalent early readiness observation through the vendor Q6 stack. A bridge retaining early in-tree APR would have to implement the vendor consumer API over that same transport and build all consumers against it. Either design changes the audited diagnostic image closure and needs a fresh DT, symbol, CRC and ordered load audit using actual rebuilt ELFs. The stock 31-module manifest is a reference for that work.

## Reproduce the offline diagnostic build

From `/home/bruce/kernel_build`:

```bash
cd fx3_device_analysis/review-e5d9-audio-integration-v5-20261203
./build.sh --full
for arm in hold delay bypass; do
  python3 pack.py --full --variant "$arm" || exit
done
./verify.sh --self-test
```

The final compiled pair and symbol maps for each arm live in `work/variants/`, with compile and provenance logs under `logs/`. The per-arm ABI and image readbacks are also saved in `work/`. Image SHA-256 values are in `SHA256SUMS`. The combined hold remains offline under `ALLOW_RUN`.
