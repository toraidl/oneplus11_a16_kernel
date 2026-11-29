# Main review: first private USB PHY core builds

2026-11-29. Host-only review. No device action.

Accept the corrected charger-capability patch direction, successful builds and static import evidence; retain HOLD on these two images as the final controlled pair. Do not describe their differences from the frozen Image as metadata-only.

All 20 delivered checksum entries match. Reported exact config and complete symvers equality are useful. Main independently verified that the original shared Image, vmlinux and symvers still have hashes 0ff4cfba..., 8d05d746... and b728e000... respectively.

Important isolation correction: the private source directories' kernel/oplus_cpu and drivers/soc/oplus/storage links resolve to the shared vendor CPU/storage directories. The successful logs compile objects through those links. Shared tune.o/procfs.o timestamps at 16:11 match the build, and their .cmd files show output through those linked paths. Thus the claim that no shared build outputs were modified is not supported. No source rollback or artifact cleanup is authorized; preserve current evidence. Frozen Image/vmlinux/symvers remain intact, and this finding does not establish a device-state change.

The pair also uses different absolute compilation directories for baseline and patched sources. That mixes build-path variation into the patch comparison. The next build must use one genuinely isolated source path, preserve baseline artifacts, apply only the reviewed phy.c patch, then rebuild in that same path with controlled metadata.

Targeted main-thread IR check: frozen phy.o and rebuilt baseline phy.o's existing llvm-dis outputs match exactly in both parts after normalizing source-directory strings and excluding only disassembler ModuleID and module-summary path/hash records. All remaining IR text is preserved in this comparison. Normalized hashes: part0 e1923805b51ea1da61da257ec6e170c143b68dddffcd7aba812bfbecd316dac4; part1 1cc790d95501bbea31a3716fd8c3fdb8679d3f7a30b752dd3001d509e22417c0. This narrows the PHY object difference, not the whole Image or every compile unit.

The second task is authorized to correct isolation, compare the critical experimental objects/source provenance, and create a same-path unpatched/patched offline pair. It must copy real vendor source content into private directories, prevent writes through escaping symlinks, pin release metadata without sharing a writable Git index, and verify shared outputs before/after. No repeated full rebuild merely to chase the old hash is required beyond the bounded corrected pair.

Exact old-byte reproduction is a strong evidence option, not the sole possible acceptance route. If it remains unreproduced but source/config/toolchain, the intended pair delta, required kexec/module features and static ABI are reviewable, a separately authorized unpatched-baseline device experiment may establish the new baseline before a patched experiment. That requires concrete packages and another main review. It does not label the new baseline equivalent in advance or skip runtime validation.

No device startup or candidate execution is authorized here. Preserve the original frozen baseline and both first-round build artifacts.
