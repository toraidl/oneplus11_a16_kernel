#!/usr/bin/env python3
"""Pack E5D9 combined audio+display v2.8 without rebuilding the Image.

Base: v2.7 package; three marker-only module replacements and a standalone
      kretprobe observer are staged into the v2.7 ramdisk. The observer is
      first in modules.load so generic bind markers are armed before q6_dlkm
      or any other audio module can create/bind the target device. Everything
      else (Image, DTB, bootconfig, /init and unrelated members) stays byte-
      identical to v2.7.

The v2.5 source change is the NEON-RC/SOL-RX2 CFI fix (Rank-1 only):
split the native 5.15 APR bus binding into companion TU
work/source/dsp/q6-apr-bus.c including ONLY <linux/soc/qcom/apr.h>;
probe/remove as int(*)(struct apr_device *), callback as
int(*)(struct apr_device *, struct apr_resp_pkt *); real
apr_driver_register/unregister and apr_send_pkt; remove shadow structs +
__asm__ aliases; forward decoded fields to internal non-indirect helpers.
No Rank-2 unlock change, no other behavior change.

usage: pack-combined.py [--build | --verify]
"""
import gzip
import hashlib
import json
import re
import runpy
import struct
import subprocess
import sys
from graphlib import TopologicalSorter
from pathlib import Path

HERE = Path(__file__).resolve().parent
V8 = HERE.parent
R = V8.parent
WORK = HERE / "work"
KO = HERE / "ko"
IMAGE = HERE / "boot.img"
PINNED_KDIR = Path("/tmp/e5d9-v8-kernel-out")
VMLINUX_SHA = "e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
E5D9_IMG = R / "review-e5d9-display-apriv-bracket-20261203/E5D9-kona-display-apriv-bracket.img"
E5D9_SHA = "1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e"
E5D9_DTB_SHA = "75cf7557c5bb300086b89aeb8c6ba3bd5acc67308302eaad2a93cd9fd812979c"
V26_IMAGE = HERE.parent / "slice-combined-v2.6" / "boot.img"
V26_SHA = "6ce2d22d3e692c3c63c5efddcac7761d8841c245ff17bccf6f044d3a5d3a51a8"
V26_DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
V27_IMAGE = HERE.parent / "slice-combined-v2.7" / "boot.img"
V27_SHA = "df17aa57ec7811423a19ad50a72f783f70d9e0b8ae352269bac53b6542ea10c8"
V23_IMAGE = HERE.parent / "slice-combined-v2.3" / "boot.img"
V23_SHA = "7915b85d92f97416f1f636613dbe62102b769851217dfb6ca9d5b7999c540af6"
V23_DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
Q6_KO = "q6_dlkm.ko"
Q6_MEMBER = b"lib/modules/5.15/q6_dlkm.ko"
OBSERVER_KO = "fx3e5d8_observer.ko"
OBSERVER_MEMBER = b"lib/modules/5.15/fx3e5d8_observer.ko"
MARKED_MODULES = ("q6_dlkm.ko", "wcd_core_dlkm.ko", "pinctrl_lpi_dlkm.ko")
BOOTCONFIG = R / "review-e5d0-kgsl-full-20261203/work/bootconfig"
EXPECT_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
PROVIDERS = ("mhi.ko", "boot_mode.ko", "touchpanel_common_driver.ko")
OLD_ARG, NEW_ARG = b"log_buf_len=16M", b"log_buf_len=1M"
DISPLAY_HELPER = WORK / "fx3-drm-test-e5d9-display"
HELPER_SOURCE = HERE / "src" / "fx3-drm-test-v2.2.c"
HELPER_OUT = WORK / "fx3-drm-test"
BOOTCONFIG_TEXT = WORK / "bootconfig.txt"
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"

v5 = runpy.run_path(str(R / "review-e5d9-audio-integration-v5-20261203/pack.py"))
BUILD, GATE = v5["BUILD"], v5["GATE"]
SERVICES_V2 = ((3, "q6core"), (4, "q6afe"), (7, "q6asm"), (8, "q6adm"),
               (9, "q6mvm"), (10, "q6cvs"), (11, "q6cvp"), (12, "q6usm"),
               (13, "q6lsm"))
DONOR_APR_BODY_V2 = """\t\t\t\tqcom,apr_tal_rpmsg {
\t\t\t\t\t#size-cells = <0x00>;
\t\t\t\t\t#address-cells = <0x01>;
\t\t\t\t\tqcom,apr-domain = <0x04>;
\t\t\t\t\tcompatible = "qcom,apr-v2";
\t\t\t\t\tqcom,glink-channels = "apr_audio_svc";
\t\t\t\t\tqcom,intents = <0x200 0x14>;

\t\t\t\t\tapr-service@3 { reg = <0x03>; compatible = "qcom,q6core"; };
\t\t\t\t\tapr-service@4 { reg = <0x04>; compatible = "qcom,q6afe"; };
\t\t\t\t\tapr-service@7 { reg = <0x07>; compatible = "qcom,q6asm"; };
\t\t\t\t\tapr-service@8 { reg = <0x08>; compatible = "qcom,q6adm"; };
\t\t\t\t\tapr-service@9 { reg = <0x09>; compatible = "qcom,q6mvm"; };
\t\t\t\t\tapr-service@a { reg = <0x0a>; compatible = "qcom,q6cvs"; };
\t\t\t\t\tapr-service@b { reg = <0x0b>; compatible = "qcom,q6cvp"; };
\t\t\t\t\tapr-service@c { reg = <0x0c>; compatible = "qcom,q6usm"; };
\t\t\t\t\tapr-service@d { reg = <0x0d>; compatible = "qcom,q6lsm"; };
\t\t\t\t};
"""

def validate_dt_v2(work, original, donor_dtb, new_blob):
    """Verify the APR service extension while retaining v5 PAS and display invariants."""
    fdt = v5["FDT"]
    parse = fdt["parse"]
    before, _ = parse(original)
    after, _ = parse(new_blob)
    lp = v5["LPASS"]
    apr = v5["APR"]
    edge = v5["EDGE"]
    allowed = {lp, apr, edge} | {f"{apr}/apr-service@{n:x}" for n, _ in SERVICES_V2}
    for path, props in before.items():
        if path not in allowed:
            assert after.get(path) == props, f"raw non-delta node changed: {path}"
    for path in after:
        if path not in allowed:
            assert path in before, f"raw unexpected node: {path}"
    assert after[edge].get("label") == b"lpass\0"
    assert after[apr].get("compatible") == b"qcom,apr-v2\0"
    assert after[apr].get("qcom,apr-domain") == v5["u32"](4)
    assert after[apr].get("qcom,glink-channels") == b"apr_audio_svc\0"
    for sid, name in SERVICES_V2:
        node = f"{apr}/apr-service@{sid:x}"
        assert after.get(node) == {"compatible": f"qcom,{name}\0".encode(),
                                   "reg": v5["u32"](sid)}, f"raw APR node wrong: {node}"
    assert after[lp].get("compatible") == b"qcom,kona-adsp-pas\0"
    assert after[lp].get("qcom,pas-id") == v5["u32"](1)
    assert after[lp].get("qcom,firmware-name") == b"adsp\0"
    assert after[lp].get("qcom,smem-state-names") == b"stop\0"
    assert v5["u32"](0x93) in after[lp].get("interrupts-extended", b"")
    assert after["/soc/qcom,mdss_mdp@ae00000"]["qcom,sde-ubwc-version"] == v5["u32"](0x40000000)
    for path, props in after.items():
        if "gpr" in path.split("/")[-1].lower() or b"qcom,gpr\0" in props.get("compatible", b""):
            raise ValueError(f"raw tree carries unexpected GPR node: {path}")
    dtbo = v5["DTBO"]
    dtbo_sha = v5["DTBO_SHA"]
    if BUILD["digest"](dtbo.read_bytes()) != dtbo_sha:
        raise ValueError("stock DTBO entry-0 SHA mismatch")
    (work / "base.dtb").write_bytes(original)
    (work / "candidate.dtb").write_bytes(new_blob)
    eff_nodes = []
    for tag in ("base", "candidate"):
        src = work / f"{tag}.dtb"
        merged = work / f"{tag}-effective.dtb"
        v5["_fdtoverlay"]("-i", str(src), "-o", str(merged), str(dtbo))
        nodes, _ = parse(merged.read_bytes())
        eff_nodes.append(nodes)
    base_eff, cand_eff = eff_nodes
    for path, props in base_eff.items():
        if path not in allowed:
            assert cand_eff.get(path) == props, f"effective non-delta node changed: {path}"
    for sid, name in SERVICES_V2:
        node = f"{apr}/apr-service@{sid:x}"
        assert cand_eff.get(node) == {"compatible": f"qcom,{name}\0".encode(),
                                      "reg": v5["u32"](sid)}, f"effective APR node wrong: {node}"
    assert cand_eff[v5["CARD"]].get("qcom,model") == b"kona-mtp-snd-card\0"
    assert cand_eff["/soc/qcom,mdss_mdp@ae00000"]["qcom,sde-ubwc-version"] == v5["u32"](0x40000000)
    print("DT V2 PASS: raw + overlay, 9 APR services, UBWC 0x40000000, display nodes unchanged")
    return new_blob

v5["stage_dtb"].__globals__["DONOR_APR_BODY"] = DONOR_APR_BODY_V2
v5["stage_dtb"].__globals__["validate_dt"] = validate_dt_v2
modkey, digest, split_footer = v5["mod_key"], BUILD["digest"], v5["split_footer"]
v5["validate_dt"].__globals__["WORK"] = WORK
V5_ADD22 = tuple(n for n in v5["ADD22"] if n != "q6core.ko")


def sha_of(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def modinfo(field, path):
    return subprocess.check_output(["modinfo", "-F", field, str(path)], text=True).strip()


def load_inputs():
    boot = BUILD["checked"](E5D9_IMG, E5D9_SHA)
    base = BUILD["unpack"](boot)
    assert digest(base["kernel"]) == KERNEL_SHA, "E5D9 Image drift"
    assert digest(base["dtb"]) == E5D9_DTB_SHA, "E5D9 DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    members = BUILD["blob_map"](archive)
    ref_path = R / "review-e5d9-audio-integration-v5-20261203/E5D9-kona-audio-integration.img"
    ref_sha = next(l.split()[0] for l in (ref_path.parent / "SHA256SUMS").read_text().splitlines()
                   if l.split()[-1] == ref_path.name)
    ref = BUILD["unpack"](BUILD["checked"](ref_path, ref_sha))
    ref_archive, _ = split_footer(ref["ramdisk"])
    ref_members = BUILD["blob_map"](ref_archive)
    donor = BUILD["unpack"](BUILD["checked"](v5["E5D1_IMG"], v5["E5D1_SHA"]))
    return dict(boot=boot, base=base, archive=archive, footer=footer, members=members,
                ref_members=ref_members, donor_dtb=donor["dtb"])


def audio_names():
    return sorted(p.name for p in KO.glob("*.ko") if p.name not in PROVIDERS)


def stage_modules(ctx):
    """Return (ordered_new, direct, paths, metadata, aliases) for the 54 added modules."""
    members = ctx["members"]
    present = [n for n in members[modkey("modules.load")].decode().splitlines()
               if n != "q6core.ko"]
    v8 = audio_names()
    assert len(v8) == 30 and OBSERVER_KO in v8, v8
    new = list(V5_ADD22) + v8 + list(PROVIDERS)
    tmp = WORK / "elf"
    tmp.mkdir(parents=True, exist_ok=True)
    paths = {}
    for n in V5_ADD22:
        paths[n] = tmp / n
        paths[n].write_bytes(ctx["ref_members"][modkey(n)])
    for n in v8 + list(PROVIDERS):
        paths[n] = KO / n
    for n in present:
        paths[n] = tmp / n
        paths[n].write_bytes(members[modkey(n)])
    names = present + new
    exports, owners, meta = {}, {}, {}
    for n in names:
        meta[n] = GATE["modinfo"](paths[n].read_bytes())
        exports[n], _ = GATE["symbols"](paths[n])
        for s in exports[n]:
            owners.setdefault(s, []).append(n)
    coll = {s: c for s, c in owners.items() if len(c) > 1}
    assert not coll, coll
    canon = {GATE["canon"](n.removesuffix(".ko")): n for n in names}
    direct = {}
    for n in new:
        d = set()
        for dep in filter(None, meta[n].get("depends", [""])[0].split(",")):
            t = canon.get(GATE["canon"](dep))
            assert t, f"{n}: no provider for modinfo depends {dep}"
            d.add(t)
        for s in v5["_undef"](paths[n]):
            o = owners.get(s, [])
            if len(o) == 1 and o[0] != n:
                d.add(o[0])
        direct[n] = d
    graph = TopologicalSorter({n: sorted(d - set(present) - set(V5_ADD22))
                               for n, d in direct.items() if n not in V5_ADD22})
    graph.prepare()
    ordered = list(V5_ADD22)
    while graph.is_active():
        for n in sorted(graph.get_ready(), key=lambda x: (x not in PROVIDERS, new.index(x))):
            ordered.append(n)
            graph.done(n)
    seen = set(present)
    for n in ordered:
        assert direct[n] <= seen, (n, direct[n] - seen)
        seen.add(n)
    assert len(ordered) == len(new) == 54
    return present, ordered, direct, paths, meta


def rewrite_header(header, new_size_fields):
    hdr = bytearray(header)
    for off, val in new_size_fields.items():
        struct.pack_into("<I", hdr, off, val)
    done = 0
    for lo, hi in ((64, 576), (608, 1632)):
        field = bytes(hdr[lo:hi])
        if OLD_ARG in field:
            assert field.count(OLD_ARG) == 1 and not done
            body = field.rstrip(b"\0")
            assert (body + b" ").count(OLD_ARG + b" ") == 1, "log_buf_len token not whole"
            body = body.replace(OLD_ARG, NEW_ARG)
            hdr[lo:hi] = body + bytes(hi - lo - len(body))
            done += 1
    assert done == 1, "log_buf_len=16M not found exactly once"
    return bytes(hdr)


def cmdline_tokens(image):
    out = []
    for lo, hi in ((64, 576), (608, 1632)):
        out += bytes(image[lo:hi]).rstrip(b"\0").split()
    return out


def build():
    WORK.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
    v27_image = BUILD["checked"](V27_IMAGE, V27_SHA)
    base = BUILD["unpack"](v27_image)
    assert digest(base["kernel"]) == KERNEL_SHA, "v2.7 Image drift"
    assert hashlib.sha256(base["dtb"]).hexdigest() == V26_DTB_SHA, "v2.7 DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    members = BUILD["blob_map"](archive)
    old_load = members[modkey("modules.load")].decode().splitlines()
    assert len(old_load) == 124 and OBSERVER_KO not in old_load
    load_text = "\n".join([OBSERVER_KO] + old_load) + "\n"
    dep_text = members[modkey("modules.dep")].decode() + f"{OBSERVER_KO}:\n"
    stage = WORK / "lists"
    stage.mkdir(exist_ok=True)
    for name, text in (("modules.load", load_text), ("modules.dep", dep_text)):
        (stage / name).write_text(text)
    mods = BUILD["MODDIR"]
    replacements = {mods + n: str(KO / n) for n in MARKED_MODULES}
    replacements.update({mods + n: str(stage / n) for n in ("modules.load", "modules.dep")})
    spec = {"replace": replacements,
            "add": {mods + OBSERVER_KO: str(KO / OBSERVER_KO)},
            "add_template": mods + "smem.ko"}
    (WORK / "spec.json").write_text(json.dumps(spec, indent=2))
    (WORK / "base-v27.cpio.gz").write_bytes(archive)
    out_cpio = WORK / "combined.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base-v27.cpio.gz"),
                           str(out_cpio), str(WORK / "spec.json")], HERE / "logs" / "ramdisk.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    (WORK / "combined-naked.cpio.gz").write_bytes(raw)
    ramdisk = WORK / "combined-initrd.gz"
    ramdisk.write_bytes(raw + footer)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk.read_bytes(), "dtb": base["dtb"]}
    header = bytearray(v27_image[:4096])
    struct.pack_into("<I", header, 16, len(sections["ramdisk"]))
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} from v2.7, {len(image)} B sha256 {digest(image)}")


def run_gate(target, log):
    assert sha_of(PINNED_KDIR / "vmlinux") == VMLINUX_SHA, "pinned vmlinux drift"
    r = subprocess.run(["python3", str(v5["TOOLS"] / "offline-gate.py"), str(PINNED_KDIR / "vmlinux"),
                        str(PINNED_KDIR / "modules.builtin"), str(target)], capture_output=True, text=True)
    Path(log).write_text(r.stdout + r.stderr)
    return r.returncode, r.stdout + r.stderr


def verify():
    ctx = load_inputs()
    base = ctx["base"]
    checks = []
    ok = lambda s: (checks.append(s + ": PASS"), print(checks[-1]))
    image = IMAGE.read_bytes()
    v26_image = BUILD["checked"](V26_IMAGE, V26_SHA)
    v26_sec = BUILD["unpack"](v26_image)
    v27_image = BUILD["checked"](V27_IMAGE, V27_SHA)
    v27_sec = BUILD["unpack"](v27_image)
    assert digest(v26_sec["kernel"]) == KERNEL_SHA, "v2.6 Image drift"
    assert digest(v26_sec["dtb"]) == V26_DTB_SHA, "v2.6 DTB drift"
    want = (HERE / "boot.img.sha256").read_text().split()[0]
    assert digest(image) == want, "boot.img != boot.img.sha256"
    ok(f"boot.img sha256 {want} size {len(image)}")
    assert len(image) <= 96 * 1024 * 1024 - 65536, "image exceeds boot partition minus AVB footer"
    ok(f"fits 96 MiB boot partition (headroom {96*1024*1024 - len(image)} B)")
    assert image[:8] == b"ANDROID!" and struct.unpack_from("<I", image, 36)[0] == 4096
    sec = BUILD["unpack"](image)
    assert sec["kernel"] == base["kernel"] == v26_sec["kernel"] == v27_sec["kernel"]
    assert digest(sec["kernel"]) == KERNEL_SHA
    (HERE / "Image-identity.txt").write_text(
        "E5D9 pinned Image SHA-256: " + KERNEL_SHA + "\n"
        "v2.6 boot.img SHA-256: " + digest(v26_image) + "\n"
        "v2.6 Image SHA-256: " + digest(v26_sec["kernel"]) + "\n"
        "v2.7 boot.img SHA-256: " + digest(v27_image) + "\n"
        "v2.8 boot.img SHA-256: " + digest(image) + "\n"
        "v2.7 Image SHA-256: " + digest(v27_sec["kernel"]) + "\n"
        "v2.8 Image SHA-256: " + digest(sec["kernel"]) + "\n"
        "v2.6/v2.7/v2.8 kernel sections byte-identical to E5D9 base (94c4cc16); "
        "Image not rebuilt\n")
    ok("kernel Image byte-identical to v2.6/v2.7 and pinned E5D9 (94c4cc16); Image not rebuilt")
    for n, off, blob in (("kernel", 8, sec["kernel"]), ("ramdisk", 16, sec["ramdisk"]), ("dtb", 1648, sec["dtb"])):
        assert struct.unpack_from("<I", image, off)[0] == len(blob), n
    off = 4096
    for blob in (sec["kernel"], sec["ramdisk"], sec["dtb"]):
        end = off + len(blob)
        nxt = -(-end // 4096) * 4096
        assert image[off:end] == blob and not any(image[end:nxt])
        off = nxt
    assert off == len(image)
    ok("header sizes, section extents, zero padding exact")
    # Header delta vs v2.6: ONLY the ramdisk size field may differ.
    diff = {i for i in range(4096) if v26_image[i] != image[i]}
    assert diff <= set(range(16, 20)), diff
    assert image[8:12] == v26_image[8:12] and image[1648:1652] == v26_image[1648:1652]
    assert cmdline_tokens(image) == cmdline_tokens(v26_image)
    diff27 = {i for i in range(4096) if v27_image[i] != image[i]}
    assert diff27 <= set(range(16, 20)), diff27
    assert cmdline_tokens(image) == cmdline_tokens(v27_image)
    ok("header: vs v2.6 only the ramdisk size field differs "
       f"({struct.unpack_from('<I', v26_image, 16)[0]} -> {len(sec['ramdisk'])} B); cmdline identical")
    # DTB
    assert sec["dtb"] == v27_sec["dtb"] == v26_sec["dtb"]
    nodes, _ = v5["FDT"]["parse"](sec["dtb"])
    assert nodes["/soc/qcom,mdss_mdp@ae00000"]["qcom,sde-ubwc-version"] == struct.pack(">I", 0x40000000)
    ok(f"DTB == v2.6 == v2.7 {digest(sec['dtb'])}; byte-identical, UBWC 0x40000000")
    # Ramdisk
    arch, footer = split_footer(sec["ramdisk"])
    arch26, footer26 = split_footer(v26_sec["ramdisk"])
    arch27, footer27 = split_footer(v27_sec["ramdisk"])
    assert footer == footer26, "bootconfig trailer differs from v2.6"
    assert footer == footer27, "bootconfig trailer differs from v2.7"
    readback = WORK / "verify-ramdisk.img"
    readback.write_bytes(sec["ramdisk"])
    cfg_out = subprocess.check_output([str(BOOTCONFIG), "-l", str(readback)], text=True)
    v26_readback = WORK / "verify-v26-ramdisk.img"
    v26_readback.write_bytes(v26_sec["ramdisk"])
    v26_cfg_out = subprocess.check_output([str(BOOTCONFIG), "-l", str(v26_readback)], text=True)
    assert cfg_out == v26_cfg_out, "v2.7 bootconfig differs from v2.6"
    for line in ("kernel.firmware_class.path = \"/vendor/firmware,/vendor/firmware_mnt/image\"",
                 "kernel.log_buf_len = \"4M\"", "kernel.audit = \"0\""):
        assert line in cfg_out, f"packed bootconfig missing {line}: {cfg_out}"
    ok("bootconfig readback exactly matches v2.6: vendor-first firmware path, log_buf_len=4M, audit=0")
    cpio_editor = runpy.run_path(str(EDIT_INITRAMFS))
    old_recs = {n: (tuple(f), d, rec) for n, f, d, rec in cpio_editor["entries"](gzip.decompress(arch26))}
    old27_recs = {n: (tuple(f), d, rec) for n, f, d, rec in cpio_editor["entries"](gzip.decompress(arch27))}
    new_recs = {n: (tuple(f), d, rec) for n, f, d, rec in cpio_editor["entries"](gzip.decompress(arch))}
    init_member = b"init"
    assert set(new_recs) - set(old27_recs) == {OBSERVER_MEMBER}, "unexpected added CPIO members"
    assert set(old27_recs) - set(new_recs) == set(), "unexpected removed CPIO members"
    changed_members = {n for n in set(old27_recs) | set(new_recs)
                       if n not in old27_recs or n not in new_recs or
                       old27_recs[n][:2] != new_recs[n][:2]}
    expected_members = {modkey("modules.load"), modkey("modules.dep"), Q6_MEMBER,
                        modkey("wcd_core_dlkm.ko"), modkey("pinctrl_lpi_dlkm.ko"),
                        OBSERVER_MEMBER}
    assert changed_members == expected_members, f"unexpected v2.7 ramdisk delta: {changed_members}"
    assert {n: v[2] for n, v in old27_recs.items() if n not in changed_members} == \
           {n: v[2] for n, v in new_recs.items() if n not in changed_members}, "unrelated CPIO record changed"
    init_new = new_recs[init_member][1]
    assert init_new == (WORK / "init-v27").read_bytes(), "packed /init != work/init-v27"
    assert init_new == old27_recs[init_member][1], "v2.8 unexpectedly changed /init"
    assert init_new[18:20] == b"\xb7\x00", "packed /init is not AArch64"
    assert b"FX3CKP01" in init_new and b"FX3HBT01" in init_new
    assert (new_recs[init_member][0][1] & 0o7777) == (old27_recs[init_member][0][1] & 0o7777) == 0o750
    delta_lines = []
    for name in sorted(changed_members):
        old = old27_recs.get(name)
        new = new_recs.get(name)
        old_hash = hashlib.sha256(old[1]).hexdigest() if old else "absent"
        new_hash = hashlib.sha256(new[1]).hexdigest() if new else "absent"
        old_mode = f"{old[0][1] & 0o7777:04o}" if old else "absent"
        new_mode = f"{new[0][1] & 0o7777:04o}" if new else "absent"
        delta_lines.append(f"CHANGED {name.decode()} mode={old_mode}->{new_mode} sha256={old_hash}->{new_hash}\n")
    (HERE / "ramdisk-delta.txt").write_text(
        "v2.7 to v2.8 decompressed newc CPIO member delta\n"
        f"old members={len(old27_recs)} new members={len(new_recs)}\n"
        f"changed members={len(changed_members)}\n"
        "UNCHANGED /init and all other member records (including mode/data) byte-identical\n"
        + "".join(delta_lines)
        + f"bootconfig trailer sha256={hashlib.sha256(footer).hexdigest()} identical to v2.6/v2.7\n")
    ok(f"ramdisk delta vs v2.7: exact six-member change set; /init and all other CPIO records byte-identical; bootconfig identical")
    display_records = [(fields, data) for name, fields, data, _ in cpio_editor["entries"](gzip.decompress(arch))
                       if name == b"fx3-drm-test-e5d9-display"]
    assert len(display_records) == 1 and (display_records[0][0][1] & 0o777) == 0o755
    load = new_recs[modkey("modules.load")][1].decode().splitlines()
    v27_load = old27_recs[modkey("modules.load")][1].decode().splitlines()
    assert len(set(load)) == len(load) == 125 and "q6core.ko" not in load
    assert load == [OBSERVER_KO] + v27_load, "observer must precede all v2.7 modules"
    ok(f"modules.load places {OBSERVER_KO} first, then retains v2.7 order; "
       f"125 unique entries; q6_dlkm.ko at index {load.index(Q6_KO)}")
    dep = new_recs[modkey("modules.dep")][1].decode()
    assert dep == old27_recs[modkey("modules.dep")][1].decode() + f"{OBSERVER_KO}:\n"
    assert new_recs[modkey("modules.alias")][1] == old27_recs[modkey("modules.alias")][1]
    for module in KO.glob("*.ko"):
        assert modinfo("vermagic", module) == EXPECT_VERMAGIC, module.name
    assert modinfo("depends", KO / OBSERVER_KO) == ""
    ok("all 33 staged modules carry E5 vermagic o-g5f6c469e916c; observer has no module dependencies")
    # Existing-module changes are marker-only and preserve the v2.7 ABI.
    v27_ko = HERE.parent / "slice-combined-v2.7" / "ko"
    old_hashes = {p.name: sha_of(p) for p in v27_ko.glob("*.ko")}
    new_hashes = {p.name: sha_of(p) for p in KO.glob("*.ko")}
    assert set(old_hashes) <= set(new_hashes)
    assert set(new_hashes) - set(old_hashes) == {OBSERVER_KO}
    changed_modules = {n for n in old_hashes if old_hashes[n] != new_hashes[n]}
    assert changed_modules == set(MARKED_MODULES), changed_modules
    old_q6 = HERE.parent / "slice-combined-v2.6" / "ko" / Q6_KO
    new_q6 = KO / Q6_KO
    assert modinfo("name", new_q6) == modinfo("name", old_q6) == "q6_dlkm"
    assert modinfo("depends", new_q6) == modinfo("depends", old_q6) == "mhi,q6_notifier_dlkm,qcom_apr,snd_event_dlkm"
    assert modinfo("vermagic", new_q6) == modinfo("vermagic", old_q6) == EXPECT_VERMAGIC
    old_exports, old_crcs = GATE["symbols"](old_q6)
    new_exports, new_crcs = GATE["symbols"](new_q6)
    assert new_exports == old_exports
    assert {s: new_crcs[s] for s in new_exports} == {s: old_crcs[s] for s in old_exports}
    new_versions = GATE["versions"](new_q6.read_bytes())
    old_versions = GATE["versions"](old_q6.read_bytes())
    # The per-child loop replaces the single of_platform_populate() call for
    # this node; the module therefore gains exactly two vmlinux imports:
    # of_get_next_available_child (for_each_available_child_of_node) and
    # of_platform_device_create.  of_platform_populate remains imported by
    # the other q6_dlkm TUs (q6-apr-compat and asoc TUs), so no old entry
    # disappears.  Export set, export CRCs, depends, vermagic and load order
    # must stay identical.
    assert set(old_versions) <= set(new_versions), "q6_dlkm __versions lost an entry"
    assert sorted(set(new_versions) - set(old_versions)) == [
        ("of_get_next_available_child", 0x31a7e68c),
        ("of_platform_device_create", 0x9b0800fe),
    ], "q6_dlkm __versions delta is not the two expected OF imports"
    new_undef = v5["_undef"](new_q6)
    old_undef = v5["_undef"](old_q6)
    assert old_undef <= new_undef, "q6_dlkm lost an unresolved symbol"
    assert (new_undef - old_undef) == {"of_platform_device_create",
                                      "of_get_next_available_child"}, \
        f"unexpected new unresolved symbols: {new_undef - old_undef}"
    abi_lines = []
    for name in MARKED_MODULES:
        before, after = v27_ko / name, KO / name
        assert modinfo("vermagic", before) == modinfo("vermagic", after) == EXPECT_VERMAGIC
        assert modinfo("depends", before) == modinfo("depends", after)
        be, bc = GATE["symbols"](before)
        ae, ac = GATE["symbols"](after)
        assert be == ae and {s: bc[s] for s in be} == {s: ac[s] for s in ae}, name
        bv, av = set(GATE["versions"](before.read_bytes())), set(GATE["versions"](after.read_bytes()))
        assert bv == av, f"{name} __versions changed: -{bv-av} +{av-bv}"
        bu, au = v5["_undef"](before), v5["_undef"](after)
        assert bu == au, f"{name} unresolved set changed: -{bu-au} +{au-bu}"
        abi_lines.append(f"{name}: vermagic/depends/exports/CRCs/__versions/unresolved identical to v2.7")
    ok("three marker-only module ABI comparisons: vermagic, depends, exports/CRCs, __versions, unresolved all identical to v2.7")
    # Marker-only instrumentation proof.
    marks = ("populate_setter_accept", "populate_latch_consumed",
             "core_send opcode=", "core_wait_rc", "core_reply",
             "populate_of_entry", "populate_return rc=", "populate_adsp_up",
             "q6core_probe avs_up", "q6core_nested_populate_enter",
             "q6core_nested_populate_return", "child_bind svc_id=",
             "q6core_child_enter name=", "q6core_child_exit name=",
             "FX3E5D8 of_create_enter name=", "FX3E5D8 of_create_exit name=")
    blob = new_q6.read_bytes()
    for m in marks:
        assert m.encode() in blob, f"missing marker {m}"
    ok("q6_dlkm carries every required populate/CORE/nested/bind/child/of_create marker")
    wcd_blob = (KO / "wcd_core_dlkm.ko").read_bytes()
    for mark in ("FX3E5D8 probe_entry(", "FX3E5D8 after_alloc",
                 "FX3E5D8 before_pinctrl_get", "FX3E5D8 after_pinctrl_get(value)=",
                 "FX3E5D8 after_lookup_active(value)=", "FX3E5D8 after_lookup_sleep(value)=",
                 "FX3E5D8 after_lookup_alt_active(value)=", "FX3E5D8 before_select_sleep",
                 "FX3E5D8 after_select_sleep", "FX3E5D8 after_chip_wakeup_block",
                 "FX3E5D8 after_tlmm_block", "FX3E5D8 after_rst_block",
                 "FX3E5D8 probe_exit_rc="):
        assert mark.encode() in wcd_blob, f"wcd_core_dlkm missing {mark}"
    ok("wcd_core_dlkm contains all 13 ordered msm_cdc_pinctrl_probe marker sites")
    lpi_blob = (KO / "pinctrl_lpi_dlkm.ko").read_bytes()
    for mark in ("FX3E5D8 lpi_gpio_read_enter", "FX3E5D8 lpi_gpio_read_exit",
                 "FX3E5D8 lpi_gpio_write_enter", "FX3E5D8 lpi_gpio_write_exit"):
        assert mark.encode() in lpi_blob, f"pinctrl_lpi_dlkm missing {mark}"
    observer_blob = (KO / OBSERVER_KO).read_bytes()
    for mark in ("FX3E5D8 observer_ready", "FX3E5D8 %s_enter name=%s",
                 "FX3E5D8 %s_exit name=%s rc=%ld", "kprobe_pinctrl_bind_pins",
                 "kprobe_really_probe", "kprobe_device_add"):
        assert mark.encode() in observer_blob, f"observer missing {mark}"
    ok("pinctrl_lpi_dlkm and observer module contain all LPI and generic bind markers")
    # CFI proof: decode __cfi_check immediates (mov/movk x8) into 64-bit type
    # IDs, then prove the canonical IDs are present, the shadow IDs are absent,
    # and __cfi_check's dispatch references the q6_apr probe/remove (one
    # .cfi_jt range of 2 entries) and callback thunks.  Thunk addresses are
    # read from the symbol table rather than hardcoded, so unrelated .text
    # growth cannot hide a broken binding.
    import shutil as _shutil
    import re as _re
    _llvm = _shutil.which("llvm-objdump")
    if _llvm is None or "clang-r450784e" not in (_llvm or ""):
        _llvm = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objdump"
    _cfi = subprocess.check_output([_llvm, "-dr", str(new_q6),
                                    "--disassemble",
                                    "--disassemble-symbols=__cfi_check"],
                                   text=True)
    Path(HERE / "logs" / "cfi-check-v28.txt").write_text(_cfi)
    _ids = set()
    _lines = _cfi.splitlines()
    _i = 0
    while _i < len(_lines):
        _m = _re.search(r'mov\s+x8,\s+#(\d+)\s*$', _lines[_i])
        if _m:
            _low = int(_m.group(1))
            _vals = [_low]
            _ok = True
            for _k in range(1, 4):
                if _i+_k >= len(_lines):
                    _ok = False
                    break
                _mk = _re.search(r'movk\s+x8,\s+#(\d+),\s+lsl #(\d+)', _lines[_i+_k])
                if not _mk:
                    _ok = False
                    break
                _vals.append((int(_mk.group(1)), int(_mk.group(2))))
            if _ok:
                _v = _vals[0]
                for _imm, _sh in _vals[1:]:
                    _v |= (_imm << _sh)
                _ids.add(_v)
                _i += 4
                continue
        _i += 1
    for _need in (0xa6ff7d7aa39faa30, 0xd0150f4c9621c42a):
        assert _need in _ids, f"CFI ID {_need:#018x} missing in new q6_dlkm"
    for _gone in (0x1afeeaa186328f58, 0x5938f464871e6245):
        assert _gone not in _ids, f"stale shadow CFI ID {_gone:#018x} still present"
    _syms = subprocess.check_output([_llvm, "-t", str(new_q6)], text=True)

    def _cfi_jt(prefix):
        for _line in _syms.splitlines():
            _parts = _line.split()
            if len(_parts) < 6:
                continue
            _name = _parts[-1]
            if _name.startswith(prefix + ".") and _name.endswith(".cfi_jt"):
                return int(_parts[0], 16), _name
        raise AssertionError(f"missing {prefix} .cfi_jt symbol")

    _rm_addr, _rm_name = _cfi_jt("q6_apr_remove")
    _cb_addr, _cb_name = _cfi_jt("q6_apr_callback")
    assert f".text+0x{_rm_addr:x}" in _cfi, "probe/remove cfi_jt is not a __cfi_check target"
    assert f".text+0x{_cb_addr:x}" in _cfi, "callback cfi_jt is not a __cfi_check target"
    _thunk = subprocess.check_output(
        [_llvm, "-dr", str(new_q6), "--disassemble",
         "--disassemble-symbols=" + _rm_name + "," + _cb_name], text=True)
    _rel = [l for l in _thunk.splitlines() if "R_AARCH64_JUMP26" in l]
    assert any("q6_apr_remove." in l for l in _rel), "remove thunk does not jump to q6_apr_remove"
    assert any("q6_apr_probe." in l for l in _rel), "remove thunk does not cover q6_apr_probe"
    assert any("q6_apr_callback." in l for l in _rel), "callback thunk does not jump to q6_apr_callback"
    ok("CFI IDs 0xa6ff7d7aa39faa30/0xd0150f4c9621c42a present; q6_apr probe/remove "
       f"thunk at .text+0x{_rm_addr:x} (2 entries) and callback thunk at "
       f".text+0x{_cb_addr:x} are __cfi_check targets; shadow IDs absent")
    (HERE / "module-delta.txt").write_text(
        "v2.7 -> v2.8 package module delta\n"
        f"changed existing modules: {', '.join(sorted(changed_modules))}\n"
        f"added module: {OBSERVER_KO}\n"
        "all other v2.7 modules: byte-identical\n"
        "sha256 changes:\n" + "".join(
            f"  {n}: {old_hashes[n]} -> {new_hashes[n]}\n" for n in sorted(changed_modules)) +
        f"  {OBSERVER_KO}: {new_hashes[OBSERVER_KO]} (new)\n"
        + "\n".join(abi_lines) + "\n"
        f"q6_dlkm remains name=q6_dlkm depends={modinfo('depends', new_q6)} "
        f"vermagic={modinfo('vermagic', new_q6)}; exports={len(new_exports)} with CRCs identical to v2.6\n"
        f"q6_dlkm __versions entries: {len(new_versions)} vs v2.6 {len(old_versions)}; "
        "only v2.7's of_platform_device_create (0x9b0800fe) and "
        "of_get_next_available_child (0x31a7e68c) additions; unresolved delta is the same pair\n"
        f"load-order: {OBSERVER_KO} first; v2.7 order retained after it; "
        f"q6_dlkm index {load.index(Q6_KO)}\n"
        "new strings: q6core of_create pair; wcd_core probe steps; LPI read/write entry/exit; "
        "observer generic bind entry/return markers (pinctrl_bind_pins, really_probe, device_add)\n"
        f"CFI: IDs 0xa6ff7d7aa39faa30/0xd0150f4c9621c42a present and bound to q6_apr thunks; "
        "shadow IDs absent\n")
    ok("package module delta vs v2.7: exactly three marker-only module replacements plus the new observer; ABI stable; CFI bindings retained")
    # Offline capture-retention evidence gate.
    cap = subprocess.run(["python3", str(HERE / "tools" / "check-capture-validation-v27.py"),
                          str(HERE / "validation" / "sim-v27-report.json"),
                          str(HERE / "validation" / "expected-checkpoints-v27.txt")],
                         capture_output=True, text=True)
    (HERE / "logs" / "capture-gate-verify.log").write_text(cap.stdout + cap.stderr)
    assert cap.returncode == 0 and "CAPTURE VALIDATION PASS" in cap.stdout, cap.stdout[-800:]
    ok("capture-retention evidence: " + cap.stdout.strip().splitlines()[-1])
    (WORK / "readback-naked.cpio.gz").write_bytes(arch)
    rc, out = run_gate(WORK / "readback-naked.cpio.gz", HERE / "logs" / "offline-gate-final.log")
    assert rc == 0 and "RESULT PASS" in out, out[-800:]
    ok("offline-gate.py on the ramdisk extracted from boot.img (footer split; tool cannot gunzip a footer): " + out.strip().splitlines()[-1])
    (HERE / "payload-readback.txt").write_text("E5D9 combined boot.img v2.8 packed readback\n" + "\n".join(checks) + "\n")
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
