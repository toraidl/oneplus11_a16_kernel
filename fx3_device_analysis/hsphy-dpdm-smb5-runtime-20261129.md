# HS PHY → DPDM → SMB5 runtime result (2026-11-29)

## Outcome

Both reviewed temporary boots completed on the sole authorized USB target, serial `7f95dee9` / PEDM00 / OP4E5D / kona / `C.3601857-f47121-f4775e`, stock `4.19.325-perf+ #155`.

- Arm A loaded and bound the target HS PHY at `88e3000`, registered its DPDM regulator object, and retained all reviewed baseline gates. The image did not load SMB5.
- Arm B loaded the same HS PHY followed by SMB5. The target SMB5 device bound and the driver logged `QPNP SMB5 probed successfully`. SMB5 also logged several unavailable optional IIO channels with `-19`; these warnings did not prevent probe/bind. The five required SMB5 channels and live IIO attributes were present.
- Both captures show no deferred devices. PDPHY remains unbound and UDC is absent, so this verifies the HS PHY/DPDM/SMB5 supplier step only; it does not verify USB PHY initialization, controller binding, UDC, or a USB data path.
- Both runs restored stock `4.19.325-perf+ #155`, `boot_completed=1`, and returned runner exit code 0. `exp-boot1/device-logs/STOP_ALL_TESTS` was absent before and after each run; there is no STOP original file/hash.

No partition was flashed or written. No userdata, DDR marker, extra ADC sample, or regulator state/voltage was read. The only device boots were the two authorized temporary fastboot boots.

## Exact execution

The wrapper verified each pinned image hash, sole-device identity, STOP state, and same-boot pre snapshot before invoking the unchanged strict runner. It collected post reserve5 and `/proc/boot_dmesg` snapshots after stock recovery and ran the reserve5 comparison parser.

| Arm | Wrapper entry | Image SHA-256 | Actual runner command |
|---|---|---|---|
| Provider only | `python3 /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/builder/reviewed_run.py provider --boot` | `3e276e0a6e5c0619fa727b6e225b702b6295265f157e1da89d32199252e60be1` | `timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/candidates/arm-a-hsphy-provider-only/usb-cascade-repair.img usbfix-hsphy-provider-reviewed-20261129 300` |
| HS PHY then SMB5 | `python3 /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/builder/reviewed_run.py smb5 --boot` | `cbc34c9402d48676eeaf933ce65290caf3d6c9599c533b8b605d1a60c3042451` | `timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/hsphy-dpdm-smb5-20261129/candidates/arm-b-hsphy-then-smb5/usb-cascade-repair.img usbfix-hsphy-smb5-reviewed-20261129 300` |

Each strict runner performed one successful sequential FFS read on attempt 1. The raw captures are valid 4 MiB DBGC ramoops captures with a 5.15.197 banner and a validated diagnostic chain:

| Arm | Capture SHA-256 | Validator SHA-256 | Runner exit / stock restore |
|---|---|---|---|
| Provider only | `6d0fd4728d343f5d20f2d8d7c23ca575ce81e2316fd6c8c7451944c5acb9dcbd` | `d75b1fbd5294554cb7284a6341fd01e31856f708f202dd6c9513483c4bcbb4fa` | exit 0; stock normal at t=181s, `boot_completed=1` |
| HS PHY then SMB5 | `242a1590950f1b4d361cc32769fa48bc865601dc13d7708a09c9e090229a93bc` | `b39b371a8dc372947d38ca3f8c2121a7f33f6d9b9cf430dbfa24b37b8444d044` | exit 0; stock normal at t=182s, `boot_completed=1` |

## Provider-only capture

The trace independently confirms exactly 173 TLMM before and after direction callbacks at offsets `0–27, 32–39, 44–180`. Both sets match the expected set exactly. All 173 actual directions equal returned directions; there were zero skipped callbacks and zero `force_input` callbacks. The live reserved-ranges mask is `0000001c000000040000002800000004`. GPIO chip registration, GPIO init, `msm_gpio_init`, and Kona probe all returned 0.

The validated baseline also has PDC bound; 10/10 SPMI peripherals bound; the three core PMIC GPIO providers bound; TLMM/Kona bound; RTC `rtc-pm8xxx` and alarmtimer bound; and the PM8150B SID2 ADC5 IIO provider bound at `/sys/bus/iio/devices/iio:device2`. The live attribute inventory contains the five required attributes: `in_voltage_chg_mid_input` (`mid_voltage`), `in_voltage_usb_in_i_uv_input` (`usb_in_current`), `in_voltage_chg_sbux_input` (`sbux_res`), `in_voltage_vph_pwr_input` (`vph_voltage`), and `in_temp_chg_temp_input` (`chg_temp`). No ADC values were sampled.

`phy-msm-snps-hs.ko` load returned 0. The target `/soc/hsphy@88e3000` compatible is `qcom,usb-hsphy-snps-femto`; the wait diagnostic reports `HSPHY-WAIT result=BOUND`. Regulator class enumeration succeeded and found `regulator.78`, name `hsphy@88e3000`, with readable `of_node` link to `/soc/hsphy@88e3000`, readable parent link to `88e3000.hsphy`, and `parent_driver_bound=1`. This distinguishes a real associated DPDM class object from a missing object or a metadata read/link failure. SMB5 load is explicitly marked off in this arm.

## HS PHY + SMB5 capture

Arm B retained the same 173-offset direction/mask result and baseline provider chain. The PM8150B SID2 ADC5 IIO device was enumerated as `iio:device1` in this boot; the required five live channel attributes listed above were present. RTC/alarmtimer and the three core PMIC GPIO providers remained bound.

HS PHY again loaded with rc 0 and bound at `88e3000`; the associated DPDM object again passed class scan, name, OF-node, parent-device, and parent-driver checks. `qpnp-smb5-main.ko` load returned 0. The SMB5 node reports compatible `qcom,qpnp-smb5`, OF path `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5`, a registered driver, and device driver bound. Kernel log line `QPNP SMB5 probed successfully` confirms successful probe.

The capture also records nonfatal unavailable-channel messages (`-19`) for `cp_parallel_mode`, `debug_battery`, `resistance_id`, `cp_parallel_output_mode`, and `pl_input_suspend`; the driver nevertheless reported successful probe and the required five channel attributes were live. The deferred list parsed empty. No SMB5 probe failure errno or supplier deferral was reported.

PDPHY is `not-bound` and UDC is `absent` in both captures. Those remain outside these two candidate arms, and no USB-path success claim is made. The capture also contains `af20000.rsc` probe error `-22` and the auxiliary `pm8009@a` GPIO probe error `-5`; the reviewed core PDC/SPMI/PMIC GPIO gates passed, and these auxiliary messages are not attributed to the HS PHY change.

## Snapshot and parser provenance

`reviewed_run.py` saved each original pre snapshot, identity, and manifest without replacement; it then saved post snapshots after same-boot identity verification. `reserve5_analyze.py` consumed the paired reserve5 images, paired `/proc/boot_dmesg` sidecars, and post identity JSON. Its writer-bound analysis attributes the active post record to the recovered stock kernel, not to the temporary 5.15 image.

| Arm | Pre reserve5 SHA-256 | Post reserve5 SHA-256 | Pre `/proc/boot_dmesg` SHA-256 | Post `/proc/boot_dmesg` SHA-256 | Parser result |
|---|---|---|---|---|---|
| Provider only | `80a744b8742720f15f1a5edecfdcb910b59fbfcd765806ae19d3aaa29fa4af55` | `e540c7ec4a8c7a6be580cec8e2ee2189d658602e9de3c471cd02a71c58f4df09` | `7f6471ba08f2a16d73329c737145957a6ba4a74ea388fef83f003d200642806a` | `6f4fce61bb9ca9e527687b26f49dc0a98fcae7ea45d05903d77a3a0e2f6f31af` | changed slots 1 and 2; active slot 2 / bootcount 1506, stock 4.19, same-boot writer extent `[0x891000, 0x892000)` |
| HS PHY then SMB5 | `e540c7ec4a8c7a6be580cec8e2ee2189d658602e9de3c471cd02a71c58f4df09` | `69a3339ae87376df9710c11bf6bb37454605652be30675613b139b40eb6431d8` | `a54ce1631941ae009c64363b2d47d551af3590d931ed2e97af1332ec902a1e18` | `be057bff9d23c40889521f0f6de5e35912bd7135f15e216ea02c2b61c3eb9e8b` | changed slots 3 and 4; active slot 4 / bootcount 1508, stock 4.19, same-boot writer extent `[0xc90000, 0xc91000)` |

Wrapper identity/manifest hashes are preserved alongside those raw files: provider pre identity `8fc33658c63e1892fd62eef9229bbfa2c1381e07cc1bfa9fdd98a3eadb8d8497`, pre manifest `c338a11f31aa9172bdc48fd8d6077cbb483bd35ec98124531c8984c96efdb180`, post identity `a34bb37afa93481508722c420d9a4e43ff18b60a624c9210f411482301b47210`, post manifest `76f7e521ae9e4e9d8690920078382e911e2546c7d906e8b31e70bf4985cacba3`; SMB5 pre identity `d69b5770a508da6cdf7a854faba518307327571c776069f572d382f6774bfc77`, pre manifest `f7a3ca6a7333ba40d20288cc68783e795f9cfd527d91d1291494a844d06f8c8b`, post identity `16446b244804c12d543490a4131c7b4d301899e19fdb72521f30a48e0d067785`, post manifest `0eab6023132cda4ac9d6cdda605901db181a4a3a2cc83ae1812ea251bb9cad12`.

Raw attempts, complete `test.log`, validator outputs, snapshot manifests, identity sidecars, and parser outputs are under:

- `fx3_device_analysis/exp-boot1/device-logs/usbfix-hsphy-provider-reviewed-20261129/`
- `fx3_device_analysis/exp-boot1/device-logs/usbfix-hsphy-smb5-reviewed-20261129/`

No further boot or source change was made. The next unresolved USB stages are PDPHY and UDC, which were intentionally not loaded or modified in this task.
