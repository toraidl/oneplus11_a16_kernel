# Read-only 5.15 identity run authorization

- Time: 2026-12-01T09:18:17+08:00
- User statement: "手机现在在我身边，你现在可以放心的测试。"
- Scope: one temporary `fastboot boot` of the existing E2c image
  `phase2-ufs-e2c-20261130/candidate/phase2-ufs-e2c.img`
  (SHA-256 48ea0ccb5564e572c5438b8dbcd11c3ef3d248a416c5e0a3c2e5f3c1d5be156f).
- Read-only: query PARTNAME/GPT/geometry over the custom ADB; no partition
  writes, no flash/erase/format, no EDL, no metadata/super/userdata/vbmeta.
- Rollback: `phase2-exit` to stock; if it hangs, user physically
  power-cycles; no remote EDL/flash.
- Original STOP hash: 5f681ba07018eb3c66e38e64238ab1951d954db2eb5ace826f948a993701959b (archived, not deleted).
