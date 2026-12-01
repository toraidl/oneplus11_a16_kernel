# E4f-r4 sCR0-skip one-shot authorization

- Time: 2026-12-01T10:26:22+08:00
- User: "已经插上了" after authorizing the fastest diagnostic path; user present.
- Image: e4f-r4-smmu-skip-20261201/candidate/phase2-ufs-e4f-r4.img
  SHA-256 c3c9a2e08606f635ef5d0164600c2610a76a62f2cd4a0b77d3e3ec4b7c76d04a
- Scope: one temporary fastboot boot; no flash/erase/format/EDL.
- Change: skip only final arm_smmu_gr0_write(sCR0) when
  ARM_SMMU_OPT_SKIP_INIT is set; all other reset writes unchanged.
- reserve5 tail [62,64) MiB cleared to zero before boot for clean logs;
  that is the only pre-run write.
- Still forbidden: super/userdata/vbmeta and all other partitions.
- Recovery: physical power cycle if hung; no retry boot.
