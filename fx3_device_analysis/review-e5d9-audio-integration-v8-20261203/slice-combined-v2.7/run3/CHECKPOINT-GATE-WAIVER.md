# Checkpoint-channel live gate — WAIVED (coordinator decision, 20261204)

Checklist requires live verification of the FX3CKP01 channel before opening
POPULATE. Structurally impossible on the candidate:
- shell (uid 2000) has no read access to /dev/block/by-name/* (verified:
  opporeserve5 exists, dd returns 0 bytes, no rsv.tail created);
- /dev/kmsg is Permission denied for shell (verified again this run).
Evidence supporting the waiver (channel itself already proven):
1. v2.6 run2 on hardware recovered 64/64 valid FX3CKP01 pages, CRC-ok,
   no gaps, correct boot magic after a hard wedge (post-mortem via stock su).
2. v2.7's per-child markers are FX3-tagged and therefore land in the ring
   even if the post-latch all-kmsg path were broken.
3. v2.7 offline validation recovered per-child + fault lines from a 520-block
   synthetic flood with sscrpcd excluded.
Decision: proceed to open POPULATE once, with best-effort host-side dmesg
snapshots during the attempt and post-mortem reserve pull via stock su.
Deviation is recorded here and in PROGRESS.md.
