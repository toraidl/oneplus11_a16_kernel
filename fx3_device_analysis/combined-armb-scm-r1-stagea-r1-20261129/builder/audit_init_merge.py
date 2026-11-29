#!/usr/bin/env python3
"""Prove the merged init is exactly Stage-A R1 plus two lifted blocks.

For each of the three sources, assert the merged file contains the lifted text
verbatim and that every remaining difference against Stage-A R1 is confined to
the declared insertion/replacement sites.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
C = TASK / "candidate"
EV = TASK / "evidence"

STAGE_A = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate/init_kexecfull.c"
SCM = ANALYSIS / "scm-readiness-candidate-r1-20261129/candidate/init_kexecfull.c"
ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched/init_kexecfull.c"


def main() -> int:
    merged = (C / "init_kexecfull.c").read_text()
    stage_a = STAGE_A.read_text()
    scm = SCM.read_text()
    arm_b = ARM_B.read_text()

    scm_block = scm[
        scm.index("/* SCM readiness S0 runtime gates:"):
        scm.index("/* Shared by the freestanding init and host fixture harness. */")
    ]
    ssphy_block = arm_b[
        arm_b.index("\t{\n\t\tchar pdphy_device[192] = \"\", pdphy_driver[512] = \"\";\n"
                    "\t\tchar ssphy_device[192] = \"\", ssphy_driver[512] = \"\";"):
        arm_b.index('\tklog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation;')
    ]

    checks = {
        "scm_block_verbatim": scm_block in merged,
        "ssphy_block_verbatim": ssphy_block in merged,
        "stage_a_iommu_sequence_verbatim": (
            "static void stagea_iommu_load_sequence(void){" in merged
            and "loadrep(\"/modules/iommu-logger.ko\");\n"
                "\tloadrep(\"/modules/qcom_iommu_util.ko\");" in merged
        ),
        "single_str_eq": merged.count("static int str_eq(") == 1,
        "single_loadrep": merged.count("static void loadrep(") == 1,
        "no_stagea_ssphy_skip": (
            "SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope" not in merged
        ),
        "no_scm_ssphy_skip": (
            "SSPHY-LOAD skipped=1 reason=scm_s0_provider_only_excluded" not in merged
        ),
        "no_active_arm_smmu": (
            'loadrep("/modules/arm_smmu.ko");' not in
            merged.replace('/*loadrep("/modules/arm_smmu.ko");*/', "")
        ),
        "single_capture_label": merged.count("\nscm_capture_and_handoff:") == 1,
        "combined_phase_banner": "phase=combined-armb-scm-r1-stagea-r1" in merged,
    }

    # Line-level diff against Stage-A: classify every changed hunk.
    diff = list(difflib.unified_diff(
        stage_a.splitlines(), merged.splitlines(), "stage-a", "combined", n=1, lineterm=""
    ))
    hunks = []
    current = None
    for line in diff:
        if line.startswith("@@"):
            current = {"header": line, "added": 0, "removed": 0, "sample": []}
            hunks.append(current)
        elif current is not None and line[:1] in "+-":
            current["added" if line[0] == "+" else "removed"] += 1
            if len(current["sample"]) < 3:
                current["sample"].append(line[:120])

    # Every changed hunk must start inside one of the three declared edit sites:
    #   SCM block inserted after str_eq (old line 325)
    #   qcom-scm load replaced by the gated sequence (old line 1241)
    #   Stage-A SSPHY skip block replaced by the Arm B block (old line 1289+)
    allowed = set([325, 1241]) | set(range(1289, 1303))
    hunk_starts = []
    for hunk in hunks:
        import re as _re
        match = _re.match(r"@@ -(\d+),?(\d*) \+", hunk["header"])
        hunk_starts.append(int(match.group(1)))
    structural = {
        "hunk_count": len(hunks),
        "hunks": hunks,
        "hunk_old_starts": hunk_starts,
        "allowed_old_starts": sorted(allowed),
        "hunk_count_ok": all(start in allowed for start in hunk_starts),
    }

    result = all(checks.values()) and structural["hunk_count_ok"]
    report = {
        "result": "PASS" if result else "FAIL",
        "checks": checks,
        "structural": structural,
        "sizes": {
            "stage_a_lines": len(stage_a.splitlines()),
            "scm_lines": len(scm.splitlines()),
            "arm_b_lines": len(arm_b.splitlines()),
            "merged_lines": len(merged.splitlines()),
            "scm_block_lines": len(scm_block.splitlines()),
            "ssphy_block_lines": len(ssphy_block.splitlines()),
        },
    }
    EV.mkdir(exist_ok=True)
    (EV / "init-merge-audit.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({
        "result": report["result"],
        "failed_checks": [k for k, v in checks.items() if not v],
        "hunk_count": len(hunks),
        "sizes": report["sizes"],
    }, indent=2))
    return 0 if result else 1


if __name__ == "__main__":
    raise SystemExit(main())
