# E5t primary DSI recommendation

Build one E5t from the accepted E5s image inputs. Replace only `msm_drm.ko` using patches 0001–0006 in this directory. Carry the exact E5s `arm_smmu.ko` and boot DTB.

E5t restores the primary display's platform probe and component match and restores the PHY/controller subdrivers. The secondary display, writeback and secure SMMU child stay excluded. The first runtime goal is one usable primary DSI connector, with the inherited splash route recognized and its link-clock handoff returned successfully. A firmware logo or registered DRM card alone is insufficient evidence for that goal.

Keep the accepted read-only CB5 identity map. SDE borrows that exact map while it imports the firmware CTL/LM/DSC state. KMS cleanup and the first commit can release SDE's handoff state without removing the domain mapping or freeing the reserved pages. Require a valid DSI0 route and bail out before cold fallback when it is missing. The encoder fix is the prior reviewed diff against an identical source file. The shared DSI command GEM has a separate ownership fix because bridge allocation precedes splash configuration and the same error path can reach its deallocator.

E5l did not retain the faulting PC. E5t brackets panel votes, the first CTL access, GDSC, IRQ setup, link clocks and brightness handoff with durable markers. The series passed hash checks and zero-fuzz, zero-offset patch application against E5s. Compilation, package validation and the single device run are pending. [E5s accepted evidence](/home/bruce/kernel_build/fx3_device_analysis/e4f-e5s-run-20261202T032327Z/FINDING.md) · [Apply check](/home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-primary-20261202/patches/APPLY-CHECK.txt)
