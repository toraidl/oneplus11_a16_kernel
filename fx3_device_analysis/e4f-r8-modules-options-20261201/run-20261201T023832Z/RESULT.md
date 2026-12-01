# E4f-r8b modules.options result

- Image: c3? no: candidate/phase2-ufs-e4f-r8b.img,
  SHA-256 6cbf9f5370f473c7987c1bc6655284038f0406cb99593e497b20307ceee9ed59.
- Added only `lib/modules/5.15/modules.options`:
  `options arm_smmu disable_bypass=0`
  `options qcom-scm download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1`
- Stock init log now reaches:
  `SMMU-PROBE-BREADCRUMB step=reset_scr0_write_before`
  and **`reset_scr0_write_after`** (previously absent), i.e. the sCR0
  write itself returns, but no `reset_exit`/`smr_mask_test` follows.
- The device still returns via `PM: HARD RESET by PS_HOLD`.
- Conclusion: `disable_bypass=0` is necessary to get past the previous
  point, but the SMMU reset still triggers a hard reset immediately
  after sCR0. Next experiment: preload the E2c module sequence/parameters
  (known to boot with ADB) before exec stock init, so stock init's later
  module loads are no-ops.
