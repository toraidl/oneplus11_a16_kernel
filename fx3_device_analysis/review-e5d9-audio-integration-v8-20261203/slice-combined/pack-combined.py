#!/usr/bin/env python3
"""Pack the combined E5D9 display + v8 audio boot.img (offline only).

Base      : E5D9 display boot image (SHA pinned); Image, ramdisk members and bootconfig
            footer are carried verbatim, except for the listed deltas.
Deltas    : (1) DTB = unchanged v5 stage_dtb() applied to the E5D9 DTB (validate_dt raw + stock overlay)
            (2) ramdisk = base + 22 v5 transport modules (reference hold image, byte-identical)
                        + 29 v8 audio modules (rebuilt on the merge tree against the pinned vmlinux)
                        + 3 FX3 stub providers (mhi, boot_mode, touchpanel_common_driver)
                        ; modules.load/dep/alias extended, nothing else touched
            (3) header extra cmdline: log_buf_len=16M -> log_buf_len=1M (one token, order preserved)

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
BOOTCONFIG = R / "review-e5d0-kgsl-full-20261203/work/bootconfig"
EXPECT_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
PROVIDERS = ("mhi.ko", "boot_mode.ko", "touchpanel_common_driver.ko")
OLD_ARG, NEW_ARG = b"log_buf_len=16M", b"log_buf_len=1M"

v5 = runpy.run_path(str(R / "review-e5d9-audio-integration-v5-20261203/pack.py"))
BUILD, GATE = v5["BUILD"], v5["GATE"]
modkey, digest, split_footer = v5["mod_key"], BUILD["digest"], v5["split_footer"]
v5["validate_dt"].__globals__["WORK"] = WORK
V5_ADD22 = v5["ADD22"]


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
    present = members[modkey("modules.load")].decode().splitlines()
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
    ctx = load_inputs()
    base = ctx["base"]
    dtb = v5["stage_dtb"](WORK / "dt", base["dtb"], ctx["donor_dtb"])
    present, ordered, direct, paths, meta = stage_modules(ctx)
    members = ctx["members"]
    base_dep = members[modkey("modules.dep")].decode()
    base_alias = members[modkey("modules.alias")].decode()
    load_text = "".join(n + "\n" for n in present + ordered)
    dep_text = base_dep + "".join(f"{n}:" + "".join(f" {d}" for d in sorted(direct[n])) + "\n" for n in ordered)
    alias_text = base_alias + "".join(f"alias {a} {meta[n]['name'][0]}\n" for n in ordered
                                      for a in meta[n].get("alias", []))
    mods = BUILD["MODDIR"]
    stage = WORK / "lists"
    stage.mkdir(exist_ok=True)
    for name, text in (("modules.load", load_text), ("modules.dep", dep_text), ("modules.alias", alias_text)):
        (stage / name).write_text(text)
    spec = {"replace": {mods + n: str(stage / n) for n in ("modules.load", "modules.dep", "modules.alias")},
            "add": {mods + n: str(paths[n]) for n in ordered},
            "add_template": mods + "smem.ko"}
    (WORK / "spec.json").write_text(json.dumps(spec, indent=2))
    (WORK / "base.cpio.gz").write_bytes(ctx["archive"])
    out_cpio = WORK / "combined.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(v5["TOOLS"] / "edit-initramfs.py"), str(WORK / "base.cpio.gz"),
                           str(out_cpio), str(WORK / "spec.json")], HERE / "logs" / "ramdisk.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    (WORK / "combined-naked.cpio.gz").write_bytes(raw)
    ramdisk = WORK / "combined-initrd.gz"
    ramdisk.write_bytes(raw)
    cfg = WORK / "e5d9.bootconfig"
    cfg.write_bytes(ctx["footer"])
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
    want = (HERE / "boot.img.sha256").read_text().split()[0]
    assert digest(image) == want, "boot.img != boot.img.sha256"
    ok(f"boot.img sha256 {want} size {len(image)}")
    assert len(image) <= 96 * 1024 * 1024 - 65536, "image exceeds boot partition minus AVB footer"
    ok(f"fits 96 MiB boot partition (headroom {96*1024*1024 - len(image)} B)")
    assert image[:8] == b"ANDROID!" and struct.unpack_from("<I", image, 36)[0] == 4096
    sec = BUILD["unpack"](image)
    assert sec["kernel"] == base["kernel"] and digest(sec["kernel"]) == KERNEL_SHA
    ok("kernel Image byte-identical to E5D9 (94c4cc16)")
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
    # header delta: exactly size fields + log_buf_len token
    a, b = bytearray(ctx["boot"][:4096]), bytearray(image[:4096])
    for o in (8, 16, 1648):
        a[o:o + 4] = b[o:o + 4]
    ta, tb = cmdline_tokens(ctx["boot"]), cmdline_tokens(image)
    assert [NEW_ARG if t == OLD_ARG else t for t in ta] == tb and tb.count(NEW_ARG) == 1 and OLD_ARG not in tb
    assert bytes(a[:64]) == bytes(b[:64]) and bytes(a[576:608]) == bytes(b[576:608]) and bytes(a[1632:]) == bytes(b[1632:])
    ok("header: only size fields and one log_buf_len=16M->1M token differ; other bootargs identical in order")
    # DTB
    dtb = v5["stage_dtb"](WORK / "verify-dt", base["dtb"], ctx["donor_dtb"])
    assert sec["dtb"] == dtb
    nodes, _ = v5["FDT"]["parse"](sec["dtb"])
    assert nodes["/soc/qcom,mdss_mdp@ae00000"]["qcom,sde-ubwc-version"] == struct.pack(">I", 0x40000000)
    ok(f"DTB == v5 stage_dtb(E5D9 DTB) {digest(dtb)}, raw+stock-overlay validate_dt, UBWC 0x40000000, display nodes intact")
    # ramdisk
    arch, footer = split_footer(sec["ramdisk"])
    assert footer == ctx["footer"]
    ok("bootconfig footer byte-identical to E5D9")
    cand = BUILD["blob_map"](arch)
    present, ordered, direct, paths, meta = stage_modules(ctx)
    mods = BUILD["MODDIR"]
    changed = {modkey(n) for n in ("modules.load", "modules.dep", "modules.alias")}
    added = {modkey(n) for n in ordered}
    assert set(cand) == set(ctx["members"]) | added
    for k, v in ctx["members"].items():
        if k not in changed:
            assert cand[k] == v, f"base member changed: {k}"
    ok(f"all {len(ctx['members']) - len(changed)} unchanged E5D9 members byte-identical (incl. init, fstab, helper, msm_drm/kgsl); 54 added")
    for n in ordered:
        assert cand[modkey(n)] == paths[n].read_bytes(), n
    for n in V5_ADD22:
        assert cand[modkey(n)] == ctx["ref_members"][modkey(n)]
    ok("22 v5 transports byte-identical to v5 reference; 29 v8 + 3 providers == ko/")
    load = cand[modkey("modules.load")].decode().splitlines()
    assert load == present + ordered and len(set(load)) == len(load) == 125
    base_dep_lines = ctx["members"][modkey("modules.dep")].decode()
    assert cand[modkey("modules.dep")].decode().startswith(base_dep_lines)
    ok("modules.load = 71 E5D9 + 54 new (125, dep-ordered); modules.dep/alias extend base verbatim")
    for n in sorted(audio_names()) + list(PROVIDERS):
        assert modinfo("vermagic", paths[n]) == EXPECT_VERMAGIC, n
    ok("32 new modules carry E5 vermagic o-g5f6c469e916c; none g8b939bb")
    (WORK / "readback-naked.cpio.gz").write_bytes(arch)
    rc, out = run_gate(WORK / "readback-naked.cpio.gz", HERE / "logs" / "offline-gate-final.log")
    assert rc == 0 and "RESULT PASS" in out, out[-800:]
    ok("offline-gate.py on the ramdisk extracted from boot.img (footer split; tool cannot gunzip a footer): " + out.strip().splitlines()[-1])
    if "--write" in sys.argv:
        (HERE / "payload-readback.txt").write_text("E5D9 combined boot.img packed readback\n" + "\n".join(checks) + "\n")
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
