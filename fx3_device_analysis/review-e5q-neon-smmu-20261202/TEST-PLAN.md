# E5q single reviewed boot

One temporary `fastboot boot` of E5q.  Purpose: validate the SMMU
handoff plus module-init unsecure client creation and the safe reg-DMA
unwind.  The plane-format fix (0004) is intentionally absent; a clean
plane-init failure without Oops is a pass for this stage.

## Preflight

Stock PEDM00/OP4E5D, kona, 4.19 #155, `boot_completed=1`, root,
bootloader unlocked from `/proc/cmdline`, key `d0b8bb1d…`.  Record
boot ID, clear only the last 2 MiB of `oplusreserve5`, save the 64 MiB
pre-image.  Arm `ALLOW_RUN` with image SHA
`368d97b9418d100d873aaf57bc00ed7eb15384d05776a6c075949951393b7996`.

## Boot and capture

`timeout 60 fastboot boot E5q-neon-smmu.img`.  Watch 120 s; if no 5.15
ADB but stock returns with a new boot ID, treat it as watchdog recovery
and capture the post tail automatically.  Capture dmesg, modules,
`/dev/dri`, `/sys/class/drm`, the two SMMU child devices, deferred
devices and a second dmesg after collector completion.

## Pass criteria (Boot 1)

1. `FX3SEL handoff-skip-init` records with a nonzero count and the
   expected display SID/context bank.
2. `FX3SEL` create before/after, `probing device
   qcom,smmu_sde_unsec`, `Created domain mdp_ns, secure=0`; the secure
   child may be skipped with `no qcom,secure-buffer`.
3. `skip connector` for DP/WB/DSI and progress to MDP mapping /
   `sde hardware revision:0x60000000`.
4. Either a zero-connector card, or the expected plane-format failure
   with a **clean** unwind: no `deinit_v1` Oops, no kernel BUG, ADB or
   stock recovery usable.

## Stop

STOP on identity mismatch, ambiguous transfer, no recovery, kernel
BUG/Oops, or a hang before `skip connector`.  Preserve the first-run
capture; do not rerun the same image.  Stock 4.19 #155 is the rollback
endpoint.
