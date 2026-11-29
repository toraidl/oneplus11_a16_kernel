# Offline HS-PHY / SMB5 candidate review

## Candidate pair

| Arm | Behavior | Image SHA-256 |
|---|---|---|
| A: `arm-a-hsphy-provider-only` | Existing validated RTC/ADC/TLMM baseline plus HS PHY; explicit marker, no SMB5 module load | `3e276e0a6e5c0619fa727b6e225b702b6295265f157e1da89d32199252e60be1` |
| B: `arm-b-hsphy-then-smb5` | Same providers and diagnostics, then exactly one SMB5 module load after bounded HS-PHY bind wait | `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451` |

Both are 75,005,952-byte boot-v2 images. Kernel Image, DTB, and cmdline are
byte-identical to the tested standard-mask inputs: Image SHA
`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`, DTB
SHA `0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db`,
cmdline SHA `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`.
Both boot-v2 readbacks passed.

The package has 29 modules. The only PHY-family payload is the exact
`phy-msm-snps-hs.ko` hash `401aed3c370f99ec8d59a1ae5a02b2cbf11a21ba4e09a77fdd5cbca3fe7c1031`;
its sole declared dependency, `qcom-scm`, is already present. Strict
Image-first ABI audit passed for 1,314 imports: zero mismatch and zero
untracked. No broad PHY allowlist or unrelated USB stack was enabled.

Relative to each previous paired candidate, each new CPIO differs only in
`init`, `modules/modules.dep`, and the added
`modules/phy-msm-snps-hs.ko`. Arm A and B differ from each other only in the
`init` payload; all newc metadata and module payloads match. The detailed
entry-by-entry and ABI results are in `strict-offline-audit.json`.

## Evidence and boundary

The previous provider-only image was
`e446366daa4ab49ed1bcf6bd3a42340a7dc9264b0f68e55fedf5d3d99a4300dc`; the
previous SMB5 consumer image was
`5276a71649942c6aac78fc2ee65b82d76554b74d9ff3b9217d49fe215e5dd625`. Its
capture showed SMB5 load rc 0 and registered driver, but SMB5 unbound while
deferred on `88e3000.hsphy`. That is the reason for this smallest next step;
it does not establish a successful SMB5 probe.

Static DT references and provider closure are reviewed in
`DEPENDENCY_AUDIT.md` and `DT_PHANDLE_DRIVER_MODULE_MAP.tsv`. Runtime status for
the HS reference clock and the specific LDOA2/LDOA5/LDOA12 supplies is unknown
from prior captures. The new bounded diagnostics report these live property
references, HS driver registration/bind, the matching DPDM regulator class
object, and deferred-list state. They do not sample ADC values or regulator
hardware state.

The matching driver probes by mapping the EUD status resource and reading the
bootloader bit; when EUD is already active, its code keeps the related LDOs
powered to preserve the session. That normal probe side effect is a concrete
runtime consideration. Candidate-side instrumentation performs no direct
MMIO reads/writes and does not load EUD.

No boot, fastboot, ADB, device collection, or physical acceptance test was
performed for these candidates. Platform bind and DPDM object presence remain
the next provider gate; neither proves USB PHY init, UDC, or data-path success.
Run the host-only pre-snapshot gate and review the exact commands in
`REVIEW_BEFORE_BOOT.md` before any separately authorized device run.
