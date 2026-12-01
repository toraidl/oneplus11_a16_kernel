# E4f-r12 full E2c order result

- Image bca21087...; SMMU probe completes reset_exit/smr_mask/interrupt_selftest.
- TLMM/pinctrl GPIO init starts (`gpio_init_enter`, skip_direction=-1 trace=1)
  and the persisted tail ends there; device returns via PS_HOLD hard reset.
- Full E2c module order did not move past pinctrl; SMMU fix from r10 is retained.
- Tail is a truncated prefix; exact reset edge not proven.
