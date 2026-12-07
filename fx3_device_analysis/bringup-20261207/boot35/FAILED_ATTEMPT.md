# boot-35 (USB PD-PHY io-channel repoint, base phandle) — FAILED, superseded by boot-36

**Status: flashed, did not fix USB. Kept as evidence for the dtbo phandle-shift finding.**

Image: `boot-integrated-35-usb-pdphy-enforcing.img`, SHA-256
`9c50a0398cc621664f66cd421117cc40cc29248a5a5e8eea812b24ab733ba62b` (90,669,056 B).
Delta vs boot-34: DTB only, `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700`
gets `io-channels = <0x6e4 …>` (the SMB5 charger phandle **as numbered in the
base DTB**) and `#io-channel-cells = <1>`.

## Live result

- boot partition SHA readback PASS, system booted normally.
- Runtime DT did receive the change (`/proc/device-tree/.../io-channels` read back
  as `000006e4`, `#io-channel-cells` = 1).
- `/sys/class/udc/` still empty; `88e8000.ssphy` and `a600000.ssusb` still
  deferred on the PD PHY; PD PHY still unbound.
- Manual rebind reproduced the probe failure:
  ```
  OF: /soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700: could not find phandle 1764
  ERROR: could not get IIO channel ...:pd_active(0)
  usbpd usbpd0: failed to get pd_active iio channel
  qpnp-pdphy ...: usbpd_create failed: -19
  ```

## Why it failed (the finding this boot produced)

The running DT is not the boot DTB alone: the bootloader merges the stock
`dtbo` overlays, and that renumbers the base-DTB phandles by **+0xdf**. Live
evidence from this boot:

| node | base DTB phandle | runtime phandle |
|---|---|---|
| `qcom,qpnp-smb5` (charger) | `0x6e4` | `0x7c3` |
| `vadc@3100` under `pm8150b@2` | `0x63e` | `0x71d` |
| `qcom,usb-pdphy@1700` | `0x643` | `0x722` |

Properties supplied by the stock dtbo overlay are fixed up correctly (the
charger's own `io-channels`, the PD PHY `vbus-supply`/`vconn-supply`), but
base-DTB-only properties such as the PD PHY `io-channels` we just added are
copied verbatim into the merged node, without renumbering. So a base-numbered
phandle can never resolve at runtime; the value must already be the runtime
phandle. boot-36 does exactly that (`0x7c3`).

## Note on evidence

The live capture for this boot was written to `live-boot35-verify.txt` and was
later overwritten by the boot-36 capture because both used the same helper
script path. The failure lines above are transcribed from the live console
output of this boot; the image, DTB diff and validation gates in this directory
are unmodified.
