# SSPHY extcon contract repair — final offline audit and core-patch handoff

Date: 2026-11-29. Exclusive output directory:
`/home/bruce/kernel_build/fx3_device_analysis/ssphy-extcon-contract-repair-20261129/`.

## 0. Scope, execution boundary, and verdict

No ADB, fastboot, ARTEMIS, device preparation/boot, SMC, MMIO access, manual module
load, or device-side command was performed. No subagent was used. Shared source,
shared Kbuild output, `PROGRESS.md`, prior candidates, original artifacts and other
workers' directories were not modified. Newly written files are confined to this
exclusive directory.

**Verdict: no semantically correct module-only repair was identified.** The smallest
evidence-supported repair is a frozen-core USB PHY framework patch that makes charger
cable notifier registration capability-aware. A private source patch is supplied at:

- `patches/0001-usb-phy-allow-incomplete-charger-cable-sets.patch`

The patch dry-run applies cleanly to a pristine copy of the target
`common/drivers/usb/phy/phy.c`. It has **not** been compiled into an Image here,
because the correct fix necessarily changes frozen core code and the instructions
forbid this worker from rebuilding the whole Image or presenting a pseudo-ready
candidate. There is therefore **no ready boot candidate** in this directory.

A future bind, if later achieved after root review and a proper core rebuild, would
only mean driver bind. It would not by itself mean PHY initialization, link training,
role switching, PD contract completion, or UDC/data function.

## 1. Input runtime fact

The reviewed runtime experiment for image
`7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9` and raw 4 MiB
capture `3be04cb2f01bb6a2e42a773058945e2b040ab823f02131d5cb63371cff6965f4` established:

```text
msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device
msm-usb-ssphy-qmp 88e8000.ssphy: register extcon USB SDP failed.
msm-usb-ssphy-qmp: probe of 88e8000.ssphy failed with error -22
```

The 13-entry register table, 144 init pairs, clocks, secondary-disabled state,
14-channel IIO association, 173 GPIO baseline, SMB5, PDPHY, and stock recovery are
accepted as established inputs. The `usb3_dp_phy_gdsc` dummy-supply message is not
treated as fatal and no supply was added or invented.

## 2. Binary/DT/runtime binding, not just source similarity

Static causal chain binding is recorded in `evidence/elf-vmlinux-string-binding.json`.

1. The exact SSPHY module used in the reviewed package is
   `a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d`; it is
   byte-identical to `oneplus11_a16/kernel_platform/out/kona-thinlto/dist/phy-msm-ssusb-qmp.ko`.
   Its relevant undefined import is exactly `usb_add_phy_dev`. It does not contain the
   `register extcon USB SDP failed.` string itself.
2. Frozen vmlinux SHA-256 is
   `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`.
   It contains exact symbols:
   - `ffffffc008b32234 T usb_add_phy_dev`
   - `ffffffc008b32040 t usb_add_extcon`
   - `ffffffc008d8a534 T devm_extcon_register_notifier`
   - `ffffffc008d89548 T extcon_register_notifier`
   - `ffffffc008d8a220 T extcon_get_edev_by_phandle`
   and the exact strings `register extcon USB SDP failed.`, `register VBUS notifier
   failed`, and `No separate ID extcon device`.
3. Existing independent binding evidence shows that objcopy reconstruction from this
   vmlinux yields the frozen Image hash
   `0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`, identical to
   the packed kernel in the 7216 candidate. Thus the failing code is frozen core
   code, not module-local code that can be repaired inside `phy-msm-ssusb-qmp.ko`.
4. Relevant frozen export CRCs in the kernel-first `b728...` symvers table are:
   `usb_add_phy_dev=0x4c3b0929`, `devm_extcon_register_notifier=0xe7a7ced9`,
   `extcon_register_notifier=0x7af8e0d5`, and
   `extcon_get_edev_by_phandle=0x2971dcec`.
5. In the effective DT, `/soc/ssphy@88e8000` has `extcon = <0x70b>`. Phandle
   `0x70b` is `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700`, compatible
   `qcom,qpnp-pdphy`. Runtime evidence independently shows `usbpd0` parented to the
   same `...:qcom,usb-pdphy@1700` device and that device bound to `qpnp-pdphy`.
6. The runtime ordering matches the chain: PDPHY/USBPD is already bound and active;
   the SSPHY observes one extcon phandle, reports no separate ID extcon, then dies on
   the first charger-cable notifier registration with `-EINVAL`/`-22`.

## 3. Provider cable facts

The target USBPD policy engine's static cable list is exactly:

```c
EXTCON_USB,
EXTCON_USB_HOST,
EXTCON_DISP_DP,
EXTCON_NONE,
```

It truthfully publishes peripheral role, host role, orientation/SS properties, and
DisplayPort lane state. It does **not** expose `EXTCON_CHG_USB_SDP`, `CDP`, `DCP`, or
`ACA`.

SMB5 was checked rather than assumed: `smblib_extcon_cable[]` is only
`EXTCON_USB`, `EXTCON_USB_HOST`, `EXTCON_NONE`. It likewise does not expose charger
cable IDs, even though it does expose role/orientation/SS properties.

The extcon core's `find_cable_index_by_id()` returns `-EINVAL` when an ID is absent
from `supported_cable`; `extcon_register_notifier()` returns that error. This exactly
explains the first fatal message and probe `-22` without inventing charger events.

## 4. 4.19/5.15 semantic comparison and consumer analysis

The actual device 4.19.325 USB PHY core, the intermediate local 5.4 tree, the target
5.15 `common/drivers/usb/phy/phy.c`, and the fetched upstream v4.19 reference all use
the same extcon contract in `usb_add_extcon()`:

- if the PHY driver supplies `vbus_nb.notifier_call`, register only `EXTCON_USB` for
  that callback;
- otherwise unconditionally require all four charger cable IDs
  `EXTCON_CHG_USB_{SDP,CDP,DCP,ACA}` and fail the PHY registration on the first error;
- independently register `EXTCON_USB_HOST` only when `id_nb.notifier_call` exists.

The 4.19-to-5.15 diff in this workspace changes uevent/type bookkeeping and minor API
details, but not this unconditional charger-cable registration contract
(`evidence/phy-core-4.19-vs-5.15.diff`).

The 4.19 SSPHY driver did assign `phy.vbus_nb.notifier_call` to an empty function and
separately registered a blocking DP notifier. That history is not a valid justification
now: an empty callback is explicitly prohibited, and in the 5.15 architecture DP lane/
orientation handling moved to the DWC3 MSM glue. The 5.15 SSPHY driver itself has no
`vbus_nb` or `id_nb` and ends in `usb_add_phy_dev()`.

Real target consumers are:

- DWC3 MSM glue directly registers for `EXTCON_USB`, `EXTCON_USB_HOST`, and
  `EXTCON_DISP_DP` on its own extcon phandles. `dwc3_msm_vbus_notifier()` maintains
  `vbus_active`; `dwc3_msm_id_notifier()` maintains ID state; the DP notifier reads
  polarity/SS properties and adjusts DP lane mode.
- DWC3 acquires both HS and SS PHYs with `devm_usb_get_phy_by_node(..., NULL)`, so it
  does not consume the USB PHY charger-current notifier chain there.
- DWC3 role transitions call `usb_phy_notify_connect()` and
  `usb_phy_notify_disconnect()` on the SSPHY. Those callbacks set or clear the SSPHY's
  `cable_connected` state, which is what SSPHY suspend/power logic actually consumes.
- SSPHY has no charger-detection state machine. In contrast, QUSB has a real VBUS/ID
  use: its callback drives port detection/charger detection work. That pattern does
  not transfer semantically to SSPHY.

Therefore the SSPHY needs truthful role/orientation/DP events indirectly through the
glue and direct PHY connect/disconnect notifications. It does **not** need charger
type cables to perform its own function.

## 5. Repair options evaluated

### 5.1 Real VBUS callback in SSPHY — rejected as module-only fix

Setting a non-empty `vbus_nb` would avoid the charger branch because the core would
register `EXTCON_USB`, which the PDPHY provider supports. But the SSPHY has no
independent legitimate consumer for raw VBUS: raw VBUS is already consumed by DWC3,
and the resulting role transitions already reach SSPHY through connect/disconnect.
Making the callback update duplicate state would be cosmetic; wiring it into power
management would change line-state/power behavior beyond the minimal failure and risk
touching regulator/PHY sequencing. An empty callback would be exactly the prohibited
no-op/dummy bypass. This is therefore not accepted as a semantically correct
module-only repair.

### 5.2 Board-level provider wiring — rejected

The effective provider is correctly the PDPHY/USBPD extcon because it is the real
source of Type-C role, orientation, SS and DP events. SMB5 also lacks charger cable
IDs. Extending PDPHY or SMB5 to emit SDP/CDP/DCP/ACA would require a truthful charger
type source and contract; none is established here. Mapping Type-C attach or PD state
to SDP/CDP/DCP/ACA would fabricate charger meaning. Rewiring the SSPHY extcon phandle
away from PDPHY would damage the real role/orientation/DP contract. Rejected.

### 5.3 Type-aware generic USB PHY core repair — selected, core-only

The minimal semantically correct repair is in the generic core: when a PHY does not
implement a raw VBUS callback, register only the charger cable types actually
supported by the provider. Missing cable IDs (`-EINVAL` from extcon) are skipped;
other errors remain fatal. If no charger cable IDs exist, the core logs an explicit
diagnostic and continues with charger type tracking disabled/conservatively absent.
It does not synthesize cable states, alter role events, hide the OF node, mutate DT,
or touch PHY MMIO.

Private patch:

- `patches/0001-usb-phy-allow-incomplete-charger-cable-sets.patch`

The patch changes only `common/drivers/usb/phy/phy.c`. The same file content exists in
the mirrored `msm-kernel/drivers/usb/phy/phy.c`, but the frozen core binding evidence
uses `common/vmlinux`; the patch is therefore targeted at `common` first. Root review
should decide whether the mirror must be kept byte-identical in the vendor tree.

## 6. Public behavior scope and regression gates

Unchanged cases that must be proven before use:

1. No `extcon` property: unchanged.
2. PHY drivers supplying `vbus_nb`: unchanged raw `EXTCON_USB` registration and error
   handling.
3. `id_nb` path: unchanged `EXTCON_USB_HOST` registration and error handling.
4. Providers exposing all four charger cables: same registrations, same order, no new
   informational log.
5. Non-`-EINVAL` errors such as `-ENOMEM`: still fatal.

Intentionally changed cases:

1. Providers exposing a proper subset of charger cables: supported subset is
   registered; absent IDs are skipped instead of making the entire PHY probe fail.
2. Providers exposing no charger cables (this target): probe may continue with no
   charger type notifications and one explicit diagnostic. This is conservative for
   data/role operation but means charger-current type information remains unavailable;
   it must not be represented as charging support.

Regression gate: if a platform requires charger type as a hard functional dependency,
that dependency must be expressed by its own consumer/driver, not inferred from this
generic probe-failure side effect. Any regression claim must show an actual consumer of
`usb_phy` charger type/current on that platform.

## 7. Build/verification handoff

`plan/BUILD_VERIFICATION_PLAN.md` contains the private-source build and verification
plan. It was not executed. Key gates are: exact source patch application, full core
compile, rebuilt-vs-frozen symvers/CRC comparison, strict 32-module kernel-first
`b728...` then peer-fallback audit, boot-v2/CPIO/DTBO/readback/hash provenance, and a
capability-matrix test. Any future runtime diagnostic must remain read-only: provider
supported cables, OF association, notifier registration result, and actual bind only;
no ADC reads, role switching, PHY enable, or MMIO.

## 8. Unknowns and non-claims

- The patch is source-reviewed and dry-run-applied, but not compiler-verified in a
  private core build because core rebuild was outside this worker's authorized scope.
- The patch currently has no commit signoff; it is a review patch, not a commit or a
  claim of upstream acceptance.
- Whether root wants hard failure for platforms with no charger-cable provider is a
  policy decision. Evidence supports that SSPHY itself does not need charger type, but
  the generic behavior change still needs explicit review.
- No PHY init, orientation correctness on hardware, link training, DWC3 bind, UDC,
  gadget, data transfer, or PD-contract completion is claimed.
