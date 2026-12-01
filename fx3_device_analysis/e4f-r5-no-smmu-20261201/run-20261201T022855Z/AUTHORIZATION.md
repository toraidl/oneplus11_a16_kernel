# E4f-r5 no-arm_smmu one-shot authorization
- Time: 2026-12-01T10:28:55+08:00; user present and authorized testing.
- Image: e4f-r5-no-smmu-20261201/candidate/phase2-ufs-e4f-r5.img
  SHA-256 f796971123cc668c6184e785c26c06836b4fa35d7b15b714dc77fc244375a0e4
- Only modules.load changed: arm_smmu.ko removed; other entries/kernel unchanged.
- Scope: one fastboot boot; reserve5 tail cleared then logger writes; no flash/EDL.
- super/userdata/vbmeta not written by the experiment; physical recovery available.
