# Draft patches (not applied)

This directory contains exactly one draft artifact: `firmware-qcom-scm.dtsi`.

- It is a **DT prerequisite**, not a driver source fix.
- It exists because the frozen effective tree has no `compatible = "qcom,scm"`
  node, while the 5.15 EUD driver's secure path unconditionally calls
  `qcom_scm_io_readl()`, which dereferences `__scm->dev`.
- It is not applied by this task. No shared source, build output, PROGRESS,
  PROGRESS-like file, or other candidate was modified. No build/boot was run.

## Where it must be applied

Apply to the **base DTB packed into the temporary boot image**
(`.../hsphy-dpdm-smb5-20261129/source/input/mask-baseline/dtb-v3e.dtb`),
before the stock DTBO is applied by the bootloader. Do not apply only to the
post-overlay effective DTB: the bootloader re-applies stock `dtbo.img` entry 0
at boot (`androidboot.dtbo_idx=0`).

Equivalent one-off DTB edit (illustrative, not executed):

```sh
fdtput -c dtb-v3e.dtb /firmware/qcom_scm
fdtput -t s dtb-v3e.dtb /firmware/qcom_scm compatible qcom,scm
fdtget -t s dtb-v3e.dtb /firmware/qcom_scm compatible   # expect: qcom,scm
```

The normal candidate builder should apply it as a DTS fragment together with
the existing `gpio-reserved-ranges = <28 4>, <40 4>` base patch, so the packed
base DTB differs from the accepted one only by this node.

## Hard gates before `eud.ko`

1. Live DT has `/firmware/qcom_scm/compatible == "qcom,scm"`.
   If the bootloader drops the node, stop; do not load `eud.ko`.
2. `/sys/bus/platform/devices/firmware:qcom_scm/driver` exists.
   If SCM is not bound, stop; loading `eud.ko` would oops/panic in PID 1.
3. `msm-dwc3` driver is still not registered; `a600000.ssusb` still unbound;
   `/sys/class/udc` still absent.

## Do not

- Do not add `reg`, `clocks`, `resets`, `qcom,dload-mode` to this node.
- Do not add a mapping of `0x88e2000` to EUD (HS PHY owns the first 4 bytes).
- Do not remove `qcom,secure-eud-en` from the EUD node to bypass SCM.
- Do not write `/sys/module/eud/parameters/enable`.
- Do not load `dwc3-msm.ko`, `phy-msm-ssusb-qmp.ko`, `phy-generic.ko`,
  `usbpd.ko`, `qpnp-pdphy.ko`, or `redriver.ko` in this candidate.
