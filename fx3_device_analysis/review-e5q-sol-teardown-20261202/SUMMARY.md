# Recommendation

Hold the existing E5r image. Review and build one replacement with 0001–0004, GEM and component/address-space unwind fixes 0006–0008, and the headless splash safety changes 0009a–c. Omit 0005a/b.

E5q's raw stacks identify unbalanced CPU map pins on DSPP and per-CTL reg-DMA GEMs. They also identify PID 1 waiting recursively on `component_mutex` when failed master bind unregisters its borrowed SMMU child. The plane catalog fix can prevent the particular cleanup that exposed these bugs. It leaves the earlier S1 transition over an unmapped, still-fetching splash range in place.

For the no-connector trial, reserve and map the exact splash range in CB5's DMA domain before enabling S1 and leave its lifetime with the platform client. The one functional progression remains plane bring-up. The added safety fixes address deterministic defects in paths the same boot can execute. Zero-connector DRM registration, a quiet unsecure context, and healthy stock return are the acceptance boundaries for the reviewed run.

The workspace now contains a built, offline-gated E5r image marked unrun, SHA-256 `4c661c1030c0d9ed6ffe623711db6c3e2a8fce8c7cf01319bb0f3d46356c2d3d`. It predates these fixes. The replacement series passed hash and zero-fuzz/zero-offset application checks. Source review and patch application are the end of this task's verification boundary. [E5r status](/home/bruce/kernel_build/fx3_device_analysis/review-e5r-neon-plane-20261202/REPORT.md) · [Application record](/home/bruce/kernel_build/fx3_device_analysis/review-e5q-sol-teardown-20261202/patches/APPLY-CHECK.txt)
