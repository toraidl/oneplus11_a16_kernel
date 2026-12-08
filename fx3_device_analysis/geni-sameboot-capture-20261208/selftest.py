#!/usr/bin/env python3
"""Host-only fixture checks. This file never invokes ADB or a device script."""

from pathlib import Path
import contextlib
import io
import json
import struct
import subprocess
import tempfile
from types import SimpleNamespace

import collect as c

ROOT = Path("/home/bruce/kernel_build")
BOOT = "aefe4674-35e4-4cda-a501-3ea26f425f6a"
OTHER_BOOT = "5d13d461-3404-4677-b55b-51102dc18bb6"


def val(key, text):
    return f"{c.WIRE}\tVALUE\t{key}\t{text}\n"


def block(key, text, rc=0):
    return f"{c.WIRE}\tBEGIN\t{key}\n{text}\n{c.WIRE}\tEND\t{key}\t{rc}\n"


def fixture(arm, last_boot=BOOT, bad_log=""):
    text = ""
    for phase, boot_id in (("start", BOOT), ("end", last_boot)):
        values = {"boot_id": boot_id, "slot": "_a", "kernel": c.BASE["kernel"],
                  "serial": c.BASE["serial"], "model": c.BASE["model"], "device": c.BASE["device"],
                  "uid": "2000" if arm == "S" else "0", "selinux": "Enforcing",
                  "boot_completed": "1", "dtb_prop": "0", "dtbo_prop": "0"}
        text += "".join(val(phase + "/" + k, v) for k, v in values.items())
    text += block("kernel/dmesg", bad_log or "[    0.000000] Linux version fixture") + val("done", arm)
    return text.encode()


def expect_stop(function, pattern):
    try:
        function()
    except c.Stop as err:
        assert pattern in str(err), (pattern, err)
    else:
        raise AssertionError(f"missing STOP {pattern}")


def seal(path, arm):
    values, blocks = c.parse_wire(fixture(arm))
    (path / "capture.out").write_bytes(fixture(arm))
    receipt = {"arm": arm, "identity": c.verify_identity(values, blocks, arm),
               "outcome": "CAPTURED_REVIEW_PENDING", "host_utc_anchor": "fixture",
               "files": c.bundle_hashes(path)}
    c.write_json(path / "receipt.json", receipt)
    return receipt


def reconstruct_reference(folder):
    paths = c.local_baseline(ROOT)["inputs"]
    boot = Path(paths["boot"]["path"]).read_bytes()
    u32 = lambda x: struct.unpack_from("<I", boot, x)[0]
    page = u32(36)
    offset = page + sum((u32(x)+page-1)//page*page for x in (8, 16, 24, 1632))
    base, fixture_dtb = folder / "base.dtb", folder / "reconstructed-test-fixture.dtb"
    base.write_bytes(boot[offset:offset + u32(1648)])
    tool = ROOT / ".kernel-sources/e5d9-v8-kernel-out/scripts/dtc/fdtoverlay"
    argv = [tool, "-i", base, "-o", fixture_dtb, paths["overlay"]["path"]]
    subprocess.run(argv, check=True)
    nodes = c.inspect_fdt(fixture_dtb.read_bytes())
    (folder / "binary-fdt.out").write_bytes(fixture_dtb.read_bytes())
    marker = folder / "binary-fdt.err"
    marker.write_text(f"FX3_BINARY_START fdt {BOOT} _a\nFX3_BINARY_END fdt {BOOT} _a\n")
    assert c.binary_ok("fdt", folder, BOOT, "_a")["sha256"] == c.digest(fixture_dtb)
    expect_stop(lambda: c.binary_ok("fdt", folder, OTHER_BOOT, "_a"), "same-boot markers")
    assert c.digest(fixture_dtb) == "1075c7d9934664cdb0b391bd504752a3797247ffc26a1591439d34b24a94312a"
    for addr, expected in c.BASE["controllers"].items():
        result = c.dt_result(nodes, addr, expected)
        assert all(result["checks"].values()) and all(result["clients"].values()), result
    print("PASS offline reconstructed fixture traverses both FDT buses and all four clients; binary guards reject mixed boot IDs")


def main():
    valid = "List of devices attached\n7f95dee9 device usb:1-2 model:PEDM00 device:OP4E5D transport_id:7\n"
    assert c.usb_transport(valid) == 7
    expect_stop(lambda: c.usb_transport(valid + "other device usb:1-3\n"), "exactly one")
    expect_stop(lambda: c.usb_transport(valid.replace("device usb:1-2", "offline")), "exactly one")
    expect_stop(lambda: c.usb_transport(valid.replace("usb:1-2", "")), "non-USB")
    identity = c.verify_identity(*c.parse_wire(fixture("S")), "S")
    assert identity["boot_id"] == BOOT
    assert c.verify_identity(*c.parse_wire(fixture("P")), "P", identity)["uid"] == "0"
    expect_stop(lambda: c.verify_identity(*c.parse_wire(fixture("P")), "P",
                                         dict(identity, boot_id=OTHER_BOOT)),
                "arms disagree")
    expect_stop(lambda: c.verify_identity(*c.parse_wire(fixture("S", OTHER_BOOT)), "S"), "changed boot_id")
    expect_stop(lambda: c.verify_identity(*c.parse_wire(fixture("S", bad_log="Kernel panic")), "S"), "fatal kernel")
    expect_stop(lambda: c.verify_identity(*c.parse_wire(fixture("S").split(b"\tVALUE\tdone")[0]), "S"),
                "incomplete")
    assert c.irq_rows("482: 13 1 0 GIC 0 Level 888000.i2c\n483: 2 0 0 GIC 0 Level 994000.i2c", "888000") == {"482": 14}
    assert c.index_evidence({"dtbo_prop": "0"}, {"identity/cmdline": {"rc": 0, "text":
               'androidboot.dtbo_idx=0'}, "identity/bootconfig": {"rc": 0, "text":
               'androidboot.dtbo_idx = "1"'}}, "dtbo") == ["0", "1"]
    print("PASS USB identity, duplicate/offline/network rejection, same-boot and incomplete/fatal guards")
    with tempfile.TemporaryDirectory(prefix="fx3-geni-host-fixture-") as temp:
        folder = Path(temp)
        shell_dir = folder / "shell"
        shell_dir.mkdir()
        s = seal(shell_dir, "S")
        approval_path = folder / "approval.json"
        approval = {"arm": "P", "boot_id": BOOT, "slot": "_a", "serial": c.BASE["serial"],
                    "shell_receipt_sha256": c.digest(shell_dir / "receipt.json"), "approved_by": "fixture",
                    "approved_at": "fixture", "root_channel": "existing-root", "allow_reserve5": False}
        c.write_json(approval_path, approval)
        assert c.approval_for(approval_path, shell_dir, s) == approval
        approval_path.write_text(json.dumps(dict(approval, boot_id=OTHER_BOOT)))
        expect_stop(lambda: c.approval_for(approval_path, shell_dir, s), "does not bind")
        review_path = folder / "review.json"
        with contextlib.redirect_stdout(io.StringIO()):
            status = c.review(SimpleNamespace(shell=shell_dir, privileged=None,
                                               attestation=None, output=review_path))
        report = json.loads(review_path.read_text())
        assert status == 20 and report["outcome"] == "STOP_UNVERIFIED"
        assert any("FDT unavailable" in gap for gap in report["gaps"])
        assert any("DTBO identity" in gap for gap in report["gaps"])
        (shell_dir / "capture.out").write_text("retained result changed")
        expect_stop(lambda: c.read_receipt(shell_dir, "S"), "hashes changed")
        stop = folder / "fx3_device_analysis/exp-boot1/device-logs"
        stop.mkdir(parents=True)
        (stop / "STOP_ALL_TESTS").touch()
        expect_stop(lambda: c.check_stop(folder), "existing STOP marker")
        reconstruct_reference(folder)
    print("PASS approval binding, missing-privilege gaps, first-outcome seal and STOP gate")
    print("PASS no adb/device calls or image construction")
    contract_check()



# Contract test: every identity datum the parser requires must be emitted under
# exactly that key by the shipped device scripts. The original offline fixture
# fabricated the wire text, so a script/parser key mismatch could pass selftest
# and only fail on the device (product vs model, run 20261208T1105Z).
def contract_check():
    script = (c.HERE / "device-capture.sh").read_text()
    required = ("boot_id", "slot", "kernel", "model", "device", "serial",
                "selinux", "boot_completed", "uid", "dtb_prop", "dtbo_prop")
    missing = [key for key in required if f'/{key}"' not in script]
    assert not missing, f"device-capture.sh does not emit {missing}"
    values, blocks = c.parse_wire(fixture("S"))
    parsed = c.identity(values, "start")
    absent = [key for key in required if not parsed.get(key)]
    assert not absent, f"fixture does not satisfy parser keys {absent}"
    script = (c.HERE / "device-capture.sh").read_text()
    for name in ("tag", "entry", "node"):
        assert f"\n    {name}=$1" not in script, \
            f"device-capture.sh assigns bare {name}; helper variable shadowing mis-keyed output"
    assert 'pm_tag=$1' in script and 'dt_node_key=$1' in script
    binary = (c.HERE / "device-binary.sh").read_text()
    assert 'aonly' in binary and 'aonly' in script, "non-A/B slot contract missing"
    print("PASS device-script identity keys and non-A/B slot contract match the parser")

if __name__ == "__main__":
    main()
