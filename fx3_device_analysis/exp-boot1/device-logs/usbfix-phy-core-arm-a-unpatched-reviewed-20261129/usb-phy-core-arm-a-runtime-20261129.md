# USB PHY core controlled pair Arm A runtime report — 2026-11-29

Tag `usbfix-phy-core-arm-a-unpatched-reviewed-20261129`. Exactly one root-authorized boot was executed; no retry, no Arm B, no manual flash/recovery.

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builder/reviewed_run.py arm-a-unpatched --boot
```

Runner rc `0`. Image `4e5087874fe18b8e731f15222276832ee75f565fa2eb669a4b32dbd111dcd572`. Capture `a321b209e386c5f188c507cd165511fbe3db6616bd77db53587a926107a142a9` (4194304 bytes), valid=True, diagnostic chain=True. STOP absent after recovery.

## Banner

`Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`

The UTS release, `#4`, and timestamp exactly match the frozen/7216 banner string.

## Result summary

- No oops/panic/kernel WARNING/BUG diagnostic lines were found.
- Baseline gates passed: TLMM 173 reads, missing `[28, 29, 30, 31, 40, 41, 42, 43]`, force-input `0`, mismatch `0`; PDC bound; SPMI peripherals 10/10; core PMIC GPIO/RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY evidence present; final seven PDPHY IRQ rows present.
- SSPHY DT gate PASS; clock parse metadata lines present; REGCONTRACT PASS with 13 entries/144 init pairs/`init_firstdiff=-1`; `phy-msm-ssusb-qmp.ko` finit rc `0`; `register extcon USB SDP failed.` present; probe failed `-22`; final wait `NOT-BOUND`.
- `FX3ISO: kexec_file_load_rc=0`; reader capture valid. Stock recovery `4.19.325-perf+` / `#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`, boot_completed `1`.
- reserve5 changed slots `[5, 6]`, unchanged `[0, 1, 2, 3, 4, 7]`; slot5 pre/post 1509/1517, slot6 1510/1518; slot6 active end same-boot writer bound `[0x1090000, 0x1091000)`.

## Comparison with 7216 SSPHY register-contract run

Diagnostic sequence counts: Arm A 556, 7216 556. The ordered diagnostic sequence (all `FX3DIAG`, `FX3ISO`, `FX3TLMM`, and `msm-usb-ssphy-qmp` stripped lines/fragments) is **byte-for-byte identical**; unified diff entries: 0. Therefore there are no diagnostic differences to list.

## Key verbatim evidence

See JSON for complete arrays and raw-diagnostic-extract.txt for ordered fragments. Key SSPHY lines:

```text
FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS
FX3DIAG: SSPHY-REGCONTRACT path=/soc/ssphy@88e8000 reg_len=52 reg_code=0 reg_raw_hex=00001c1400001f0800001f1400001c4000001c0000001c440000ffff00000008000000040000001c000000000000001000001c8c init_len=1152 init_pairs=144 init_code=0 init_fnv32=251507904 init_firstdiff=-1 override_present=0 override_len=0 override_code=0 result=PASS
msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator
msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device
msm-usb-ssphy-qmp 88e8000.ssphy: register extcon USB SDP failed.
msm-usb-ssphy-qmp: probe of 88e8000.ssphy failed with error -22
FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12
```

Interpretation boundary: this is evidence about the measured gates and identical diagnostic outcome. It is not PHY-init/link/UDC success and does not by itself prove broader native hardware equivalence.
