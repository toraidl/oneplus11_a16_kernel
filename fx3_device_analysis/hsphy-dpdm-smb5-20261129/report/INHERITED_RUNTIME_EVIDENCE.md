# Inherited runtime evidence (prior candidates only)

This summarizes evidence retained from the two prior captures; it is not a
result from either newly built HS-PHY candidate.

## Provider-only capture

- Capture SHA-256: `de59eb29becb6fe0e678236bdf1a35de46aa0a67a6ff6b7daf18db1ff5f88fe3`
- Standard live GPIO mask: `0000001c000000040000002800000004`.
- Exactly 173 direction reads covered offsets `0–27, 32–39, 44–180`.
  Before/after offset sets matched; no reserved offset was called, no callback
  was skipped, no `force_input=1` row appeared, and actual/returned directions
  agreed. Actual outputs were GPIOs `8, 46, 60, 61, 63, 72, 75, 139`.
- RTC driver was bound as `rtc0`; alarmtimer was bound and selected
  `alarmtimer.0.auto`.
- All three ADC5 platform nodes were bound. The target PM8150B node was SID 2,
  `reg=0x3100`, at IIO bus device `iio:device1` in this capture. The target
  exposed all SMB5-required attributes: `in_voltage_chg_mid_input`,
  `in_voltage_usb_in_i_uv_input`, `in_voltage_chg_sbux_input`,
  `in_voltage_vph_pwr_input`, and `in_temp_chg_temp_input`.
- No ADC sample was read. The five attribute names establish discovery only;
  conversion values and temperature semantics remain unverified.
- PDC was bound; ten real SPMI child devices were bound. `spmi-0` is a
  pseudo-device, not counted. PM8150, PM8150B, and PM8150L GPIO providers
  were bound; PM8009 GPIO was not.
- This was provider-only: SMB5 was not loaded. It establishes no SMB5 probe,
  PDPHY, UDC, or USB data-path success.

## SMB5 consumer capture

- Capture SHA-256: `67395466e1bc52892c2b2e4e59cdf45056fddb37c367d320410d80f22eed00ff`
- `qpnp-smb5-main.ko` returned load rc 0 and registered its driver, while the
  SMB5 node remained unbound. The deferred list said
  `supplier 88e3000.hsphy not ready`; no SMB5 probe errno was recorded.
- The ADC target was still SID 2 / `reg=0x3100`, on IIO device `iio:device2`
  in that capture, with the same five required attributes present. No ADC
  value was sampled.
- The capture logged GCC bound and registered GCC clocks. It also logged an
  RPMh `af20000.rsc` probe error and address warnings for `smpf1`, `smpf2`, and
  `ldof1`–`ldof7`; it did not identify the HS-PHY LDOA2, LDOA5, or LDOA12
  runtime objects. Their runtime status is unknown.
- SMB5 never bound, so its probe did not successfully consume DPDM. The
  capture does not establish HS PHY bind, DPDM registration, USB PHY init,
  PDPHY, UDC, or USB data-path success.
- That SMB5 run documented normal return to stock and an absent STOP marker.
  The earlier provider-only run lacked its own pre-run snapshots; that gap
  remains. Each future arm needs its own fresh pre-snapshots.

The full prior reports and selected decoded SMB5 provider lines are preserved
under `source/input/evidence/`. The raw captures remain in their original run
directories; their hashes above identify the source bytes.
