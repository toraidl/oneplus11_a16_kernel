# U-lite second (single-write) authorization

- Time: 2026-12-01T10:04:35+08:00
- User statement: "我同意你操作" (user present).
- Candidate: u-lite-write-20261201/candidate/phase2-ufs-u-lite.img
  SHA-256 9714a9edb22e04f8946d10db90d8daa6318434eaeccb5756d9b9aabc482fb2ed
- Preimage: 582c8d1121fb83de0c632619e6c13527214b579d7c20437ad66ea2a1151c66f8
- Old page: ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7
- New page: c37a47aad11d241bee36438e9c56d8b39d09fa0b16d026dbe5771383b49b35b7
- Scope: exactly one 4096-byte pwrite at 0x03fff000 in oplusreserve5;
  no other partition writes, no mount/format, no EDL/flash.
- First attempt (run-20261201T020142Z) failed before pwrite at open_rw;
  zero write, stock returned.
