# Vendor image packaging — persistent SDX55M modem stack (r6)

## Role

You are packaging the already-validated runtime modem stack into the Find X3
`vendor` image so it works on every cold boot, with the ordering that S10 proved.

## Verified facts you must build on (do not re-derive from scratch)

- Working runtime sequence (S10, live): load `qcom_esoc` + `fx3_esoc_subsys_shim`
  (after `qpnp_power_on`), restart `vendor.mdm_helper`, then with **no MHI PCI
  driver loaded** `write start` to
  `/sys/class/remoteproc/remoteproc3/state`, wait for RC2 enumeration of
  `0002:01:00.0`, then load `mhi_dev_uci` (fixed, `acd5863c…`), `mhi_pci_generic`
  (r5, `06ef2cf1…`, needs `max_stage=4 defer_ms=200`), `fx3_rmnet_ctl`,
  `fx3_mhi_net`, and only then start `vendor.qcrild` / `vendor.qcrild2`.
  Starting qcrild before the modem makes MPSS never publish DMS/NAS/UIM.
- Result with that order: `gsm.version.baseband=Q_V1_P14`, `remoteproc3=running`,
  `subsys0=ONLINE`, 44 node-3 QRTR services, `rmnet_mhi0` present.
- Shipping module hashes (from `bringup-20261207/modem-fix/out` and
  `bringup-20261207/modem-r5/`):
  - `qcom_esoc.ko` `82a5bc1e…`
  - `fx3_esoc_subsys_shim.ko` `c7be789f…`
  - `mhi_dev_uci.ko` (fixed) `acd5863c886eacb09b84f6e685ea61ebaaded09aa459b49221004f8016021aed`
  - `mhi_pci_generic.ko` (r5) `06ef2cf1b5b87cdd86fbc09707bfec604f34f3dc4b7b502ed1ef3a2eb590f82f`
  - `fx3_rmnet_ctl.ko`, `fx3_mhi_net.ko` from `modem-r5/work/{rmnet-ctl,mhi-net}/`
- The vendor tree already has this pattern in
  `/home/bruce/coloros_port/build/portrom/images/vendor/etc/init/hw/init.fx3-5.15.rc`:
  `vendor_modprobe.sh -a -d /vendor/lib/modules/5.15 <names…>` services with
  `seclabel u:r:vendor_modprobe:s0`, started from `on post-fs` /
  `on post-fs-data`; `vendor.qcrild`/`qcrild2` are `disabled` in `qcrild.rc` and
  started by some existing trigger you must locate and respect.
- `mk_erofs.sh vendor` (repo root `/home/bruce/coloros_port`) builds
  `vendor.img`; the last validated image was 382,607,360 B and the rollback image
  hash was `86c38b4460…`.

## Task

1. Work on a **copy** of the vendor tree first, or snapshot it and record the
   pre-change image hash and `sha256sum` manifest. Never leave the shared tree in
   a half-modified state.
2. Add the six modules to `vendor/lib/modules/5.15/`, regenerate `modules.dep` /
   `modules.alias` / `modules.softdep` with the same `depmod` invocation the
   current tree used (find it; `depmod -b <root> 5.15.197-o-g5f6c469e916c-dirty`
   may need `-a`).
3. Add `vendor/etc/modprobe.d/fx3-modem.conf` with
   `options mhi_pci_generic max_stage=4 defer_ms=200`.
4. Extend `init.fx3-5.15.rc` (or add a new `init.fx3-modem.rc`) so that on every
   cold boot, in this order and **before qcrild is started**:
   - `fx3_modem_esoc`: modprobe `qcom_esoc fx3_esoc_subsys_shim`
     (after `fx3_input_modules` so `qpnp_power_on` is present);
   - `restart vendor.mdm_helper`;
   - trigger the rproc/ESOC power-on **in the background** (do not block init —
     in S10 this write could block until the modem boots), then wait for
     `/sys/bus/pci/devices/0002:01:00.0`;
   - `fx3_modem_mhi`: modprobe `mhi_dev_uci mhi_pci_generic fx3_rmnet_ctl fx3_mhi_net`;
   - start `vendor.qcrild`, `vendor.qcrild2` (and `vendor.ims_rtp_daemon` only if
     it was already started that way).
5. Find the existing trigger that starts qcrild today and make the ordering
   correct without breaking the non-modem path: if qcrild is started before the
   modem completes, the run must still work (i.e. gate the start on the modem
   bringup service finishing or on a property your service sets).
6. Validate offline and report: `vendor.img` size + sha256, EROFS build log,
   `modules.dep` diff, rc diff, file labels (`vendor_file` for the .ko, correct
   label for the script/rc), and a `SHA256SUMS`. Provide the exact `fastbootd`
   flash command for `vendor` and the rollback command with the old image hash.
7. Also record the fallback: if the rc/script ordering proves unworkable without
   a device, deliver the modules + `modprobe.d` + a *disabled* service and the
   documented manual `setprop ctl.start` sequence, so nothing breaks boot.

## Hard rules

- No device access, no flashing, no reboot, no `adb`.
- Do not modify `boot`/`dtbo`/`super`; only the vendor image tree.
- Keep the working `/home/bruce/coloros_port/build/portrom/images/vendor` usable:
  build from a copy, keep the original hash, write the new image to
  `fx3_device_analysis/bringup-20261207/vendor-modem-pack/`.
- Record every command and hash; SELinux labels must be correct or the modules
  will not load under Enforcing.

## Deliverables

`fx3_device_analysis/bringup-20261207/vendor-modem-pack/`:
`REPORT.md`, `vendor-modem.img` (or its path if too large), `build.log`,
`modules.dep.diff`, `rc.diff`, `SHA256SUMS`, plus the verification script.
