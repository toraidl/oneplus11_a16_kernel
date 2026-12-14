#!/usr/bin/env python3
"""Repack Find X3 boot image with universal SM8250 fixes:
- DTB: /soc/i2c@a8c000 clock-frequency=<400000>,
       /soc/qcom,mdss_mdp@ae00000 qcom,sde-qseed-sw-lib-rev="qseedv3lite",
       qcom,sde-qseed-scalar-version=<0x3000>, qcom,sde-highest-bank-bit=<0x00 0x03>
- Modules: usbpd.ko (rdo_h bounds), aw8697.ko r5 (RTP + touch_style refcount),
           msm_drm.ko (CSC dup-state + SCALER_V2 + qseed_hw_rev=0x3000 + VIG SOLO),
           videocc-sm8250.ko + msm-vidc.ko r12 (Iris2 Venus + Strict CFI fix).
"""
import hashlib
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

IN_BOOT = Path("out/sm8250-s2idle-baseline-20261213/boot-fx3-5.15-ksulkm-v3.3.2-20261214.img")
OUT_BOOT = Path("out/sm8250-s2idle-baseline-20261213/boot-fx3-5.15-ksulkm-v3.3.2-vidc-r12-aw8697-r5-usbpd-drm-qseed-i2c400k-20261214.img")

USBPD_KO = Path("kebab_device_analysis/boot-v60-fp-cam-vib-20261211/out/usbpd.ko")
AW_KO = Path("kebab_device_analysis/boot-v60-fp-cam-vib-20261211/out/aw8697.ko")
DRM_KO = Path("kebab_device_analysis/boot-v60-fp-cam-vib-20261211/out/msm_drm.ko")
VCC_KO = Path("fx3_device_analysis/bringup-20261207/cvp-impl/out/videocc-sm8250.ko")
VIDC_KO = Path("fx3_device_analysis/bringup-20261207/vidc-impl/out/msm-vidc.ko")

PAGE = 4096
TRAILER = b"TRAILER!!!"


def align(v: int, p: int = PAGE) -> int:
    return (v + p - 1) & ~(p - 1)


def patch_fx3_dtb(raw_dtb: bytes) -> bytes:
    dtc = shutil.which("dtc") or ".kernel-sources/e5d9-v8-kernel-out/scripts/dtc/dtc"
    fdtput = shutil.which("fdtput")
    in_p = Path("/tmp/fx3_in.dtb")
    out_p = Path("/tmp/fx3_out.dtb")
    in_p.write_bytes(raw_dtb)
    out_p.write_bytes(raw_dtb)

    if fdtput:
        subprocess.run([fdtput, "-t", "u", str(out_p), "/soc/i2c@a8c000", "clock-frequency", "400000"], check=True)
        subprocess.run([fdtput, "-t", "s", str(out_p), "/soc/qcom,mdss_mdp@ae00000", "qcom,sde-qseed-sw-lib-rev", "qseedv3lite"], check=True)
        subprocess.run([fdtput, "-t", "u", str(out_p), "/soc/qcom,mdss_mdp@ae00000", "qcom,sde-qseed-scalar-version", "0x3000"], check=True)
        subprocess.run([fdtput, "-t", "u", str(out_p), "/soc/qcom,mdss_mdp@ae00000", "qcom,sde-highest-bank-bit", "0", "3"], check=True)
    else:
        dts = subprocess.check_output([dtc, "-I", "dtb", "-O", "dts", str(in_p)], stderr=subprocess.DEVNULL, text=True)
        lines = dts.splitlines()
        out_lines = []
        in_a8c = False
        in_mdp = False
        added_a8c = False
        added_mdp = False
        for l in lines:
            if "i2c@a8c000 {" in l:
                in_a8c = True
            if "qcom,mdss_mdp@ae00000 {" in l:
                in_mdp = True
            if in_mdp and "qcom,sde-highest-bank-bit = <0x03>;" in l:
                l = l.replace("<0x03>", "<0x00 0x03>")
            out_lines.append(l)
            if in_a8c and 'compatible = "qcom,i2c-geni";' in l and not added_a8c:
                out_lines.append("\t\t\tclock-frequency = <0x61a80>;")
                added_a8c = True
                in_a8c = False
            if in_mdp and 'qcom,sde-qseed-type = "qseedv3lite";' in l and not added_mdp:
                out_lines.append('\t\t\tqcom,sde-qseed-sw-lib-rev = "qseedv3lite";')
                out_lines.append("\t\t\tqcom,sde-qseed-scalar-version = <0x3000>;")
                added_mdp = True
                in_mdp = False
        assert added_a8c and added_mdp, f"anchors failed: a8c={added_a8c} mdp={added_mdp}"
        dts_p = Path("/tmp/fx3_out.dts")
        dts_p.write_text("\n".join(out_lines) + "\n")
        subprocess.run([dtc, "-I", "dts", "-O", "dtb", "-o", str(out_p), str(dts_p)], stderr=subprocess.DEVNULL, check=True)

    # Verify diff cleanly
    dts_before = subprocess.check_output([dtc, "-I", "dtb", "-O", "dts", str(in_p)], stderr=subprocess.DEVNULL, text=True)
    dts_after = subprocess.check_output([dtc, "-I", "dtb", "-O", "dts", str(out_p)], stderr=subprocess.DEVNULL, text=True)
    Path("/tmp/fx3_before.dts").write_text(dts_before)
    Path("/tmp/fx3_after.dts").write_text(dts_after)
    diff = subprocess.run(["diff", "-u", "/tmp/fx3_before.dts", "/tmp/fx3_after.dts"], capture_output=True, text=True).stdout
    print("=== FX3 DTB DIFF ===")
    print(diff)
    assert "clock-frequency = <0x61a80>;" in dts_after
    assert 'qcom,sde-qseed-sw-lib-rev = "qseedv3lite";' in dts_after
    assert "qcom,sde-qseed-scalar-version = <0x3000>;" in dts_after
    assert "qcom,sde-highest-bank-bit = <0x00 0x03>;" in dts_after
    return out_p.read_bytes()


def main() -> None:
    blob = IN_BOOT.read_bytes()
    magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, psize, hver, osver = struct.unpack("<8s10I", blob[:48])
    assert magic == b"ANDROID!" and psize == 4096 and hver == 2
    rec_sz = struct.unpack("<I", blob[1632:1636])[0]
    dtb_sz = struct.unpack("<I", blob[1648:1652])[0]
    off_k = psize
    off_r = off_k + align(ksize, psize)
    off_s = off_r + align(rsize, psize)
    off_rec = off_s + align(ssize, psize)
    off_dtb = off_rec + align(rec_sz, psize)

    header = bytearray(blob[:psize])
    rd = blob[off_r:off_r + rsize]
    assert rd.endswith(b"#BOOTCONFIG\n")
    bc_size, bc_csum = struct.unpack("<II", rd[-20:-12])
    bc_raw = rd[-20 - bc_size:]
    assert sum(bc_raw[:bc_size]) == bc_csum

    new_dtb = patch_fx3_dtb(blob[off_dtb:off_dtb + dtb_sz])

    cpio = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(rd[:-20 - bc_size])
    entries = []
    pos = 0
    max_ino = 0
    sample_mod_fields = None
    while pos + 110 <= len(cpio):
        assert cpio[pos:pos + 6] == b"070701"
        fields = [int(cpio[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        max_ino = max(max_ino, fields[0])
        fsz, nsz = fields[6], fields[11]
        name = cpio[pos + 110:pos + 110 + nsz - 1]
        d0 = align(pos + 110 + nsz, 4)
        data = cpio[d0:d0 + fsz]
        pos = align(d0 + fsz, 4)
        if name == TRAILER:
            break
        if name == b"lib/modules/5.15/gpucc-sm8250.ko":
            sample_mod_fields = list(fields)
        entries.append([name, fields, data])

    assert sample_mod_fields is not None
    usbpd_bytes = USBPD_KO.read_bytes()
    aw_bytes = AW_KO.read_bytes()
    drm_bytes = DRM_KO.read_bytes()
    vcc_bytes = VCC_KO.read_bytes()
    vidc_bytes = VIDC_KO.read_bytes()

    assert hashlib.sha256(usbpd_bytes).hexdigest() == "14b96999f92dd81ba39069f18bf18fd0ed3ef4471d04566e833ba85f978b5cf8"
    assert hashlib.sha256(aw_bytes).hexdigest() == "fe41b3b4d38417731bb1d764b3968705bc5ddeedb5b906bc1b2c0f88e111c26f"
    assert hashlib.sha256(drm_bytes).hexdigest() == "2209d5f2160b658037a22afe4433b7fafbf6413e5130c1beca23bfe16e08d43d"
    assert hashlib.sha256(vcc_bytes).hexdigest() == "6afce704c906d49633db8100baafbcb091c78d387c2e05b650ae7770ac4d1fcc"
    assert hashlib.sha256(vidc_bytes).hexdigest() == "e3fa662f100417ab0b1b8e6cf710893d634f24eaf0a6a476950b3bd180dab095"

    existing = {n for n, _, _ in entries}
    assert b"lib/modules/5.15/videocc-sm8250.ko" not in existing
    assert b"lib/modules/5.15/msm-vidc.ko" not in existing

    repl = {
        b"lib/modules/5.15/usbpd.ko": usbpd_bytes,
        b"lib/modules/5.15/aw8697.ko": aw_bytes,
        b"lib/modules/5.15/msm_drm.ko": drm_bytes,
    }
    updated = set()
    for item in entries:
        name, fields, data = item
        if name in repl:
            item[2] = repl[name]
            updated.add(name.decode())
        elif name == b"lib/modules/5.15/modules.dep":
            text = data.decode()
            if not text.endswith("\n"):
                text += "\n"
            text += "videocc-sm8250.ko: clk-qcom.ko\n"
            text += "msm-vidc.ko: smem.ko qcom-scm.ko mdt_loader.ko llcc-qcom.ko clk-qcom.ko mem_buf_dev.ko\n"
            item[2] = text.encode()
            updated.add("modules.dep")
        elif name == b"lib/modules/5.15/modules.load":
            lines = data.decode().splitlines()
            idx = lines.index("gpucc-sm8250.ko")
            lines.insert(idx + 1, "videocc-sm8250.ko")
            lines.append("msm-vidc.ko")
            item[2] = ("\n".join(lines) + "\n").encode()
            updated.add("modules.load")
        elif name == b"lib/modules/5.15/modules.alias":
            text = data.decode()
            if not text.endswith("\n"):
                text += "\n"
            text += (
                "alias of:N*T*Cqcom,sm8250-videocc videocc_sm8250\n"
                "alias of:N*T*Cqcom,sm8250-videoccC* videocc_sm8250\n"
                "alias of:N*T*Cqcom,videocc-kona-v2 videocc_sm8250\n"
                "alias of:N*T*Cqcom,videocc-kona-v2C* videocc_sm8250\n"
                "alias of:N*T*Cqcom,msm-vidc msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidcC* msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,context-bank msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,context-bankC* msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,bus msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,busC* msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,mem-cdsp msm_vidc\n"
                "alias of:N*T*Cqcom,msm-vidc,mem-cdspC* msm_vidc\n"
            )
            item[2] = text.encode()
            updated.add("modules.alias")

    assert len(updated) == 6, updated

    for rel_name, ko_bytes in [
        (b"lib/modules/5.15/videocc-sm8250.ko", vcc_bytes),
        (b"lib/modules/5.15/msm-vidc.ko", vidc_bytes),
    ]:
        max_ino += 1
        f = list(sample_mod_fields)
        f[0] = max_ino
        f[6] = len(ko_bytes)
        entries.append([rel_name, f, ko_bytes])

    by_name = {n: d for n, _, d in entries}
    load_list = by_name[b"lib/modules/5.15/modules.load"].decode().splitlines()
    dep_map = {}
    for line in by_name[b"lib/modules/5.15/modules.dep"].decode().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            dep_map[k.strip()] = v.split()

    missing_cpio = [m for m in load_list if f"lib/modules/5.15/{m}".encode() not in by_name]
    missing_dep = [m for m in load_list if m not in dep_map]
    assert not missing_cpio, f"missing_cpio: {missing_cpio}"
    assert not missing_dep, f"missing_dep: {missing_dep}"

    load_pos = {m: i for i, m in enumerate(load_list)}
    for mod in ("videocc-sm8250.ko", "msm-vidc.ko"):
        for dep in dep_map[mod]:
            assert dep in load_pos and load_pos[dep] < load_pos[mod], f"{mod} dep {dep} order fail"

    def build_rec(name: bytes, fields: list[int], data: bytes) -> bytes:
        f = list(fields)
        f[6] = len(data)
        f[11] = len(name) + 1
        rec = b"070701" + "".join(f"{v:08x}" for v in f).encode() + name + b"\x00"
        rec += bytes(-len(rec) % 4) + data + bytes(-len(data) % 4)
        return rec

    tf = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(TRAILER) + 1, 0]
    new_cpio = b"".join(build_rec(n, f, d) for n, f, d in entries) + build_rec(TRAILER, tf, b"")
    new_gz = subprocess.run(["gzip", "-9", "-n", "-c"], input=new_cpio, stdout=subprocess.PIPE, check=True).stdout
    pad = bytes(-len(new_gz) % 4)
    new_rd = new_gz + pad + bc_raw
    assert len(new_rd) % 4 == 0

    struct.pack_into("<I", header, 16, len(new_rd))
    struct.pack_into("<I", header, 1648, len(new_dtb))
    segs = (blob[off_k:off_k + ksize], new_rd, blob[off_s:off_s + ssize], blob[off_rec:off_rec + rec_sz], new_dtb)
    packed = bytes(header) + b"".join(s + bytes(-len(s) % psize) for s in segs)
    assert len(packed) <= 100663296, f"exceeds 96 MiB: {len(packed)}"
    OUT_BOOT.write_bytes(packed)

    # Round-trip verify
    vblob = OUT_BOOT.read_bytes()
    vmagic, vksize, _, vrsize, _, _, _, _, vpsize, vhver, _ = struct.unpack("<8s10I", vblob[:48])
    voff_r = vpsize + align(vksize, vpsize)
    vrd = vblob[voff_r:voff_r + vrsize]
    assert vrd.endswith(b"#BOOTCONFIG\n") and len(vrd) % 4 == 0
    vbsz, vbcs = struct.unpack("<II", vrd[-20:-12])
    assert vbsz == bc_size and vbcs == bc_csum and sum(vrd[-20 - vbsz:-20]) == vbcs
    assert zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(vrd[:-20 - vbsz]) == new_cpio
    print(f"FX3 GATE PASS: load_list={len(load_list)} dep_map={len(dep_map)} cpio_entries={len(entries)}")
    print(f"FX3 PACKED OK: {OUT_BOOT}")
    print(f"  size={len(packed)} B ({len(packed)/1048576:.2f} MiB) dtb={dtb_sz}->{len(new_dtb)} B bc={vbsz+20} B")
    print(f"  sha256={hashlib.sha256(packed).hexdigest()}")


if __name__ == "__main__":
    main()
