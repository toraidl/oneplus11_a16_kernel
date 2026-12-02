# E5av HWC first-commit image

E5av is E5au with only msm_drm.ko changed: the premature
kickoff_blocked guard is removed from sde_kms_commit() so the first HWC
atomic commit can reach the cold DSI bridge pre_enable. The bridge
fx3_cold_ready guard, cold LP 0x29, SDE enable=0/panic=0 and helper-free
init are kept.

- image 3fab8400..., 79,011,840 B
- msm_drm a4a09289...
- one-member delta vs E5au (93 records, 92 identical)
- kernel/DTB/cmdline identical; offline-gate PASS
- expected: HWC commit accepted, cold_post_on rc=0, cold_esd_read
  0x0A=0x9f, delayed_status rc=1; Android composer3/allocator cohort
  still needs separate qualification
