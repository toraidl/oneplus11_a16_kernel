# E4f-r9 preload result

- Image: `candidate/phase2-ufs-e4f-r9-preload.img`,
  SHA-256 `42a3d8ae15dede121fc0a9469b503944f1c9ba838dfc65c91efc1140df979f0d`.
- The wrapper preload executed: 23 `FX3E4 PRELOAD_OK ... status=loaded`
  records for the E2c sequence, including qcom-scm and arm_smmu with the
  intended parameters.
- SMMU probe advanced to `reset_entry`; the persisted tail ends there,
  then the device returns via `PM: HARD RESET by PS_HOLD`.
- The tail has 37 valid blocks / 647 records; it is a persisted prefix,
  not the complete sequence to the reset edge. `lost_count=0` does not
  cover unflushed suffix records.
- Conclusion: preloading the 23-module E2c prefix is not sufficient to
  remove the early reset. The exact reset point remains unknown; a log
  channel independent of UFS/stock init is required.
