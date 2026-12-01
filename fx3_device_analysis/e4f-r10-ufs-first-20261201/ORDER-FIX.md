# Early-reset order fix: UFS before qnoc/SMMU

- r10 moved the nine UFS modules (device_info, minidump, crypto-qti-*,
  ufshcd-crypto-qti, phy-qcom-ufs*, ufs_qcom) before socinfo/ICC/qnoc in
  modules.load, keeping all modules and modules.options.
- Result: SMMU probe now completes reset_exit, smr_mask_test_after and
  interrupt_selftest_after. The early SMMU hard reset is fixed by the
  UFS-first order. The failure moves to pinctrl/TLMM gpio init.
- r11 adds the E2c pinctrl-msm diagnostic options; GPIO init progresses
  through gpio0..gpio7, then the persisted tail ends and the device still
  returns via PS_HOLD. The tail is truncated, so the exact edge is not
  proven.
- Images: r10 9cfb095c..., r11 93a92fc8....
