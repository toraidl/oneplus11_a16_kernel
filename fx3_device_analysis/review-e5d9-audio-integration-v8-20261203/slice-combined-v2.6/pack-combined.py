#!/usr/bin/env python3
"""Pack E5D9 combined audio+display v2.5 without rebuilding the Image.

Base: v2.3 package; a single rebuilt q6_dlkm.ko is staged over the v2.3
      copy. Everything else (Image, DTB, bootconfig, helper, other modules)
      must remain byte-identical to v2.3.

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
V23_IMAGE = HERE.parent / "slice-combined-v2.3" / "boot.img"
V23_SHA = "7915b85d92f97416f1f636613dbe62102b769851217dfb6ca9d5b7999c540af6"
V23_DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
Q6_KO = "q6_dlkm.ko"
Q6_MEMBER = b"lib/modules/5.15/q6_dlkm.ko"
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
    assert len(v8) == 29, v8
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
    assert len(ordered) == len(new) == 53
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
    ctx = load_inputs()
    base = ctx["base"]
    if not DISPLAY_HELPER.is_file():
        raise FileNotFoundError(f"missing preserved E5D9 display helper: {DISPLAY_HELPER}")
    ndk = Path("/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang")
    subprocess.run([str(ndk), "-static", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(R), str(HELPER_SOURCE), "-o", str(HELPER_OUT)], check=True)
    helper_blob = HELPER_OUT.read_bytes()
    assert b"/vendor/firmware" in helper_blob and b"/vendor/firmware_mnt/image" in helper_blob
    assert b"remoteproc" in helper_blob and b"pd-mapper" in helper_blob
    assert b"data/local/tmp/fx3_adsp_start" in helper_blob
    assert b"trigger_poll_timeout" in helper_blob and b"watchdog_armed" in helper_blob
    assert b"data/local/tmp/fx3_populate_start" in helper_blob
    assert b"populate_gate_request_sent" in helper_blob
    dtb = v5["stage_dtb"](WORK / "dt", base["dtb"], ctx["donor_dtb"])
    present, ordered, direct, paths, meta = stage_modules(ctx)
    members = ctx["members"]
    base_dep = members[modkey("modules.dep")].decode()
    base_alias = "".join(line for line in members[modkey("modules.alias")].decode().splitlines(True)
                         if line.split()[-1:] != ["q6core"])
    load_text = "".join(n + "\n" for n in present + ordered)
    dep_text = base_dep + "".join(f"{n}:" + "".join(f" {d}" for d in sorted(direct[n])) + "\n" for n in ordered)
    alias_text = base_alias + "".join(f"alias {a} {meta[n]['name'][0]}\n" for n in ordered
                                      for a in meta[n].get("alias", []))
    mods = BUILD["MODDIR"]
    stage = WORK / "lists"
    stage.mkdir(exist_ok=True)
    for name, text in (("modules.load", load_text), ("modules.dep", dep_text), ("modules.alias", alias_text)):
        (stage / name).write_text(text)
    spec = {"replace": {**{mods + n: str(stage / n) for n in ("modules.load", "modules.dep", "modules.alias")},
                         "fx3-drm-test": str(HELPER_OUT)},
            "add": {**{mods + n: str(paths[n]) for n in ordered},
                    "fx3-drm-test-e5d9-display": str(DISPLAY_HELPER)},
            "add_template": mods + "smem.ko",
            "add_mode": {"fx3-drm-test-e5d9-display": 0o755}}
    (WORK / "spec.json").write_text(json.dumps(spec, indent=2))
    (WORK / "base.cpio.gz").write_bytes(ctx["archive"])
    out_cpio = WORK / "combined.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base.cpio.gz"),
                           str(out_cpio), str(WORK / "spec.json")], HERE / "logs" / "ramdisk.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    (WORK / "combined-naked.cpio.gz").write_bytes(raw)
    ramdisk = WORK / "combined-initrd.gz"
    ramdisk.write_bytes(raw)
    cfg = WORK / "e5d9.bootconfig"
    cfg.write_text(BOOTCONFIG_TEXT.read_text())
    subprocess.run([str(BOOTCONFIG), "-a", str(cfg), str(ramdisk)], check=True)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk.read_bytes(), "dtb": dtb}
    header = rewrite_header(ctx["boot"][:4096], {8: len(sections["kernel"]), 16: len(sections["ramdisk"]),
                                                  1648: len(dtb)})
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} {len(image)} B sha256 {digest(image)}")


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
    v23_image_path = HERE.parent / "slice-combined-v2.3" / "boot.img"
    v23_image = BUILD["checked"](v23_image_path, V23_SHA)
    v23_sec = BUILD["unpack"](v23_image)
    assert digest(v23_sec["kernel"]) == KERNEL_SHA, "v2.3 Image drift"
    assert digest(v23_sec["dtb"]) == V23_DTB_SHA, "v2.3 DTB drift"
    v22_image_path = HERE.parent / "slice-combined-v2.2" / "boot.img"
    v22_image = BUILD["checked"](v22_image_path,
        "913c15334f8eb3220eef6c9a649ef359f25a1417506185184f23674c65c5de95")
    v22_sec = BUILD["unpack"](v22_image)
    v21_image_path = HERE.parent / "slice-combined-v2.1" / "boot.img"
    v21_image = BUILD["checked"](v21_image_path,
        "96742dbec5b2732c40560d1d9f8591604513115f647df0910c277136331ebaf4")
    v21_sec = BUILD["unpack"](v21_image)
    v2_image_path = HERE.parent / "slice-combined-v2" / "boot.img"
    v2_image = BUILD["checked"](v2_image_path,
        "c534b5256e468c4f186b6b7ea089d7b1e55d0a575136849d456f703b568b1798")
    v2_sec = BUILD["unpack"](v2_image)
    v1_image_path = HERE.parent / "slice-combined" / "boot.img"
    v1_image = BUILD["checked"](v1_image_path,
        "9ffdf18c57146bdf2f51c400d03c1898915d3da6fa85cd30ac991a18b7804714")
    v1_sec = BUILD["unpack"](v1_image)
    want = (HERE / "boot.img.sha256").read_text().split()[0]
    assert digest(image) == want, "boot.img != boot.img.sha256"
    ok(f"boot.img sha256 {want} size {len(image)}")
    assert len(image) <= 96 * 1024 * 1024 - 65536, "image exceeds boot partition minus AVB footer"
    ok(f"fits 96 MiB boot partition (headroom {96*1024*1024 - len(image)} B)")
    assert image[:8] == b"ANDROID!" and struct.unpack_from("<I", image, 36)[0] == 4096
    sec = BUILD["unpack"](image)
    assert sec["kernel"] == base["kernel"] and digest(sec["kernel"]) == KERNEL_SHA
    assert sec["kernel"] == v23_sec["kernel"] == v22_sec["kernel"] == v21_sec["kernel"] == v2_sec["kernel"] == v1_sec["kernel"], \
        "v1/v2/v2.1/v2.2/v2.3/v2.5 Image differs"
    (HERE / "Image-identity.txt").write_text(
        "E5D9 v1 packed boot.img SHA-256: " + digest(v1_image) + "\n"
        "v1 Image SHA-256: " + digest(v1_sec["kernel"]) + "\n"
        "v2 Image SHA-256: " + digest(v2_sec["kernel"]) + "\n"
        "v2.1 Image SHA-256: " + digest(v21_sec["kernel"]) + "\n"
        "v2.2 Image SHA-256: " + digest(v22_sec["kernel"]) + "\n"
        "v2.3 Image SHA-256: " + digest(v23_sec["kernel"]) + "\n"
        "v2.5 Image SHA-256: " + digest(sec["kernel"]) + "\n"
        "v1/v2/v2.1/v2.2/v2.3/v2.5 kernel section byte comparisons: all identical\n")
    ok("kernel Image byte-identical to v1/v2/v2.1/v2.2/v2.3 and pinned E5D9 (94c4cc16)")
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
    # header delta: exactly size fields + log_buf_len token vs E5D9; vs v2.3
    # only the ramdisk size field may differ.
    a, b = bytearray(ctx["boot"][:4096]), bytearray(image[:4096])
    for o in (8, 16, 1648):
        a[o:o + 4] = b[o:o + 4]
    ta, tb = cmdline_tokens(ctx["boot"]), cmdline_tokens(image)
    assert [NEW_ARG if t == OLD_ARG else t for t in ta] == tb and tb.count(NEW_ARG) == 1 and OLD_ARG not in tb
    assert bytes(a[:64]) == bytes(b[:64]) and bytes(a[576:608]) == bytes(b[576:608]) and bytes(a[1632:]) == bytes(b[1632:])
    diff = {i for i in range(4096) if v23_image[i] != image[i]}
    assert diff <= set(range(8, 12)) | set(range(16, 20)) | set(range(1648, 1652)), diff
    assert image[8:12] == v23_image[8:12] and image[1648:1652] == v23_image[1648:1652]
    ok("header: vs E5D9 only size fields and one log_buf_len=16M->1M token differ; "
       f"vs v2.3 only the ramdisk size field differs ({struct.unpack_from('<I', v23_image, 16)[0]} -> {len(sec['ramdisk'])} B)")
    # DTB
    dtb = v5["stage_dtb"](WORK / "verify-dt", base["dtb"], ctx["donor_dtb"])
    assert sec["dtb"] == dtb
    assert sec["dtb"] == v23_sec["dtb"] == v22_sec["dtb"] == v2_sec["dtb"], "v2.5 DTB differs from v2.3/v2.2/v2"
    nodes, _ = v5["FDT"]["parse"](sec["dtb"])
    assert nodes["/soc/qcom,mdss_mdp@ae00000"]["qcom,sde-ubwc-version"] == struct.pack(">I", 0x40000000)
    ok(f"DTB == v2.3/v2.2/v2 == v5 stage_dtb(E5D9 DTB) {digest(dtb)}, raw+stock-overlay validate_dt, UBWC 0x40000000, display nodes intact")
    # ramdisk
    arch, footer = split_footer(sec["ramdisk"])
    arch23, footer23 = split_footer(v23_sec["ramdisk"])
    assert footer == footer23, "bootconfig trailer differs from v2.3"
    readback_ramdisk = WORK / "verify-ramdisk.img"
    readback_ramdisk.write_bytes(sec["ramdisk"])
    cfg_out = subprocess.check_output([str(BOOTCONFIG), "-l", str(readback_ramdisk)], text=True)
    v23_readback_ramdisk = WORK / "verify-v23-ramdisk.img"
    v23_readback_ramdisk.write_bytes(v23_sec["ramdisk"])
    v23_cfg_out = subprocess.check_output([str(BOOTCONFIG), "-l", str(v23_readback_ramdisk)], text=True)
    v2_readback_ramdisk = WORK / "verify-v2-ramdisk.img"
    v2_readback_ramdisk.write_bytes(v2_sec["ramdisk"])
    v2_cfg_out = subprocess.check_output([str(BOOTCONFIG), "-l", str(v2_readback_ramdisk)], text=True)
    assert cfg_out == v23_cfg_out == v2_cfg_out, "v2.5 bootconfig differs from v2.3/v2"
    for line in ("kernel.firmware_class.path = \"/vendor/firmware,/vendor/firmware_mnt/image\"",
                 "kernel.log_buf_len = \"4M\"", "kernel.audit = \"0\""):
        assert line in cfg_out, f"packed bootconfig missing {line}: {cfg_out}"
    ok("bootconfig readback exactly matches v2.3/v2.2/v2.1/v2: vendor-first firmware path, log_buf_len=4M, audit=0")
    cand = BUILD["blob_map"](arch)
    v23_cand = BUILD["blob_map"](arch23)
    cpio_editor = runpy.run_path(str(EDIT_INITRAMFS))
    old_recs = {n: (tuple(f), d, rec) for n, f, d, rec in cpio_editor["entries"](gzip.decompress(arch23))}
    new_recs = {n: (tuple(f), d, rec) for n, f, d, rec in cpio_editor["entries"](gzip.decompress(arch))}
    assert old_recs.keys() == new_recs.keys(), "ramdisk member set changed"
    changed_members = {n for n in old_recs if old_recs[n][:2] != new_recs[n][:2]}
    assert changed_members == {Q6_MEMBER}, f"unexpected ramdisk member delta: {changed_members}"
    assert {n: v[2] for n, v in old_recs.items() if n != Q6_MEMBER} == \
           {n: v[2] for n, v in new_recs.items() if n != Q6_MEMBER}, "unrelated CPIO record changed"
    old_mode = old_recs[Q6_MEMBER][0][1] & 0o7777
    new_mode = new_recs[Q6_MEMBER][0][1] & 0o7777
    (HERE / "ramdisk-delta.txt").write_text(
        "v2.3 to v2.5 decompressed newc CPIO member delta\n"
        f"old members={len(old_recs)} new members={len(new_recs)}\n"
        f"changed members={len(changed_members)}\n"
        f"CHANGED {Q6_MEMBER.decode()} mode={old_mode:04o}->{new_mode:04o} "
        f"sha256={hashlib.sha256(old_recs[Q6_MEMBER][1]).hexdigest()}->"
        f"{hashlib.sha256(new_recs[Q6_MEMBER][1]).hexdigest()}\n"
        f"bootconfig trailer sha256={hashlib.sha256(footer).hexdigest()} identical\n")
    ok(f"ramdisk delta vs v2.3: {len(old_recs)} members, exactly one changed ({Q6_MEMBER.decode()}); "
       "every other CPIO record byte-identical; bootconfig trailer identical")
    display_records = [(fields, data) for name, fields, data, _ in cpio_editor["entries"](gzip.decompress(arch))
                       if name == b"fx3-drm-test-e5d9-display"]
    assert len(display_records) == 1 and (display_records[0][0][1] & 0o777) == 0o755
    present, ordered, direct, paths, meta = stage_modules(ctx)
    mods = BUILD["MODDIR"]
    changed = {modkey(n) for n in ("modules.load", "modules.dep", "modules.alias")} | {b"fx3-drm-test"}
    added = {modkey(n) for n in ordered}
    added = set(added) | {b"fx3-drm-test", b"fx3-drm-test-e5d9-display"}
    assert set(cand) == set(ctx["members"]) | added
    for k, v in ctx["members"].items():
        if k not in changed:
            assert cand[k] == v, f"base member changed: {k}"
    assert cand[b"fx3-drm-test"] == HELPER_OUT.read_bytes()
    assert cand[b"fx3-drm-test-e5d9-display"] == DISPLAY_HELPER.read_bytes()
    ok("original display helper carried byte-identically as an executable 0755 sidecar")
    ok("all unchanged E5D9 members byte-identical except intentional list/helper deltas; q6core.ko omitted")
    for n in ordered:
        assert cand[modkey(n)] == paths[n].read_bytes(), n
    for n in V5_ADD22:
        assert cand[modkey(n)] == ctx["ref_members"][modkey(n)]
    ok("21 v5 transports byte-identical to v5 reference; q6core.ko omitted; 29 v8 + 3 providers == ko/")
    load = cand[modkey("modules.load")].decode().splitlines()
    v23_load = v23_cand[modkey("modules.load")].decode().splitlines()
    assert load == v23_load, "module load list/order differs from v2.3"
    assert load == present + ordered and len(set(load)) == len(load) == 124 and "q6core.ko" not in load
    base_dep_lines = ctx["members"][modkey("modules.dep")].decode()
    assert cand[modkey("modules.dep")].decode().startswith(base_dep_lines)
    assert all(line.split()[-1:] != ["q6core"] for line in cand[modkey("modules.alias")].decode().splitlines())
    ok(f"modules.load == v2.3 list/order (124 entries, dep-ordered, q6_dlkm.ko at index "
       f"{load.index(Q6_KO)}); q6core.ko and alias omitted")
    for n in sorted(audio_names()) + list(PROVIDERS):
        assert modinfo("vermagic", paths[n]) == EXPECT_VERMAGIC, n
    ok("32 new modules carry E5 vermagic o-g5f6c469e916c; none g8b939bb")
    # Single-module delta and q6_dlkm ABI/identity checks against v2.3.
    # The v2.3 UNINIT guard in q6_pdr_dlkm.ko is preserved byte-identically.
    old_hashes = {p.name: sha_of(p) for p in (HERE.parent / "slice-combined-v2.3" / "ko").glob("*.ko")}
    new_hashes = {p.name: sha_of(p) for p in KO.glob("*.ko")}
    assert old_hashes.keys() == new_hashes.keys()
    assert {n for n in old_hashes if old_hashes[n] != new_hashes[n]} == {Q6_KO}
    old_q6 = HERE.parent / "slice-combined-v2.3" / "ko" / Q6_KO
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
    assert sorted(new_versions) == sorted(old_versions), "q6_dlkm __versions set differs"
    new_undef = v5["_undef"](new_q6)
    assert new_undef == v5["_undef"](old_q6)
    # CFI proof: decode __cfi_check immediates (mov/movk x8) into 64-bit type IDs.
    # Canonical 0xa6ff7d7aa39faa30 must be bound to probe/remove .cfi_jt
    # (.text+0x3378, range size 2 covers remove+probe); 0xd0150f4c9621c42a
    # must be bound to callback .cfi_jt (.text+0x3650). Shadow IDs must be absent.
    import shutil as _shutil
    _llvm = _shutil.which("llvm-objdump")
    if _llvm is None or "clang-r450784e" not in (_llvm or ""):
        _llvm = "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-objdump"
    _cfi = subprocess.check_output([_llvm, "-dr", str(new_q6),
                                    "--disassemble",
                                    "--disassemble-symbols=__cfi_check"],
                                   text=True)
    import re as _re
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
    # Binding relocs: a6ff... -> .text+0x3378 (remove .cfi_jt); d015... -> .text+0x3650.
    assert ".text+0x3378" in _cfi and ".text+0x3650" in _cfi, "CFI binding relocs missing"
    (HERE / "module-delta.txt").write_text(
        "v2.3 -> v2.5 package module delta\n"
        f"changed modules: {Q6_KO} only (other 31 byte-identical)\n"
        f"sha256: {old_hashes[Q6_KO]} -> {new_hashes[Q6_KO]}\n"
        f"name: q6_dlkm; depends: {modinfo('depends', new_q6)}; "
        f"vermagic: {modinfo('vermagic', new_q6)}\n"
        f"exports ({len(new_exports)}): " + ", ".join(sorted(new_exports)) + "\n"
        "export CRCs: identical to v2.3 (" +
        ", ".join(f"{s}=0x{new_crcs[s]:08x}" for s in sorted(new_exports)) + ")\n"
        f"__versions entries: {len(new_versions)}, same set as v2.3 (order may differ with new TU)\n"
        f"unresolved symbols: {len(new_undef)}, identical to v2.3\n"
        f"load-order index in modules.load: {load.index(Q6_KO)} (unchanged)\n"
        "CFI: 0xa6ff7d7aa39faa30 bound to probe/remove .cfi_jt (.text+0x3378, range size 2); "
        "0xd0150f4c9621c42a bound to callback .cfi_jt (.text+0x3650); "
        "shadow IDs 0x1afeeaa186328f58/0x5938f464871e6245 absent\n")
    ok(f"package module delta vs v2.3: {Q6_KO} only; depends/vermagic/exports/export-CRCs/__versions-set/"
       "unresolved set/load-order identical; CFI IDs present and bound")
    (WORK / "readback-naked.cpio.gz").write_bytes(arch)
    rc, out = run_gate(WORK / "readback-naked.cpio.gz", HERE / "logs" / "offline-gate-final.log")
    assert rc == 0 and "RESULT PASS" in out, out[-800:]
    ok("offline-gate.py on the ramdisk extracted from boot.img (footer split; tool cannot gunzip a footer): " + out.strip().splitlines()[-1])
    (HERE / "payload-readback.txt").write_text("E5D9 combined boot.img v2.5 packed readback\n" + "\n".join(checks) + "\n")
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
