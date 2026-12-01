# E4f-r8b modules.options one-shot authorization
- Time: 2026-12-01T10:38:32+08:00; user present and authorized testing.
- Image: e4f-r8-modules-options-20261201/candidate/phase2-ufs-e4f-r8b.img
  SHA-256 6cbf9f5370f473c7987c1bc6655284038f0406cb99593e497b20307ceee9ed59
- Added modules.options with arm_smmu disable_bypass=0 and qcom-scm E2c params.
- One fastboot boot; reserve5 tail only; no flash/EDL; physical recovery.
