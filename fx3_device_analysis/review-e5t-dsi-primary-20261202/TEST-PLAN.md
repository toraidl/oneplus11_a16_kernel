# E5t single reviewed temporary boot

## Offline gate

1. Verify the accepted [E5s artifact manifest](/home/bruce/kernel_build/fx3_device_analysis/review-e5s-sol-splash-20261202/SHA256SUMS) and [patch input hashes](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-primary-20261202/patches/BASE-SHA256SUMS). In an isolated copy of its `src/display-drivers`, apply E5t patches 0001 through 0006 in numeric order with `patch --batch --forward --fuzz=0 -p1`. The E5s changes are already present. Confirm zero offsets and compare the post-apply hashes. [Apply check](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-primary-20261202/patches/APPLY-CHECK.txt)
2. Rebuild only `msm_drm.ko` with the E5s build configuration. Carry the E5s `arm_smmu.ko` SHA-256 `e4d0216d596864ae5231bea7b269d904e99b6548719f4e8fa5900aeff572bd56` and boot DTB SHA-256 `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66` byte-for-byte. Pin the unchanged kernel, command line, all other modules and initramfs contents against E5s. Confirm KMI/CRC, load order including dispcc and external PLL dependencies, boot-size gate, and packed readback. The initramfs should differ only in the replacement DRM module.
3. Read back the effective DT with the stock overlay offline. Require exact `/soc/qcom,dsi-display-primary`, excluded secondary and writeback under the driver match, no `qcom,secure-buffer`, unsecure SID 0x820/mask 0x402 and early-map, and the direct-map phandle to `0x9c000000–0x9e2fffff`. Confirm effective boot-panel selection resolves to the reviewed DSI0/PHY0 ANA6706 command-mode default, with declared supplies, TE GPIO/source, LP11, native modes/DSC, stock reset/pinctrl and external PLL parents. If panel selection or topology differs, halt review before arming. Arm the new exact image hash only after offline review.

## One boot and capture

1. Verify the one authorized USB serial, PEDM00/OP4E5D, kona, slot, exact stock 4.19.325 #155, healthy boot-completed and boot ID. Confirm STOP gate and new-image authorization. Save first pre-image and hashes in a fresh run directory. Any permitted device write remains confined to the last 2 MiB of the 64 MiB reserve5 partition.
2. Confirm the corresponding fastboot USB serial. Attempt exactly once.

   ```sh
   timeout 60 "$FASTBOOT" -s "$REVIEWED_FASTBOOT_SERIAL" boot "$REVIEWED_E5T_IMAGE"
   ```

   Save output and result. Ambiguous transfer consumes the attempt. Allow the reviewed 120-second window for 5.15 ADB or new-boot-ID watchdog recovery. Keep the approved stock physical recovery path available, as E5l needed it.
3. Capture early and post-collector dmesg, loaded modules, USB history, device/boot ID, DRM sysfs card/link/status and modes, unsecure child driver and group, reserved regions if exposed, deferred devices, and available DRM state without a forced connector probe. Capture natural first commit/TE/frame evidence if it happens on the same boot. Avoid panel or link writes, synthetic modeset, clock debug writes, regulator toggles, manual ESD tests and module unload. Operator observation of visible output can supplement the logs.
4. Record runtime outcome and return to the same stock slot/build via the reviewed reboot path. If ADB never appears, preserve host evidence and use the approved stock recovery path. Keep the full reserve5 post-image, tail, pstore if readable, new stock boot ID, hashes and sequence-gap report. Compare outside the permitted tail. Retain raw captures and STOP on failure, including a full wedge and physical reset. No second candidate boot follows.

## Expected marker order

| Boundary | Expected positive evidence |
|---|---|
| Stream and client | Imported SME6, SID `0x820`, mask `0x402`, CB5 and handoff count 5. One `mdp_ns` unsecure child. Secure client remains skipped. |
| Primary probe and bind | Secondary skip, external Kona PLL and CTRL/PHY probe available. `FX3SEL E5T panel_vote_before` / `panel_vote_after rc=0`, then `panel_bind_before` / `panel_bind_after rc=0`. |
| S1 and CTL MMIO | Existing `FX3SEL MDP-only splash identity mapping verified` and `MDP-only S1 enabled` messages. Then `FX3SEL E5T ctl_read_before ctl=N` / `ctl_read_after ctl=N intf=...` pairs. Expect DSI0 mask `0x2` on the selected CTL. `splash_route ctl=N lm=... dsc=...` must agree with the selected mode's LM/DSC topology. |
| Display link | `FX3SEL E5T splash_gdsc_before` / `splash_gdsc_after rc=0`, `splash_irq_before` / `splash_irq_returned`, `splash_clocks_before` / `splash_clocks_after rc=0`, and `brightness_handoff_before` / `brightness_handoff_after`. IRQ return is a boundary marker. Check controller IRQ registration success independently. |
| DRM | `Initialized msm_drm ... on minor 0`, `/dev/dri/card0` and exactly one connected primary DSI connector with valid modes. No secondary, writeback or secure child. Read back LM/CTL assignment and DSC/TE evidence where exposed. |

**Pass.** Same-boot primary connector and modes, validated E5s map/S1, matched firmware route and successful DSI splash clocks, no new SMMU burst, WARN/Oops, stuck T1, unsupported fallback or watchdog, followed by healthy stock return. A real modeset or panel scanout requires commit/frame/visual evidence. Record that layer separately if only the connector milestone is reached.

**Fail.** A route or map check error, lost before/after boundary with a hang, power/clock/TE error preventing a usable connector, wrong connector count, persistent splash fault, failed init unwind, ambiguous transfer, or missing required evidence. Preserve the original kmsg sequence and page-511 marker. If a before marker survives without its paired after, report the last completed boundary and the first potentially blocking operation with any sequence gap. Preserve STOP for coordinator review.
