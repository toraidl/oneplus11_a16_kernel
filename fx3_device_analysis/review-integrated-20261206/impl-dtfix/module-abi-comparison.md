# Full-record ABI diagnostic comparison

- Baseline: 20 diagnostics across inherited all-record set.
- Integrated: 20 diagnostics; exact error-line set matches baseline: yes.
- The three retained but inactive files are excluded from the passing active load cohort: `i2c-qcom-geni.ko`, `fx3_override/16-oplus_bsp_tp_custom.ko`, `fx3_override/17-oplus_bsp_tp_comon.ko`.
- The active `modules.load` ABI gate has no CRC, symbol, owner, CFI/this_module, vermagic, dependency, ordering, or module-option errors.

## Exact pre-existing diagnostics

- `CRC-PROBLEM ('fx3_override/16-oplus_bsp_tp_custom.ko', 'get_project')`
- `CRC-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'opticalfp_irq_handler')`
- `CRC-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'panel_event_notifier_register')`
- `CRC-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'panel_event_notifier_unregister')`
- `CRC-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'request_firmware_select')`
- `CRC-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'verified_bootstate')`
- `LINK-PROBLEM ('fx3_override/16-oplus_bsp_tp_custom.ko', 'get_project')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'display_esd_check_enable_bytouchpanel', 'fx3_override/16-oplus_bsp_tp_custom.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'get_boot_mode', 'boot_mode.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'opticalfp_irq_handler')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'panel_event_notifier_register')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'panel_event_notifier_unregister')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'preconfig_power_control', 'fx3_override/16-oplus_bsp_tp_custom.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'reconfig_power_control', 'fx3_override/16-oplus_bsp_tp_custom.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'register_device_proc', 'device_info.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'register_devinfo', 'device_info.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'request_firmware_select')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'tp_judge_ic_match_commandline', 'fx3_override/16-oplus_bsp_tp_custom.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'tp_util_get_vendor', 'fx3_override/16-oplus_bsp_tp_custom.ko')`
- `LINK-PROBLEM ('fx3_override/17-oplus_bsp_tp_comon.ko', 'verified_bootstate')`
