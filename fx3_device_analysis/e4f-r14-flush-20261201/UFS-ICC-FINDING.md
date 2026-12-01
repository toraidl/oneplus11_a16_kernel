# UFS ICC bus-vote finding (r14/r15)

- r14 changed only the logger loop: when `process_disk()` makes progress,
  no 150 ms sleep. It committed 1353 records / 118 blocks (vs 653 in r12),
  so the persisted tail is no longer the old 0.99 s prefix.
- The visible downstream failure is:
  `ufshcd-qcom 1d84000.ufshc: ERROR: failed (-22) to get ib/ab`;
  `ufs_qcom_update_bus_bw_vote`/`set_bus_vote` fail -22 repeatedly from
  ~9.4 s to ~11.3 s.
- r15 moved qnoc-qos/qnoc-kona before UFS and arm_smmu after UFS.  UFS
  still gets the same -22 errors and qnoc providers are not bound before
  UFS probes.  Module load order alone does not wait for provider bind.
- E2c succeeds because its custom init waits/polls qnoc ICC providers
  and retries the UFS chain; stock init has no such wait.
- Images: r14 e9575922...; r15 7127806f....
- Next: a wrapper that preloads qnoc/ICC and waits for provider bind
  before UFS/stock init, or a UFS bus-vote retry/fail-soft policy.
