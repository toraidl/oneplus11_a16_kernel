# E5D0 run 5: perfcounter=1 live-verifies Sol root cause — fault-free, panel lit, logo garbled

Image `e9207919…` unchanged (ALLOW_RUN-5, attempt-e9207919/run.txt).
Booted once from stock #155 (`1298e385…`); candidate alive past
148 s with ADB; `adb reboot` to stock #155 (`5bf7df71…`)
afterwards. No partition written.

## Live verification (Sol §4 zero-build test): PASS

- Pre-toggle (12.88 s): `perfcounter=0`, `faultcount=0`. Toggle
  write raced adb (`error: closed`), retried OK at ~20 s
  (`rc=0`, reads back `1`). By then faultcount was already 2
  (original instance died pre-toggle — expected, not a failure
  of the test; the test is the restart).
- Restart 30.49 s rc=0, pid 3251: **alive 30.55 → 58.69 s and
  beyond (118 s+ at final read), faultcount stays 2** — no new
  fault. At 148.91 s: still pid 3251, faultcount 2.
- `commits=1184 kickoffs=1160 pp_done=1160`,
  `gpubusy 10684/1001514`, `fb=234:1088x2416 fmt=0x34324258`,
  `esd_0a=0x9f` — sustained real rendering + presenting.
- Panel (user optical, photo `35240.jpg` in thread attachments):
  **LIT, boot-logo shape visible but content garbled** — colorful
  static-noise circle + garbled text rows where the logo/text
  should be. Shape-right/content-wrong.
- `screencap` still byte-identical black (`e1496ee9…`) — the
  readback path does not reflect HWC overlay presents; optical is
  ground truth for emission from here on.

## Reading: next layer is pixel-data path (Sol risk #3)

Fault-free survival with perfcounter=1 confirms the `0x50e`
deadlock as the execution blocker. The garbled-but-shaped logo is
exactly the predicted downstream: GPU writes somewhere, display
reads something else (or misdecodes) — UBWC/metadata, bank-bit /
stride / tiling, SMMU import of the composition buffers. Not a
dead pipe (presents flow, panel emits), not format negotiation
(mode/XB24 fb correct). E5D5 (drop ADRENO_APRIV) remains the
production fix for the fault; the garble needs its own decode
(buffer addresses vs import, UBWC vs linear).

## Preserved

`run5/identity-pre.txt`, `run5/fastboot-boot.txt`,
`run5/identity-candidate.txt`, `run5/pre-toggle.txt`,
`run5/toggle.txt`, `run5/restart.txt`, `run5/restart-poll.txt`
(10 samples), `run5/state.txt`, `run5/screen.png` (black,
readback), `run5/final-state.txt`, `run5/identity-after.txt`
(stock). Optical: user photo in chat (garbled logo).
