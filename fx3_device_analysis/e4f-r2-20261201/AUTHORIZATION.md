# E4f-r2 one-shot authorization (H5 option B: metadata-only)

- Time: 2026-12-01T10:11:42+08:00
- User statement: "我同意你操作" and request to choose the fastest diagnostic path.
- Image: phase2-ufs-e4f-reserve5-20261130/candidate/phase2-ufs-e4f.img
  SHA-256 7aea45bdb2f7c55e2d0b2132952d41071cfeda3cdcc91356632ddd6f08edcdad
- Scope: one temporary fastboot boot, no flash/erase/format/EDL.
- Stock /init.stock may mount and write metadata (sda7) this run.
- Still forbidden: writes to super (sda10), userdata (sda11), vbmeta (sde18),
  and all partitions except reserve5 tail + metadata by normal stock init.
- Preimage: fx3_device_analysis/e4f-r2-20261201/raw/oplusreserve5-pre.img (see pre.sha256)
- STOP archived from: ff87b280de8f4a0aff4bf27927bdd5a6256923f884417898a379f239dc9894b4
- Recovery: if hung, user physically power-cycles; no retry boot.
