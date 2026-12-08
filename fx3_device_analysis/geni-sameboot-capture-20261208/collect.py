#!/usr/bin/env python3
"""Operator-only host collector. Preflight and review have no ADB dependency."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = json.loads((HERE / "baseline.json").read_text())
WIRE = "FX3_GENI_V1"
BOOT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
FATAL = re.compile(r"Kernel panic|Internal error: Oops|Unable to handle kernel|"
                   r"Synchronous External Abort|BUG: soft lockup|watchdog: BUG:", re.I)


class Stop(Exception):
    pass


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")


def read_json(path):
    return json.loads(path.read_text())


def check_stop(repo):
    for rel in ("fx3_device_analysis/STOP_ALL_TESTS",
                "fx3_device_analysis/exp-boot1/device-logs/STOP_ALL_TESTS"):
        marker = repo / rel
        if marker.exists() or marker.is_symlink():
            raise Stop(f"existing STOP marker: {marker}")


def local_baseline(repo):
    pins = {}
    for kind, (rel, expected) in BASE["inputs"].items():
        path = repo / rel
        actual = digest(path)
        if actual != expected:
            raise Stop(f"local {kind} hash mismatch")
        pins[kind] = {"path": str(path), "sha256": actual}
    boot = Path(pins["boot"]["path"]).read_bytes()
    if boot[:8] != b"ANDROID!":
        raise Stop("local boot header is not Android boot v2")
    def u32(off):
        return struct.unpack_from("<I", boot, off)[0]

    page = u32(36)
    if u32(40) != 2 or page != 4096 or len(boot) != 90_685_440:
        raise Stop("local boot header/size differs from boot-28")
    def padded(size):
        return (size + page - 1) // page * page

    offset = page + sum(padded(u32(off)) for off in (8, 16, 24, 1632))
    dtb = boot[offset:offset + u32(1648)]
    kernel = boot[page:page + u32(8)]
    if sha(dtb) != BASE["dtb_sha256"] or sha(kernel) != BASE["kernel_sha256"]:
        raise Stop("local boot-28 component mismatch")
    overlay = Path(pins["overlay"]["path"]).read_bytes()
    header = struct.pack(">16I", 0xd7b7ab1e, 64 + len(overlay), 32, 32, 1, 32,
                         4096, 0, len(overlay), 64, 0, 0, 0, 0, 0, 0)
    size = BASE["dtbo_partition_bytes"]
    if sha((header + overlay).ljust(size, b"\0")) != BASE["dtbo_sha256"]:
        raise Stop("local DTBO reference does not reproduce the archived hash")
    return {"status": "SOURCE_VERIFIED", "inputs": pins, "boot_bytes": len(boot),
            "dtb_sha256": sha(dtb), "kernel_sha256": sha(kernel),
            "archived_dtbo_sha256": BASE["dtbo_sha256"]}


def parse_wire(raw):
    values = defaultdict(list)
    blocks = {}
    active = None
    for line in raw.decode("utf-8", errors="replace").splitlines():
        fields = line.split("\t", 3)
        if fields[0] == WIRE and len(fields) >= 3:
            verb, key = fields[1:3]
            if active is not None and verb == "END" and key == active and len(fields) == 4:
                blocks[key]["rc"] = int(fields[3])
                active = None
                continue
            if active is None and verb == "BEGIN" and len(fields) == 3:
                if key in blocks:
                    raise Stop(f"duplicate block: {key}")
                blocks[key] = {"text": [], "rc": None}
                active = key
                continue
            if active is None and verb == "VALUE" and len(fields) == 4:
                values[key].append(fields[3])
                continue
        if active is not None:
            blocks[active]["text"].append(line)
    for block in blocks.values():
        block["text"] = "\n".join(block["text"]).rstrip("\n")
    return dict(values), blocks


def one(values, name):
    rows = values.get(name, [])
    return rows[0] if len(rows) == 1 else None


def block_text(blocks, name):
    block = blocks.get(name, {})
    return block.get("text") if block.get("rc") == 0 else None


def identity(values, phase):
    return {key.rsplit("/", 1)[-1]: one(values, key)
            for key in values if key.startswith(phase + "/")}


def verify_identity(values, blocks, arm, expected=None):
    if "stop" in values:
        raise Stop("device identity/transport guard: " + ", ".join(values["stop"]))
    first, last = identity(values, "start"), identity(values, "end")
    for key in ("boot_id", "slot", "serial", "kernel", "model", "device", "selinux",
                "boot_completed", "uid", "dtb_prop", "dtbo_prop"):
        if first.get(key) is None or first[key] != last.get(key):
            raise Stop(f"{arm}: missing or changed {key}")
    for key in ("serial", "kernel", "model", "device"):
        if first[key] != BASE[key]:
            raise Stop(f"{arm}: wrong {key}")
    if not BOOT_ID.fullmatch(first["boot_id"]) or first["slot"] not in ("_a", "_b", "aonly"):
        raise Stop(f"{arm}: boot ID or slot invalid")
    if first["selinux"] != "Enforcing" or first["boot_completed"] != "1":
        raise Stop(f"{arm}: wrong execution environment")
    if first["uid"] != {"S": "2000", "P": "0"}[arm]:
        raise Stop(f"{arm}: unexpected shell privilege")
    if expected and any(first[k] != expected[k] for k in ("boot_id", "slot", "serial")):
        raise Stop("arms disagree on boot ID, serial or slot")
    if one(values, "done") != arm or any(b["rc"] is None for b in blocks.values()):
        raise Stop(f"{arm}: incomplete device stream")
    dmesg = "\n".join((block_text(blocks, key) or "") for key in ("kernel/dmesg", "kernel/dmesg_end"))
    if FATAL.search(dmesg):
        raise Stop(f"{arm}: fatal kernel evidence")
    modules = block_text(blocks, "kernel/modules") or ""
    if re.search(r"^(fx3_fastchg|i2c_qcom_geni|oplus_chg)\s", modules, re.M):
        raise Stop(f"{arm}: competing or experimental charging/GENI module loaded")
    return first


def command(adb, transport, script, args, root_channel=None):
    shell = shlex.join(["sh", "-s", "--", *args])
    if root_channel == "su-c":
        shell = shlex.join(["su", "-c", shell])
    return ([adb, "-t", str(transport), "shell", "-T", shell], script.read_bytes())


def run(repo, bundle, key, argv, timeout, stdin=None):
    check_stop(repo)
    with (bundle / f"{key}.out").open("xb") as stdout, (bundle / f"{key}.err").open("xb") as stderr:
        try:
            result = subprocess.run(argv, input=stdin, stdin=subprocess.DEVNULL if stdin is None else None,
                                    stdout=stdout, stderr=stderr, timeout=timeout)
        except subprocess.TimeoutExpired as err:
            raise Stop(f"{key} timed out; first output kept") from err
    if result.returncode:
        raise Stop(f"{key} exit {result.returncode}; first output kept")


def bundle_hashes(path):
    return {p.name: digest(p) for p in sorted(path.iterdir()) if p.is_file()
            and p.name != "receipt.json"}


def read_receipt(path, arm):
    rec = read_json(path / "receipt.json")
    if rec["arm"] != arm or rec["files"] != bundle_hashes(path):
        raise Stop(f"{arm}: receipt or artifact hashes changed")
    return rec


def approval_for(path, shell_bundle, shell):
    approval = read_json(path)
    expected = {"arm": "P", "boot_id": shell["identity"]["boot_id"],
                "slot": shell["identity"]["slot"], "serial": BASE["serial"],
                "shell_receipt_sha256": digest(shell_bundle / "receipt.json")}
    if any(approval.get(k) != v for k, v in expected.items()):
        raise Stop("P approval does not bind to finalized S receipt/identity")
    if not approval.get("approved_by") or not approval.get("approved_at"):
        raise Stop("P requires separate coordinator approval")
    if approval.get("root_channel") not in ("existing-root", "su-c"):
        raise Stop("P root channel must be explicitly approved")
    if type(approval.get("allow_reserve5")) is not bool:
        raise Stop("state whether optional reserve5 read was approved")
    return approval


def usb_transport(raw):
    rows = [row for row in raw.splitlines() if row.strip() and
            not row.startswith("List of devices attached")]
    if len(rows) != 1 or not re.match(r"^7f95dee9\s+device\s", rows[0]):
        raise Stop("expected exactly one authorized PEDM00 ADB transport")
    fields = dict(v.split(":", 1) for v in rows[0].split()[2:] if ":" in v)
    if (not fields.get("usb") or fields.get("model") != BASE["model"]
            or fields.get("device") != BASE["device"] or not fields.get("transport_id", "").isdigit()):
        raise Stop("unexpected model, device or non-USB transport")
    return int(fields["transport_id"])


def binary_ok(kind, bundle, boot_id, slot):
    key = "binary-" + kind
    err = (bundle / f"{key}.err").read_text(errors="replace").splitlines()
    for mark in ("START", "END"):
        if err.count(f"FX3_BINARY_{mark} {kind} {boot_id} {slot}") != 1:
            raise Stop(f"{kind}: no bracketing same-boot markers")
    file = bundle / f"{key}.out"
    if kind == "fdt":
        with file.open("rb") as stream:
            header = stream.read(8)
        if len(header) != 8 or struct.unpack(">II", header) != (0xd00dfeed, file.stat().st_size):
            raise Stop("raw FDT magic or data length fails")
    elif file.stat().st_size != 64 * 1024 * 1024:
        raise Stop("reserve5 read is incomplete")
    return {"sha256": digest(file), "bytes": file.stat().st_size}


def collect(args):
    check_stop(args.repo)
    pins = local_baseline(args.repo)
    shell = None
    approval = None
    if args.arm == "P":
        shell = read_receipt(args.shell, "S")
        if shell["outcome"] != "CAPTURED_REVIEW_PENDING":
            raise Stop("S did not finish; preserve the first outcome")
        approval = approval_for(args.approval, args.shell, shell)
    adb = shutil.which("adb")
    if not adb:
        raise Stop("host adb executable missing")
    args.output.mkdir(mode=0o700)
    anchor = datetime.now(timezone.utc).isoformat()
    rec = {"schema": 1, "arm": args.arm, "host_utc_anchor": anchor, "expected": pins,
           "outcome": "STOP", "commands": [], "binary": {}, "identity": None, "issues": []}
    write_json(args.output / "attempt.json", {"arm": args.arm, "host_utc_anchor": anchor})
    if approval:
        write_json(args.output / "approval.json", approval)

    def tracked(key, argv, timeout, script_data=None):
        rec["commands"].append({"name": key, "argv": argv, "timeout_s": timeout,
                                "stdin_sha256": sha(script_data) if script_data else None})
        run(args.repo, args.output, key, argv, timeout, script_data)

    try:
        tracked("adb-devices", [adb, "devices", "-l"], 10)
        transport = usb_transport((args.output / "adb-devices.out").read_text())
        rec["transport_id"] = transport
        root_channel = approval["root_channel"] if approval else None
        expected = shell["identity"] if shell else None
        boot_id, slot = (expected["boot_id"], expected["slot"]) if expected else ("-", "-")
        argv, data = command(adb, transport, HERE / "device-capture.sh",
                             [args.arm, boot_id, slot], root_channel)
        tracked("capture", argv, 55, data)
        values, blocks = parse_wire((args.output / "capture.out").read_bytes())
        rec["identity"] = verify_identity(values, blocks, args.arm, expected)
        if approval:
            kinds = ["fdt"] + (["reserve5"] if approval["allow_reserve5"] else [])
            for kind in kinds:
                argv, data = command(adb, transport, HERE / "device-binary.sh",
                                     [kind, boot_id, slot], root_channel)
                try:
                    tracked("binary-" + kind, argv, 45, data)
                    rec["binary"][kind] = binary_ok(kind, args.output, boot_id, slot)
                except Stop as err:
                    rec["issues"].append(f"{kind}: {err}")
                    break
        if not rec["issues"]:
            rec["outcome"] = "CAPTURED_REVIEW_PENDING"
    except (Stop, OSError, ValueError) as err:
        rec["issues"].append(str(err))
    except KeyboardInterrupt:
        rec["issues"].append("operator interrupted first attempt")
    finally:
        rec["files"] = bundle_hashes(args.output)
        write_json(args.output / "receipt.json", rec)
    print(f'{rec["outcome"]} {args.output / "receipt.json"}')
    return 0 if rec["outcome"] == "CAPTURED_REVIEW_PENDING" else 20


def inspect_fdt(data):
    magic, length, pos, strings, _, version, _, _, str_size, dt_size = struct.unpack_from(">10I", data)
    dt_end, str_end = pos + dt_size, strings + str_size
    if (magic != 0xd00dfeed or length != len(data) or version < 17
            or not (40 <= pos < dt_end <= length and 40 <= strings <= str_end <= length)
            or not (dt_end <= strings or str_end <= pos)):
        raise Stop("invalid raw FDT header")
    nodes, stack = {}, []
    while pos + 4 <= dt_end:
        tag = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if tag == 1:
            end = data.index(0, pos, dt_end)
            stack.append(data[pos:end].decode())
            nodes["/".join(stack) or "/"] = {}
            pos = (end + 4) & ~3
        elif tag == 2 and stack:
            stack.pop()
        elif tag == 3 and stack:
            size, index = struct.unpack_from(">II", data, pos)
            if index >= str_size:
                raise Stop("FDT property name exceeds string table")
            name = data[strings + index:data.index(0, strings + index, str_end)].decode()
            start = pos + 8
            if start + size > dt_end:
                raise Stop("FDT property exceeds structure")
            nodes["/".join(stack) or "/"][name] = data[start:start + size]
            pos = (start + size + 3) & ~3
        elif tag == 9 and not stack:
            return nodes
        elif tag != 4:
            raise Stop("invalid FDT structure record")
    raise Stop("missing FDT end")


def dt_cells(data):
    return list(struct.unpack(f">{len(data)//4}I", data))


def dt_names(data):
    return data.rstrip(b"\0").decode().split("\0") if data else []


def dt_enabled(node):
    return node is not None and node.get("status", b"okay\0") in (b"ok\0", b"okay\0")


def resolve(nodes, path):
    current = nodes.get(path, {})
    return current.get("phandle", current.get("linux,phandle", b""))


def argument_nodes(nodes, controller, prop):
    raw = controller.get(prop, b"")
    return [path for path in nodes if raw and raw == resolve(nodes, path)]


def dt_result(nodes, addr, expected):
    parent = f"/soc/i2c@{addr}"
    node = nodes.get(parent, {})
    clocks = dt_cells(node.get("clocks", b""))
    gcc = dt_cells(resolve(nodes, "/soc/qcom,gcc@100000"))
    clocks_ok = len(gcc) == 1 and clocks[::2] == gcc * 3 and clocks[1::2] == expected["clocks"]
    irq_parent = node.get("interrupt-parent", nodes.get("/soc", {}).get(
        "interrupt-parent", nodes.get("/", {}).get("interrupt-parent", b"")))
    pins = f'/soc/pinctrl@f000000/{expected["pinctrl_stem"]}_pins/{expected["pinctrl_stem"]}'
    checks = {
        "controller_enabled": dt_enabled(nodes.get(parent)),
        "address": dt_cells(node.get("reg", b"")) == [int(addr, 16), 0x4000],
        "compatible": "qcom,i2c-geni" in dt_names(node.get("compatible", b"")),
        "clock_contract": clocks_ok and dt_names(node.get("clock-names", b"")) ==
                          ["se-clk", "m-ahb", "s-ahb"],
        "interrupt_contract": dt_cells(node.get("interrupts", b"")) == expected["irq_cells"]
        and bool(irq_parent) and irq_parent == resolve(nodes, "/soc/interrupt-controller@17a00000"),
        "wrapper": argument_nodes(nodes, node, "qcom,wrapper-core") == [expected["wrapper"]],
        "default_pins": argument_nodes(nodes, node, "pinctrl-0") == [pins + "_active"],
        "sleep_pins": argument_nodes(nodes, node, "pinctrl-1") == [pins + "_sleep"],
        "no_gpi_dt_channel": "dmas" not in node and "dma-names" not in node,
    }
    children = {}
    for address, (name, compatible, reg) in expected["clients"].items():
        child = nodes.get(f"{parent}/{name}")
        valid = dt_enabled(child) and compatible in dt_names(child.get("compatible", b""))
        valid = valid and dt_cells(child.get("reg", b"")) == reg
        if address == "0055":
            valid = valid and "qcom,batt_bq28z610" in child
        children[address] = bool(valid)
    if addr == "994000":
        checks["generic_0x19_pump_disabled"] = not dt_enabled(nodes.get(parent + "/chgpump-charger@19"))
    return {"checks": checks, "clients": children}


def index_evidence(identity_record, blocks, name):
    values = {identity_record.get(name + "_prop", "")} - {""}
    for key in ("identity/cmdline", "identity/bootconfig"):
        content = block_text(blocks, key) or ""
        values.update(re.findall(rf'\bandroidboot\.{name}_idx\s*=\s*"?([^"\s]+)', content))
    return sorted(values)


def irq_rows(text, addr):
    pattern = rf'(?:^|\s){addr}\.i2c(?:$|[\s,])'
    rows = {}
    for line in (text or "").splitlines():
        match = re.match(r"\s*(\d+):\s*((?:\d+\s+)+)", line)
        if match and re.search(pattern, line):
            rows[match[1]] = sum(map(int, match[2].split()))
    return rows


def deferred_reason(text, device):
    for line in (text or "").splitlines():
        match = re.match(rf'^\s*{re.escape(device)}\s+(.+)$', line)
        if match and match[1].strip():
            return line
    return None


def client_state(values, blocks, addr, adapter, client, deferred):
    key = f"{addr}/{adapter}/{client}"
    path = one(values, key + "/resolved")
    device = f'{adapter.removeprefix("i2c-")}-{client}'
    reason = deferred_reason(deferred, device)
    if path is None:
        raw = blocks.get(key + "/path", {}).get("text", "")
        return {"state": "NOT_INSTANTIATED" if "No such file or directory" in raw else "UNVERIFIED",
                "reason": reason, "driver": None, "of_node": None}
    driver = block_text(blocks, key + "/driver")
    missing = blocks.get(key + "/driver_stat", {}).get("text", "")
    if not driver and not reason and missing:
        reason = next((l for l in (block_text(blocks, "kernel/dmesg_end") or block_text(blocks, "kernel/dmesg") or "").splitlines()
                       if re.search(rf'(?<![0-9]){re.escape(device)}(?![0-9a-f])', l)
                       and re.search(r'probe.*(?:failed|error)|(?:failed|error).*probe', l, re.I)), None)
    state = "BOUND" if driver else ("UNBOUND" if "No such file or directory" in missing else "UNVERIFIED")
    return {"state": state, "reason": reason, "driver": driver,
            "waiting_for_supplier": block_text(blocks, key + "/waiting_for_supplier"),
            "modalias": block_text(blocks, key + "/modalias"),
            "of_node": block_text(blocks, key + "/of_node"), "resolved": path,
            "driver_override": block_text(blocks, key + "/driver_override")}


def attested_hashes(path, identity_record):
    receipt = read_json(path)
    expected = {"boot_id": identity_record["boot_id"], "serial": BASE["serial"],
                "slot": identity_record["slot"], "boot_sha256": BASE["inputs"]["boot"][1],
                "vendor_sha256": BASE["inputs"]["vendor"][1],
                "dtb_sha256": BASE["dtb_sha256"], "dtbo_sha256": BASE["dtbo_sha256"]}
    if any(receipt.get(k) != v for k, v in expected.items()):
        raise Stop("image attestation differs from observed boot/slot or pinned baseline")
    source = Path(receipt["evidence_path"])
    if not source.is_absolute() or not source.is_file() or digest(source) != receipt.get("evidence_sha256"):
        raise Stop("image attestation source hash missing or invalid")
    if not receipt.get("reviewed_by") or not receipt.get("method"):
        raise Stop("image attestation is missing the reviewer or attribution method")
    return {"claimed": expected, "source_path": str(source), "source_sha256": digest(source),
            "reviewed_by": receipt["reviewed_by"], "method": receipt["method"],
            "status": "REVIEW_REQUIRED_EXTERNAL_SAME_BOOT_SOURCE"}


def review(args):
    s = read_receipt(args.shell, "S")
    sv, sb = parse_wire((args.shell / "capture.out").read_bytes())
    identity_record = verify_identity(sv, sb, "S")
    if s["outcome"] != "CAPTURED_REVIEW_PENDING" or s["identity"] != identity_record:
        raise Stop("S did not finish; its preserved receipt governs")
    result = {"schema": 1, "boot_id": identity_record["boot_id"], "slot": identity_record["slot"],
              "run_anchor_utc": s["host_utc_anchor"],
              "run_anchor_utc": s["host_utc_anchor"],
              "time_anchors": {"S": s["host_utc_anchor"]}, "observations": {}, "gaps": [],
              "manual_checks": ["external image attestation is an actual same-boot measurement or verified load record",
                                "supplier links and runtime clock/pinctrl/IRQ/PM state are attributable",
                                "review all unexplained unbound clients and boot-log errors",
                                "check observed transfer mode; absence of GPI DT data does not prove FIFO"]}
    gaps = result["gaps"]
    pv, pb, nodes = {}, {}, {}
    combined = dict(sb)
    if args.privileged:
        p = read_receipt(args.privileged, "P")
        approval_for(args.privileged / "approval.json", args.shell, s)
        result["time_anchors"]["P"] = p["host_utc_anchor"]
        if p["outcome"] != "CAPTURED_REVIEW_PENDING":
            gaps.extend(p["issues"])
        try:
            pv, pb = parse_wire((args.privileged / "capture.out").read_bytes())
            verify_identity(pv, pb, "P", identity_record)
        except (OSError, Stop, ValueError) as err:
            gaps.append(f"P evidence cannot be attributed to S: {err}")
            pv, pb = {}, {}
        for key, value in pb.items():
            if value["rc"] == 0:
                combined[key] = value
        if pb and "fdt" in p["binary"]:
            raw = args.privileged / "binary-fdt.out"
            try:
                if p["binary"]["fdt"] != binary_ok("fdt", args.privileged, identity_record["boot_id"],
                                                   identity_record["slot"]):
                    raise Stop("P raw FDT receipt differs from actual stream")
                nodes = inspect_fdt(raw.read_bytes())
                result["observations"]["live_fdt_sha256"] = digest(raw)
            except (Stop, OSError, ValueError, struct.error) as err:
                gaps.append(str(err))
    if not nodes:
        gaps.append("same-boot privileged raw FDT unavailable")
    if args.attestation:
        try:
            result["observations"]["attribution"] = attested_hashes(args.attestation, identity_record)
        except (Stop, OSError, ValueError, KeyError) as err:
            gaps.append(f"image attribution unverified: {err}")
    else:
        gaps.append("same-boot boot/vendor/base-DTB/DTBO identity not corroborated by a reviewed external record")
    for key in ("dtb", "dtbo"):
        choices = index_evidence(identity_record, combined, key)
        result["observations"][key + "_indices"] = choices
        if choices != [BASE[key + "_idx"]]:
            gaps.append(f"missing, conflicting or unexpected live {key} index")
    deferred = block_text(combined, "kernel/deferred")
    if deferred is None:
        gaps.append("deferred-probe list inaccessible")
    logs = block_text(combined, "kernel/dmesg_end") or block_text(combined, "kernel/dmesg")
    if not logs or not re.search(r'^\[\s*0\.0+\].*(Linux version|Booting Linux)', logs, re.M):
        gaps.append("kernel boot start missing from dmesg ring")
    if block_text(combined, "kernel/modules") is None:
        gaps.append("module inventory inaccessible")
    smb5_s = block_text(sb, "platform/smb5/driver_path")
    smb5_p = block_text(pb, "platform/smb5/driver_path")
    def linked_driver(text):
        return [line.split(" -> ", 1)[1] for line in (text or "").splitlines() if " -> " in line]

    if not linked_driver(smb5_s or smb5_p):
        gaps.append("SMB5 runtime driver link missing")
    elif smb5_s and smb5_p and linked_driver(smb5_s) != linked_driver(smb5_p):
        gaps.append("SMB5 runtime binding changed between arms")
    for addr, expected in BASE["controllers"].items():
        observation = {}
        result["observations"][addr] = observation
        if nodes:
            observation["live_dt"] = dt_result(nodes, addr, expected)
            if not all(observation["live_dt"]["checks"].values()) or not all(observation["live_dt"]["clients"].values()):
                gaps.append(f"{addr}: raw live DT contract differs from reference")
        ad_s, ad_p = sv.get(addr + "/adapter", []), pv.get(addr + "/adapter", [])
        adapters = ad_p or ad_s
        driver_s = block_text(sb, addr + "/controller/driver")
        driver_p = block_text(pb, addr + "/controller/driver")
        if (ad_s and ad_p and ad_s != ad_p) or (driver_s and driver_p and driver_s != driver_p):
            gaps.append(f"{addr}: runtime binding changed between arms")
        driver = driver_p or driver_s
        observation["driver"] = driver
        observation["adapters"] = adapters
        if not driver or driver.rsplit("/", 1)[-1] != "geni_i2c" or len(adapters) != 1:
            gaps.append(f"{addr}: expected bound geni_i2c and one controller-owned adapter")
        else:
            values_for_clients = pv if ad_p else sv
            observation["clients"] = {}
            for client in expected["clients"]:
                state = client_state(values_for_clients, combined, addr, adapters[0], client, deferred)
                observation["clients"][client] = state
                if state["state"] != "BOUND" and not state["reason"]:
                    gaps.append(f"{addr}:{client}: exact reason for missing bind/instantiation unverified")
                if state["state"] == "BOUND":
                    of_node = state["of_node"] or ""
                    expected_path = f'/soc/i2c@{addr}/{expected["clients"][client][0]}'
                    if not of_node.endswith(expected_path):
                        gaps.append(f"{addr}:{client}: bound client OF parent/address disagree")
                if state["state"] == "BOUND" and (client != "0055" or
                        not state["driver"].endswith("/fx3-bq28z610-bms")):
                    gaps.append(f"{addr}:{client}: client bound outside the expected boot-28 cohort")
            if addr == "994000" and one(values_for_clients, f"{addr}/{adapters[0]}/0019/resolved") is not None:
                gaps.append("994000: disabled 0x19 generic pump is instantiated")
        traces = {}
        for phase in ("s0", "s1", "p0", "p1"):
            traces[phase] = irq_rows(block_text(combined, f"{phase}/interrupts"), addr)
        observation["irq_counts"] = traces
        progress = any(len(before) == len(after) == 1 and before.keys() == after.keys()
                       and next(iter(after.values())) > next(iter(before.values()))
                       for before, after in ((traces["s0"], traces["s1"]), (traces["p0"], traces["p1"])))
        if not progress:
            gaps.append(f"{addr}: Linux IRQ progress not observed during passive sampling")
        snaps = {phase: {name: block_text(combined, f"{phase}/{addr}/{name}")
                         for name in ("runtime_status", "runtime_usage", "runtime_active_time",
                                      "runtime_suspended_time", "driver")}
                 for phase in ("s0", "s1", "p0", "p1")}
        observation["runtime_pm"] = snaps
        # 5.15 has no /power/runtime_usage (that file appears in 6.x); the
        # active/suspended time pair is the real counter set on this kernel.
        if not any(v["runtime_status"] and (v["runtime_active_time"] is not None
                                            or v["runtime_suspended_time"] is not None)
                   for v in snaps.values()):
            gaps.append(f"{addr}: runtime PM status or active/suspended time missing")
        if not any(a["runtime_status"] and b["runtime_status"]
                   and (a["runtime_status"] != b["runtime_status"] or
                        (a["runtime_active_time"] not in (None, b["runtime_active_time"])
                         and b["runtime_active_time"] is not None))
                   for a, b in ((snaps["s0"], snaps["s1"]), (snaps["p0"], snaps["p1"]))):
            gaps.append(f"{addr}: runtime activity or transition not observed")
        suppliers = block_text(combined, f"{addr}/controller/fw_devlink")
        supplier_wait = block_text(combined, f"{addr}/controller/waiting_for_supplier")
        observation["controller_deferred_reason"] = deferred_reason(deferred, addr + ".i2c")
        observation["supplier_links"] = suppliers
        observation["waiting_for_supplier"] = supplier_wait
        if suppliers is None or supplier_wait == "1":
            gaps.append(f"{addr}: supplier links unavailable or provider still waiting")
        if block_text(combined, f"{addr}/controller/driver_override") is None:
            gaps.append(f"{addr}: controller driver_override could not be read")
        clock_names = ("gcc_qupv3_wrap2_s2_clk", "gcc_qupv3_wrap_2_m_ahb_clk", "gcc_qupv3_wrap_2_s_ahb_clk") if addr == "888000" else (
            "gcc_qupv3_wrap0_s5_clk", "gcc_qupv3_wrap_0_m_ahb_clk", "gcc_qupv3_wrap_0_s_ahb_clk")
        observation["clock_counts"] = {clock: {metric: block_text(combined, f"resources/{clock}/{metric}")
                                              for metric in ("clk_prepare_count", "clk_enable_count")}
                                       for clock in clock_names}
        if any(v is None for counts in observation["clock_counts"].values() for v in counts.values()):
            gaps.append(f"{addr}: clock count evidence missing")
        if not any(addr + ".i2c" in (block_text(combined, key) or "") for key in combined
                   if key.startswith("resources/pinctrl:")):
            gaps.append(f"{addr}: live pinctrl owner/state evidence missing")
        mode_lines = [line for line in (logs or "").splitlines()
                      if addr + ".i2c" in line and re.search(r'(?:transfer.*(?:fifo|se.dma)|'
                          r'(?:fifo|se.dma).*transfer)', line, re.I) and "fifo/se-dma mode" not in line]
        observation["transfer_mode_lines"] = mode_lines
        if not mode_lines:
            gaps.append(f"{addr}: active GENI transfer mode remains unverified")
    for item in ("icc", "opp_index", "dmaengine"):
        result["observations"][item] = block_text(combined, f"resources/{item}")
        if result["observations"][item] is None:
            gaps.append(f"debugfs {item} was inaccessible")
    result["classification"] = {
        "reference": "SOURCE_VERIFIED (host pins only)",
        "same_boot_identities": "DEVICE_VERIFIED (runs only, once captured and checked)",
        "raw_runtime_observation": "DEVICE_VERIFIED where successful raw records support it",
        "unresolved": "UNVERIFIED; each entry in gaps blocks its datum",
        "manual_checks": "INFERRED until coordinator reviews supporting raw evidence",
    }
    result["classification"] = {
        "reference": "SOURCE_VERIFIED (host pins only)",
        "same_boot_identity": "DEVICE_VERIFIED within the captured scope",
        "unresolved": "UNVERIFIED; each entry in gaps blocks its datum",
        "manual_checks": "INFERRED until the coordinator reviews raw evidence",
    }
    result["outcome"] = "STOP_UNVERIFIED" if gaps else "MANUAL_REVIEW_REQUIRED"
    write_json(args.output, result)
    print(f'{result["outcome"]} {args.output}')
    return 20 if gaps else 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("/home/bruce/kernel_build"))
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preflight", help="offline hash and STOP check; makes no ADB call")
    shell = sub.add_parser("shell", help="operator-run shell UID 2000 on the one connected Find X3")
    shell.add_argument("--output", type=Path, required=True)
    priv = sub.add_parser("privileged", help="operator-run separately approved read-only arm P")
    priv.add_argument("--shell", type=Path, required=True)
    priv.add_argument("--approval", type=Path, required=True)
    priv.add_argument("--output", type=Path, required=True)
    assess = sub.add_parser("review", help="offline cross-check of saved evidence")
    assess.add_argument("--shell", type=Path, required=True)
    assess.add_argument("--privileged", type=Path)
    assess.add_argument("--attestation", type=Path)
    assess.add_argument("--output", type=Path, required=True)
    return parser


def main():
    args = build_parser().parse_args()
    try:
        if args.action == "preflight":
            check_stop(args.repo)
            print(json.dumps(local_baseline(args.repo), indent=2))
            return 0
        if args.action == "review":
            return review(args)
        args.arm = {"shell": "S", "privileged": "P"}[args.action]
        return collect(args)
    except (Stop, OSError, ValueError, KeyError, struct.error) as err:
        print(f"STOP {err}", file=sys.stderr)
        return 20


if __name__ == "__main__":
    sys.exit(main())
