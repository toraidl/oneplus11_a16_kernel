# M0/M1 execution checklist

Owners are roles from the release plan; assign named maintainers and backups before executing. The listed work is not authorization for a device run, repository creation, external disclosure, commit or push.

| # | Priority action | Owner | Gate / completion evidence | State |
|---:|---|---|---|---|
| 1 | Record E5s as the accepted MDP-only kernel/ADB/DRM milestone and M0 precursor; preserve the cohort hashes and keep raw evidence private. | QA (Q) + kernel lead (K) | Run report, payload readback and exact accepted hashes reconciled; no sensitive IDs in summary. | Prepared here |
| 2 | Reconcile the exact Image build inputs: source trees, dirty diffs, generated headers, config, symvers, command line, and source-to-Image fingerprint. | Build (B) + K | Reconstructible source lock and explicit disposition for every changed file; no unexplained `-dirty` inputs. | Open |
| 3 | Complete the E5s 69-module manifest, mapping every packed module to source revision, config, provider dependencies, license, notices and binary hash. | B + K + compliance (L) | No unowned, binary-only or unknown-origin module in the proposed package; quarantine unresolved entries. | Open |
| 4 | Reconcile `msm_drm.ko` and `arm_smmu.ko` against exact clean source snapshots and the nine E5s patch files; review contributors, license tags and patch provenance. | K + subsystem owners + L | Rebuild-source correspondence established; independent SMMU/secure-path review recorded. | Open |
| 5 | Recover and audit editable DTS/DTSI, DTBO ordering, source ownership and the MDP splash phandle/range; separate comparison decompiles from distributable source. | DT owner (K) + L | Authorized editable source and a source-to-DTB record; test-only splash changes remain excluded from production. | Open |
| 6 | Enumerate and sanitize every initramfs member, including the inherited E5c/E5d template, ADB/init helpers, module copies, notices and embedded trust material. | Security (S) + B + L | Complete member ledger and scan report; all stock/proprietary/credential-bearing content excluded from staging. | Open |
| 7 | Complete toolchain lock and license review for Clang/LLD, LLVM auxiliary tools, dtc/libufdt, Python, packer and host dependencies. | B + L | Exact versions/hashes, origin and redistribution decision for every build input. | Partial: four executables pinned |
| 8 | Have QA define the single next M0 candidate and test plan for `sys.boot_completed=1`, visible stable UI plus physical input, expected mounts/data/unlock path, ADB policy and stock recovery. | Q + K + S | Written exact-candidate protocol, target/build identity, STOP/recovery gates and evidence checklist reviewed before any execution. | Open; no device action authorized here |
| 9 | Run one separately authorized M0 attempt on a new reviewed image, preserve first-run evidence, then classify pass/fail against each M0 row. | Q (execution) + K (candidate) | Same-boot captures include target/build identity, `sys.boot_completed=1`, UI/input, mounts/data/ADB and tested stock return; unresolved STOP blocks follow-up. | Blocked on action 8 and applicable authorization |
| 10 | Hold a formal M1 review and approve the exact private staging allowlist; only after approval seed the D1 standalone private tree and record the import lock. | L (accountable) + K/B/S (responsible) | Signed file-level origin/license/source map, no raw/private content, all release-impacting gaps dispositioned. | Open; no repository created |

## Exit conditions

- **M0 passes** only when the full Release Checklist M0 row is evidenced in one identified run. E5s alone remains a precursor because `sys.boot_completed=1`, visible UI/input and normal mount/data-path evidence are absent.
- **M1 passes** only when the exact cohort has complete source mapping, file-level rights and module/firmware inventory, and compliance/security approve a private staging allowlist. Unknown origins block their affected components; keep them quarantined.
- M2 clean build/reproducibility, M3 runtime qualification and M5 public release are later gates. Nothing in this execution package clears them.
