# E5au helper-free Android handoff image

E5au removes the diagnostic DRM client from E5at and sets the SDE
diagnostic defaults the helper used to write. It is the first
helper-free normal-Android ownership test.

- image 965beb59..., 79,011,840 B
- init c8862abb (init-r46-drm.c with drm_test_child/card0/clone removed;
  early ADB/logger/init.stock kept)
- msm_drm 34a5d6c0 (E5at display sequence + SDE enable=0/panic=0)
- fx3-drm-test removed; other 91 records identical; kernel/DTB/cmdline
  identical; offline-gate GATE1-6 PASS
- expected: evtlog enable=0 panic=0; cold 0x29 and ESD 0x9f; Android HWC
  ownership to be proved (E5at showed composer3/allocator lookups)
