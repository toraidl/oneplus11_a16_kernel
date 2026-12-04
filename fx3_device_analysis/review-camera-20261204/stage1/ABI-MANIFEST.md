# Stage-1 ABI manifest (heavy integration)

Pinned tree: `/tmp/e5d9-v8-kernel-out`
- kernel.release: 5.15.197-o-g5f6c469e916c-dirty
- vmlinux SHA-256: e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92
- vmlinux exports: 8638

## Provider symvers (KBUILD_EXTRA_SYMBOLS, in order)
- review-r47-qseecom-module-20261201/qcom-scm.Module.symvers: sha256=3f120861e6c2672b6e9d43be3f99805e1589a8f24a2c7997a06ee9b046fca666 lines=121
- review-r47-qseecom-module-20261201/qseecom.Module.symvers: sha256=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 lines=0
- provider-peers.symvers (stage1 copy of E5D8 work file): sha256=855612f7d6b931ce14cd702a09e950342455baff260da18af87d4283a58e7dc2 lines=1054
- review-e5bt-kgsl-securefix-20261203/work/secure-buffer/Module.symvers: sha256=1e0ffee63949f5251ed2074b2d08dc5df3c77e3efbb05a4c8631f1d11418c953 lines=4

Ramdisk reference: E5D9 image, 71 modules parsed, 619 module exports.

## camera.ko
- path: `/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/stage1/elf/camera.ko`
- SHA-256: c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25
- size: 46413152 bytes
- name: camera
- vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
- depends: qcom-scm,qcom_iommu_util,clk-qcom,mem_buf_dev
- aliases: 170 entries
  - of:N*T*Cqcom,cam-req-mgr
  - of:N*T*Cqcom,cam-req-mgrC*
  - of:N*T*Cqcom,cam-sync
  - of:N*T*Cqcom,cam-syncC*
  - of:N*T*Cqcom,csid170
  - of:N*T*Cqcom,csid170C*
  - of:N*T*Cqcom,csid170_200
  - of:N*T*Cqcom,csid170_200C*
  - ... (162 more)
- __versions imports: 351
- owner histogram: {'vmlinux(special)': 1, 'vmlinux': 341, 'qcom-scm.ko': 6, 'qcom_iommu_util.ko': 1, 'clk-qcom.ko': 1, 'mem_buf_dev.ko': 1}
- CRC mismatches vs pinned vmlinux + E5D9 ramdisk ELFs: []
- unresolved: []
- non-vmlinux imports (symbol, recorded CRC, ramdisk owner):
  - mem_buf_lend 0x6ef0f169 mem_buf_dev.ko
  - qcom_clk_dump 0xa9a939b7 clk-qcom.ko
  - qcom_iommu_get_fault_ids 0x57918a66 qcom_iommu_util.ko
  - qcom_scm_camera_protect_phy_lanes 0x170fe239 qcom-scm.ko
  - qcom_scm_io_readl 0x4e2e74c1 qcom-scm.ko
  - qcom_scm_io_writel 0x1de67f9b qcom-scm.ko
  - qcom_scm_pas_shutdown 0xfc52abc7 qcom-scm.ko
  - qcom_scm_set_remote_state 0x9b128a66 qcom-scm.ko
  - qcom_scm_smmu_notify_secure_lut 0xfae85203 qcom-scm.ko
- exports: 89
  - cam_cci_dump_registers 0x8f1d6215
  - cam_cci_get_subdev 0x5fb2e26f
  - cam_cdm_acquire 0xdcd46abd
  - cam_cdm_detect_hang_error 0x93b98818
  - cam_cdm_flush_hw 0x42f7be68
  - cam_cdm_get_iommu_handle 0x59439e30
  - cam_cdm_handle_error 0xbfb253a9
  - cam_cdm_publish_ops 0x50f4e05f
  - cam_cdm_release 0xb6a3e62c
  - cam_cdm_reset_hw 0x05065607
  - ... (79 more; full list via llvm-nm)

## camcc-sm8250.ko
- path: `/home/bruce/kernel_build/fx3_device_analysis/review-camera-20261204/stage1/elf/camcc-sm8250.ko`
- SHA-256: 11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f
- size: 509584 bytes
- name: camcc_sm8250
- vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64
- depends: clk-qcom
- aliases: 4 entries
  - of:N*T*Cqcom,sm8250-camcc
  - of:N*T*Cqcom,sm8250-camccC*
  - of:N*T*Cqcom,camcc-kona-v2
  - of:N*T*Cqcom,camcc-kona-v2C*
- __versions imports: 29
- owner histogram: {'vmlinux(special)': 1, 'clk-qcom.ko': 17, 'vmlinux': 11}
- CRC mismatches vs pinned vmlinux + E5D9 ramdisk ELFs: []
- unresolved: []
- non-vmlinux imports (symbol, recorded CRC, ramdisk owner):
  - clk_alpha_pll_lucid_ops 0x593d7c60 clk-qcom.ko
  - clk_alpha_pll_postdiv_fabia_ops 0x8c6ea024 clk-qcom.ko
  - clk_alpha_pll_postdiv_lucid_ops 0xf607b2bd clk-qcom.ko
  - clk_alpha_pll_regs 0x5f907b96 clk-qcom.ko
  - clk_alpha_pll_zonda_ops 0xe07ca082 clk-qcom.ko
  - clk_branch2_ops 0x42aa850e clk-qcom.ko
  - clk_rcg2_ops 0x22e4af2d clk-qcom.ko
  - clk_rcg2_shared_ops 0xf1e3d803 clk-qcom.ko
  - clk_regmap_div_ro_ops 0x65e813ce clk-qcom.ko
  - clk_trion_pll_configure 0x1e4e42bd clk-qcom.ko
  - clk_zonda_pll_configure 0x7f985eb5 clk-qcom.ko
  - qcom_cc_map 0x44d942e1 clk-qcom.ko
  - qcom_cc_really_probe 0x541a5353 clk-qcom.ko
  - qcom_cc_runtime_init 0x12b19c00 clk-qcom.ko
  - qcom_cc_runtime_resume 0x5ed4f8f6 clk-qcom.ko
  - qcom_cc_runtime_suspend 0x8216c1b6 clk-qcom.ko
  - qcom_cc_sync_state 0x494ef5bf clk-qcom.ko
- exports: 0

## Dependency / load-order rows (for modules.dep)
- camcc-sm8250.ko: clk-qcom.ko  (direct owner of all 17 non-vmlinux imports; OF suppliers need no symbol edge)
- camera.ko: qcom-scm.ko qcom_iommu_util.ko clk-qcom.ko mem_buf_dev.ko  (direct owners of the 9 non-vmlinux imports)
- OF/DTS suppliers with no imported-symbol edge (enforce earlier order in modules.load independently): qnoc-kona (ICC provider), arm_smmu (apps SMMU), gcc-sm8250, regulators/RPMh/TLMM/pinctrl, camcc-sm8250 before camera.

## GDSC single-owner review (CAMCC)
- Staged `camcc/camcc-sm8250.c`: legacy `cam_cc_sm8250_desc` keeps `.gdscs/.num_gdscs` for `qcom,sm8250-camcc`; new `cam_cc_sm8250_kona_v2_desc` (selected by `of_device_is_compatible(..., "qcom,camcc-kona-v2")` in `qcom_cc_map`, `qcom_cc_runtime_init`, `qcom_cc_really_probe`, `qcom_cc_sync_state`) omits both. The E5D9 ramdisk `gdsc-regulator.ko` remains the sole registrant of titan_top/ife_0/ife_1 GDSCs as regulators.
