# boot-kebab-v22 — sde-reg-bus vectors flatten (built, awaiting flash test)

Chain: v20 (RPMh channel@0 fix) reached second-stage userspace but MDSS
probe failed on phantom `gcc_iface` (DISP_AHB id 23 unregistered in 5.15
gcc driver). v21 mapped DISP_AHB consumers to DISP_HF_AXI (public
`47fae1f54`); MDSS then progressed to bus parse and failed with
`sde_power_reg_bus_parse:435: qcom,sde-reg-bus scale table property not
found` → probe rc=-22 (see v21 timeline: 5,977 lines, bootcount=2 slot).

Root cause: 5.15 `sde_power_reg_bus_parse` requires a flat 8-cell
`qcom,sde-reg-bus,vectors-KBps` on the mdss node. The 4.19 DT keeps the
vote table only in the child `qcom,sde-reg-bus` node's
`qcom,msm-bus,vectors-KBps` (src,dst,ab,ib rows). boot52 has the flat
property `<0 0 0 0x12c00 0 0x249f0 0 0x493e0>`.

Fix (public `kernel_sm8250_5.15` @ `aa156daff`): dt_migrate derives the
flat (ab,ib) pairs from the child node; gate extended to require the
8-cell property. Regenerated DTB `763a29e4…` verified to contain the
exact boot52 flat values; fdtoverlay PASS.

v22 image: `boot-kebab-v22.img` SHA-256 `97f177bfd641e5aaff3ab538d53864274afae421d57ab17ffbbc8d8d97a312f2`
(stock init, full boot). Test criterion via REC-pulled `kernel_log`:
no `bus parse failed`, `mdss_mdp` probe success, DSI display probe past
`-517` defer loop. No screen observation needed.
