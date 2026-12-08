# Find X3 boot-43 resolution-switch candidate

Boot-43 uses the boot-41 image and adds one change to its display driver. When a
command-mode S6E3HC3 DMS transition changes the active width, the driver waits
8 ms before the first panel command. It compares widths before replacing the
old active mode and consumes the flag before sending the commands. The patch
uses `usleep_range(8000, 8100)` in the existing sleepable enable path.

The timing comes from the SM8250 4.19 reference at
`techpack/display/msm/dsi/dsi_display.c:8509`, commit `82dc751c64ad`.
That driver waits before `dsi_panel_post_switch()` when the width changes.
The runtime ID07 DT distinguishes FHD+ and QHD+ even at a fixed 120 Hz
([FHD+](../logs/live-fdt.dts#L25576), [QHD+](../logs/live-fdt.dts#L25862)).
Their link rates are 825.6 and 1372 MHz, and their DSC slices are 540×36 and
720×24. A same-width refresh-rate transition does not schedule the new wait.

## Offline verification

- Build and pack with `bash build-module.sh` and `python3 pack-boot43.py`.
  The patch stack applied with zero fuzz and the new patch passed kernel
  checkpatch with zero errors and warnings. The module built and stripped
  successfully. The AArch64 disassembly of `dsi_display_enable` confirmed the
  call to `usleep_range_state` with 8000 and 8100 µs before the DMS branch.
- [Validation](validation.json) records matching ABI, imports, exports and
  CRCs versus the module extracted from boot-41. It also records zero
  unresolved symbols and zero CRC mismatches.
- The packer confirmed the only changed ramdisk record is
  `lib/modules/5.15/msm_drm.ko`. Kernel, DTB, bootconfig, module load lists and
  all other ramdisk records matched boot-41. The image is 91,029,504 bytes
  (22,224 pages of 4096 bytes).
- Verify the local download with `sha256sum -c SHA256SUMS`.

## Real-device acceptance

The candidate has not been booted or flashed. For the reviewed run, verify
the target is PEDM00 / OP4E5D and preserve a hash-verified backup of its
currently installed boot image before writing boot. If boot-41 is installed,
its image SHA-256 is
`9811758fe33fec9169d21341397bf87bb4656f07c95f648727457ad566e8ea6d`
over 22,225 pages. Use the established physical-boot backup and readback
procedure. Verify the candidate SHA-256 over 22,224 pages before reboot.
Rollback is the verified image that was installed immediately before the test.

Hold the refresh rate at 120 Hz, verify the active physical mode using
SurfaceFlinger, and alternate FHD+ → QHD+ → FHD+ for up to three round trips.
Capture the kernel log across the switches and stop at the first artifact
or new driver error. Each actual width change should have one
`FX3 S6E3HC3 resolution switch to …: wait 8 ms` line.
Acceptance needs a clean picture in both directions and no new
`fifo_first`, `Command transfer failed` or `PANEL_DEAD` events.
