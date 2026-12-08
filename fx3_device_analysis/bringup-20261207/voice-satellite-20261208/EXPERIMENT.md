# Satellite MHI port to the upstream/GKI MHI host — first device load

## Why

The ADSP keeps opening the `mhi_sat` glink channel from boot
(`soc:adsp.mhi_sat.-1.-1` exists in `/sys/bus/rpmsg/devices/` with no driver).
The stock `mhi_dev_satellite` driver is built into the Find X3 4.19 kernel and
is required for the ADSP <-> SDX55M satellite MHI path used by the voice media
service.

The port has two blockers:

1. The kona DT in this image gives the ADSP glink edge `label = "lpass"`,
   while `mhi_satellite.c` looks up the subsystem by the stock name
   `"adsp"`.  Stock kona uses `label = "adsp"; qcom,glink-label = "lpass";`.
   Without the alias every rpmsg probe returns `-EINVAL` and retries forever.
2. The deployed `mhi.ko` is the **upstream/GKI 5.15** host (31 exports, no
   `mhi_misc`).  The 5.15 msm `mhi_satellite.c` calls
   `mhi_controller_get_base()`, `mhi_controller_get_numeric_id()` and
   `mhi_device_configure()`, which are inline stubs returning 0/-EINVAL in
   this build.  Replacing `mhi.ko` with the msm host would change all 31
   exported CRCs and require rebuilding cnss2, qca_cld3_wlan, qrtr_mhi and
   q6_dlkm (see `modem-fix/MODEM_FIX_REPORT.md` §2.3), so it is not an option.

## Change

`mhi_satellite_upstream.c` is the 5.15 msm driver ported to the upstream MHI
ABI:

- accept `lpass` as an alias for the ADSP subsystem;
- derive the numeric device id from the modem PCI BDF exactly like the msm
  misc layer (`MHI_NUMERIC_DEVICE_ID(dev, domain, bus, slot)`);
- use `pci_resource_start(pdev, 0)` as the controller base (stock
  `MHI_PCI_BAR_NUM` is 0, so this is the same value stock passes in the
  satellite HELLO);
- implement `mhi_device_configure()` locally against the upstream
  `struct mhi_ctxt` (`drivers/bus/mhi/host/internal.h` ships with the running
  kernel source) and `dl_chan->er_index/chan`;
- compile against upstream `struct mhi_device` (no `dl_event_id`, use
  `dl_chan->er_index`), use the 1-argument `mhi_prepare_for_transfer()`;
- drop IPC logging; log through printk.

Module imports only `__mhi_driver_register`, `mhi_driver_unregister`,
`mhi_prepare_for_transfer`, `mhi_unprepare_from_transfer`, resolved with the
CRCs extracted from the deployed `mhi.ko`.  vermagic
`5.15.197-o-g5f6c469e916c-dirty`, `depends: mhi`.

## Build

    ./build.sh   # build against .kernel-sources/e5-src,
                 # O=.kernel-sources/e5d9-v8-kernel-out,
                 # clang-r450784e, KBUILD_EXTRA_SYMBOLS=mhi-from-ko.symvers

    mhi_dev_satellite.ko  409,856 B
    sha256 c7cd7608951df0d504f4296d495d2e8b590e0ad198056ac367a8a27dbe82c525

## Device run 1 (2026-12-08 ~20:13)

- Clean boot of boot50c, baseband `Q_V1_P14`, SIM loaded, no satellite module.
- `insmod /data/local/tmp/mhi_sat_upstream.ko` returned **rc=0** (driver
  registration and the four ADSP_0..3 MHI probes completed); the rpmsg
  `mhi_sat` device had a driver bound after load.
- The adb shell session died immediately after `insmod_rc=0`, before the
  follow-up `dmesg`/binding checks.  The device then disappeared from the
  network (`No route to host`); it did not come back within 3 minutes.

So the port loads, but something in the satellite bring-up (HELLO exchange or
the ADSP's CTXT/START commands) hangs or resets the device.  The PHOENIX2.0
reserve slot should contain the last kernel lines; pull
`/data/local/tmp/fx3_crash/<next boot>/slot.bin` after the device is reset.

## Next

1. Reset the device (volume-up + power, as usual), pull the crash snapshot.
2. Read the tail of the slot: last satellite line tells whether the hang is
   in `mhi_sat_dev_probe`, `mhi_sat_connect_worker`/HELLO, or the rpmsg
   command processing (`fx3_sat_device_configure` / `mhi_prepare_for_transfer`).
3. If the hang follows HELLO, add per-command logging and stage the ADSP
   commands one at a time (HELLO only, then CTXT, then START) to isolate.
