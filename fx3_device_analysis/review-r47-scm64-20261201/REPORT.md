# r47 Find X3 QSEE SMC64 candidate

The offline candidate uses option A. It routes legacy QSEE and the QTEE bridge through the vendor SMC64 transport selected by the DTB's one-byte compatible change. The earlier device control isolated the reset to enabling the mainline match on `/firmware/qcom_scm`. The precise instruction that triggers the reset remains unresolved.

## Device evidence used

- The original matching DTB reset the r47 kernel before the helper and yielded no FX3 records. The same r47 Image with the one-byte no-match DTB reached Android 17 userspace, with 5102 parser-valid reserve5 records, 266 FX3ADB/FX3COL records and a completed collector.
- In the no-match capture, `/dev/qseecom` returned ENOENT at 6, 13 and 25 s. The daemon was restarting at 13 and 25 s. The recorded reboot request came from `/system/bin/reboot` via `sys.powerctl=reboot,bootloader` at 64.600 s.
- The r46 control booted with the original DTB and hung with the recompiled DTB. This candidate starts with the original binary and changes only offset `0x68843` from `0x6d` to `0x78`. The result is byte-identical to the no-match control DTB.

Evidence paths are `../../e4f-r47-run-20261201T143805Z/post/`, `../../e4f-r47-run-20261201T143805Z/post2/` and `/tmp/opencode/r47-scmnomatch-parsed/reserve5-log.txt`. The control logs also show an r46-initramfs SCM module reporting SMC64 after userspace module load. The built-in mainline probe being bypassed on the vendor node is distinct from that module path.

## Implementation

- Patch 0006 removes the QSEE dependency on `qcom_scm_is_available()` and `__get_convention()`. The QSEE availability check requires the enabled `/firmware/qcom_scm` marker `qcom,scx` and rejects the generic compatible. The verified DTB contains only `qcom,scx` on that node. The built-in mainline driver table does not match it.
- Both QSEE entry points use the vendor Find X3 4.19 SMC64 ABI, including FNID owner/service/command, x1 arginfo, x2–x5 arguments, x6 initialized to zero and x0–x6 carried across interrupted re-entry. The signed 32-bit transport status and x1–x3 result words follow the vendor call wrapper. Extended arguments are passed in flushed bridge memory. `scm_call2` uses 67 busy retries with 30 ms delays. `scm_call2_noretry` returns the busy status to its caller after the first completed SMC attempt.
- This is a platform opt-in. Firmware acceptance still gates publication. The first secure operation is the vendor bridge enable call `0x42000c1c`, followed by bridge creation and the QSEE feature query. Default and reserved bridge setup, CMA validation and ION registration still gate `/dev/qseecom`. The DTB retains `qcom,appsbl-qseecom-support`, which is the condition under which vendor 4.19 skips the app-region notification. The ioctl, listener and ION implementation from 0001–0005 is preserved.
- Patch 0007 records the start of bridge setup, setup errors and one-time userspace dispatch markers for listener registration, TA lookup and TA send. Dispatch markers include the task name and function ID. They identify an attempt and can appear before transport setup returns an error. They do not record arguments, payloads or firmware results.

The reference is `/home/bruce/oplus_kernel_sm8250/android_kernel_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/drivers/soc/qcom/scm.c` and its sibling `qtee_shmbridge.c`. Mainline convention discovery differs from the vendor INFO request and resume sequence. The available evidence does not justify option B.

## First runtime checkpoint

Expect `/dev/qseecom` at 6, 13 and 25 s if bridge setup succeeds. At 6 s the daemon may still be starting. By 13 and 25 s expect it to be running without restart churn. Require a qseecomd listener-dispatch marker by the end of the 25 s collection window. If the Keymaster service chooses the QSEE route, look for its TA lookup and send markers in the same window. Attribute each marker using the logged task name and correlate it with secure status or service logs. A listener attempt alone does not establish a Keymaster transaction.

Boot, bridge acceptance, node permissions, daemon stability and Keymaster remain unverified on this Image. The vendor boot-failure policy at approximately 64 s was left intact. If a later authorized run resets before collector output, the narrow unresolved question is whether the first bridge-enable SMC returned. Preserve that first capture. The smallest follow-up would be to bracket enable with persistent early breadcrumbs and stop before the next SCM operation to isolate the return.
