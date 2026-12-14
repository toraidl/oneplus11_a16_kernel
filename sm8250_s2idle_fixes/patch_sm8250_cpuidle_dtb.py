#!/usr/bin/env python3
"""
Patch SM8250 (Kona) 5.15 boot.img DTB with standard Linux 5.15 PSCI cpuidle
and hierarchical domain-idle-states (CPU_PD0..7 -> CLUSTER_PD -> APSS_OFF),
matching Qualcomm kona.dtsi for CONFIG_ARM_PSCI_CPUIDLE + CONFIG_ARM_PSCI_CPUIDLE_DOMAIN.

Preserves kernel, ramdisk, cmdline, #BOOTCONFIG, and all existing DTB phandles
and __symbols__ untouched.
"""

import argparse
import hashlib
import os
import re
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
DTC = ROOT / ".kernel-sources/e5d9-v8-kernel-out/scripts/dtc/dtc"
MAX_BOOT_BYTES = 96 * 1024 * 1024


def align(x: int, p: int) -> int:
    return ((x + p - 1) // p) * p


def extract_boot_v2(img_path: Path):
    data = img_path.read_bytes()
    hdr = bytearray(data[:4096])
    magic, ksize, kaddr, rsize, raddr, ssize, saddr, taddr, psize, hver, osver = struct.unpack(
        "<8s10I", hdr[:48]
    )
    assert magic == b"ANDROID!", f"Bad magic: {magic}"
    assert hver == 2, f"Expected boot header v2, got {hver}"
    rdtbo_size = struct.unpack("<I", hdr[1632:1636])[0]
    dtb_size, dtb_addr = struct.unpack("<IQ", hdr[1648:1660])

    off = psize
    kernel = data[off : off + ksize]
    off += align(ksize, psize)
    ramdisk = data[off : off + rsize]
    off += align(rsize, psize)
    second = data[off : off + ssize]
    off += align(ssize, psize)
    rdtbo = data[off : off + rdtbo_size]
    off += align(rdtbo_size, psize)
    dtb = data[off : off + dtb_size]
    assert dtb[:4] == b"\xd0\x0d\xfe\xed", f"Bad DTB magic: {dtb[:4].hex()}"
    tail_off = off + align(dtb_size, psize)
    tail = data[tail_off:]  # AVB / trailing padding if any
    return {
        "hdr": hdr,
        "psize": psize,
        "kernel": kernel,
        "ramdisk": ramdisk,
        "second": second,
        "rdtbo": rdtbo,
        "dtb": dtb,
        "dtb_addr": dtb_addr,
        "tail": tail,
        "orig_size": len(data),
    }


def repack_boot_v2(parts: dict, new_dtb: bytes, out_path: Path):
    psize = parts["psize"]
    hdr = bytearray(parts["hdr"])
    struct.pack_into("<I", hdr, 1648, len(new_dtb))

    # Recompute Android boot v2 SHA1 id field (offset 576..608, 32 bytes)
    # Standard mkbootimg SHA1 over kernel, ramdisk, second, recovery_dtbo, dtb + sizes
    h = hashlib.sha1()
    for blob in (parts["kernel"], parts["ramdisk"], parts["second"], parts["rdtbo"], new_dtb):
        h.update(blob)
        h.update(struct.pack("<I", len(blob)))
    digest = h.digest()
    hdr[576 : 576 + 32] = digest + b"\x00" * (32 - len(digest))

    def pad(b: bytes) -> bytes:
        rem = len(b) % psize
        return b if rem == 0 else b + b"\x00" * (psize - rem)

    out = bytearray()
    out += pad(bytes(hdr))
    out += pad(parts["kernel"])
    out += pad(parts["ramdisk"])
    if parts["second"]:
        out += pad(parts["second"])
    if parts["rdtbo"]:
        out += pad(parts["rdtbo"])
    out += pad(new_dtb)

    assert len(out) <= MAX_BOOT_BYTES, f"Boot image too large: {len(out)} > {MAX_BOOT_BYTES}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(out))
    return len(out), hashlib.sha256(out).hexdigest()


def patch_dts(dts: str, apss_off_param: int = 0x4100C244) -> str:
    if "arm,idle-state" in dts or "cpu-idle-states" in dts:
        raise RuntimeError("DTS already contains arm,idle-state / cpu-idle-states")

    phs = [int(x, 16) for x in re.findall(r"phandle = <0x([0-9a-fA-F]+)>;", dts)]
    base = ((max(phs) + 0x100) // 0x100) * 0x100
    ph_silver = base + 0x01
    ph_gold = base + 0x02
    ph_apss = base + 0x03
    ph_cluster_pd = base + 0x18
    ph_cpu_pd = [base + 0x10 + i for i in range(8)]

    # 1. Inject cpu-idle-states + power-domains + power-domain-names into cpu@0..cpu@700
    cpu_regs = ["cpu@0", "cpu@100", "cpu@200", "cpu@300", "cpu@400", "cpu@500", "cpu@600", "cpu@700"]
    for idx, cname in enumerate(cpu_regs):
        idle_ph = ph_silver if idx < 4 else ph_gold
        pat = re.compile(
            rf'(\t\t{re.escape(cname)} \{{\n(?:[^\n]*\n)*?\t\t\tenable-method = "psci";\n)'
        )
        m = pat.search(dts)
        if not m:
            raise RuntimeError(f"Could not find {cname} with enable-method = psci")
        inject = (
            f'\t\t\tcpu-idle-states = <0x{idle_ph:x}>;\n'
            f'\t\t\tpower-domains = <0x{ph_cpu_pd[idx]:x}>;\n'
            f'\t\t\tpower-domain-names = "psci";\n'
        )
        dts = dts[: m.end()] + inject + dts[m.end() :]

    # 2. Expand /psci node with cpu-pd0..7 + cluster-pd, and add /idle-states right before /psci
    psci_pat = re.compile(
        r'(\tpsci \{\n\t\tcompatible = "arm,psci-1\.0";\n\t\tmethod = "smc";\n)(\t\};)'
    )
    m = psci_pat.search(dts)
    if not m:
        raise RuntimeError("Could not find /psci node")

    idle_states_block = f"""\tidle-states {{
\t\tentry-method = "psci";

\t\tsilver-c4 {{
\t\t\tcompatible = "arm,idle-state";
\t\t\tidle-state-name = "rail-pc";
\t\t\tentry-latency-us = <360>;
\t\t\texit-latency-us = <531>;
\t\t\tmin-residency-us = <3934>;
\t\t\tarm,psci-suspend-param = <0x40000004>;
\t\t\tlocal-timer-stop;
\t\t\tphandle = <0x{ph_silver:x}>;
\t\t}};

\t\tgold-c4 {{
\t\t\tcompatible = "arm,idle-state";
\t\t\tidle-state-name = "rail-pc";
\t\t\tentry-latency-us = <702>;
\t\t\texit-latency-us = <1061>;
\t\t\tmin-residency-us = <4488>;
\t\t\tarm,psci-suspend-param = <0x40000004>;
\t\t\tlocal-timer-stop;
\t\t\tphandle = <0x{ph_gold:x}>;
\t\t}};

\t\tcluster-e3 {{
\t\t\tcompatible = "domain-idle-state";
\t\t\tidle-state-name = "llcc-off";
\t\t\tentry-latency-us = <3263>;
\t\t\texit-latency-us = <6562>;
\t\t\tmin-residency-us = <9987>;
\t\t\tarm,psci-suspend-param = <0x{apss_off_param:x}>;
\t\t\tphandle = <0x{ph_apss:x}>;
\t\t}};
\t}};

"""

    pd_children = []
    for i in range(8):
        pd_children.append(
            f"""\n\t\tcpu-pd{i} {{
\t\t\t#power-domain-cells = <0x00>;
\t\t\tpower-domains = <0x{ph_cluster_pd:x}>;
\t\t\tphandle = <0x{ph_cpu_pd[i]:x}>;
\t\t}};"""
        )
    pd_children.append(
        f"""\n\t\tcluster-pd {{
\t\t\t#power-domain-cells = <0x00>;
\t\t\tdomain-idle-states = <0x{ph_apss:x}>;
\t\t\tphandle = <0x{ph_cluster_pd:x}>;
\t\t}};"""
    )

    replacement = idle_states_block + m.group(1) + "".join(pd_children) + "\n" + m.group(2)
    dts = dts[: m.start()] + replacement + dts[m.end() :]

    return dts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-boot", required=True)
    ap.add_argument("--out-boot", required=True)
    ap.add_argument("--apss-param", default="0x4100c244")
    args = ap.parse_args()

    in_boot = Path(args.in_boot)
    out_boot = Path(args.out_boot)
    apss_param = int(args.apss_param, 0)

    parts = extract_boot_v2(in_boot)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        orig_dtb = td / "orig.dtb"
        orig_dts = td / "orig.dts"
        new_dts = td / "new.dts"
        new_dtb = td / "new.dtb"
        rt_dts = td / "rt.dts"

        orig_dtb.write_bytes(parts["dtb"])
        subprocess.check_call([str(DTC), "-I", "dtb", "-O", "dts", "-o", str(orig_dts), str(orig_dtb)],
                              stderr=subprocess.DEVNULL)
        dts_text = orig_dts.read_text()
        patched_text = patch_dts(dts_text, apss_off_param=apss_param)
        new_dts.write_text(patched_text)

        subprocess.check_call([str(DTC), "-I", "dts", "-O", "dtb", "-o", str(new_dtb), str(new_dts)],
                              stderr=subprocess.DEVNULL)
        subprocess.check_call([str(DTC), "-I", "dtb", "-O", "dts", "-o", str(rt_dts), str(new_dtb)],
                              stderr=subprocess.DEVNULL)

        rt = rt_dts.read_text()
        assert rt.count("cpu-idle-states =") == 8, "Expected 8 cpu-idle-states"
        assert rt.count('power-domain-names = "psci";') == 8, "Expected 8 psci power-domain-names"
        assert "silver-c4 {" in rt and "gold-c4 {" in rt and "cluster-e3 {" in rt
        assert "cluster-pd {" in rt and "cpu-pd7 {" in rt
        assert "__symbols__ {" in rt, "__symbols__ lost!"

        new_dtb_bytes = new_dtb.read_bytes()
        out_len, out_sha = repack_boot_v2(parts, new_dtb_bytes, out_boot)
        print(f"OK: {out_boot}")
        print(f"  orig_dtb={len(parts['dtb'])} B -> new_dtb={len(new_dtb_bytes)} B (+{len(new_dtb_bytes)-len(parts['dtb'])} B)")
        print(f"  orig_boot={parts['orig_size']} B -> new_boot={out_len} B")
        print(f"  apss_off_param=0x{apss_param:08x}")
        print(f"  sha256={out_sha}")


if __name__ == "__main__":
    main()
