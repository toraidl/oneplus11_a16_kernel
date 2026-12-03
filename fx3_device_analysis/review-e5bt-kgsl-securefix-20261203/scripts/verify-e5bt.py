#!/usr/bin/env python3
"""Verify E5BT directly from its packed Android boot-v2 image."""

import gzip
import os
import runpy
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parents[1]
R = D.parent
BS = R / "review-e5bs-kgsl-stop2-20261203"
BASE = BS / "E5BS-kona-kgsl-stop2.img"
BASE_SHA = "f23cf6d58f64a28344b7d0837e5bb7395a03f3f736df53aa817f97cd59e91d7a"
IMAGE = D / "E5BT-kona-kgsl-securefix.img"
TOOLS = R / "review-r47-qseecom-module-20261201/tools"
KERNEL = R / "review-e5aw-dmaheap-20261202/kernel"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
NEWC = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
GATE = BUILD["GATE"]
DEFAULTS = runpy.run_path(str(BS / "pack.py"))["elf_int_defaults"]
MOD = b"lib/modules/5.15/"
KGSL = MOD + b"msm_kgsl.ko"
SEC = MOD + b"secure_buffer.ko"
SCM = MOD + b"qcom-scm.ko"
MEM = MOD + b"mem_buf_dev.ko"
EXTRA_KGSL = {"mem_buf_dma_buf_copy_vmperm": 0xe9fe0320,
              "mem_buf_dma_buf_exclusive_owner": 0xc4466d04}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def records(blob):
    entries = list(NEWC["entries"](gzip.decompress(blob)))
    require(len({r[0] for r in entries}) == len(entries), "duplicate newc path")
    return entries


def verify_abi(old, new, work):
    nm = GATE["symbols"]
    def meta(blob, key):
        return GATE["modinfo"](blob)[key]

    with tempfile.TemporaryDirectory(dir=work) as tmp:
        paths = {}
        for side, arch in (("base", old), ("candidate", new)):
            for name in (SEC, SCM, MEM):
                path = Path(tmp) / (side + "-" + name.decode().split("/")[-1])
                path.write_bytes(arch[name])
                paths[side, name] = path
        require(nm(paths["base", SEC]) == nm(paths["candidate", SEC]),
                "secure_buffer export names or CRCs changed")
        tables = {name: nm(paths["candidate", name])[1] for name in (SEC, SCM, MEM)}

    lines = []
    for name in (KGSL, SEC):
        before = dict(GATE["versions"](old[name]))
        after = dict(GATE["versions"](new[name]))
        added = after.keys() - before.keys()
        require(before.keys() <= after.keys(), f"removed imports in {name!r}")
        require(all(after[sym] == crc for sym, crc in before.items()),
                f"changed existing import CRC in {name!r}")
        before_vm = meta(old[name], "vermagic")[0]
        after_vm = meta(new[name], "vermagic")[0]
        require(before_vm.split(" ", 1)[1] == after_vm.split(" ", 1)[1],
                f"vermagic flags changed in {name!r}")
        lines.append(f"{name.decode()}: {len(before)} -> {len(after)} imports; "
                     f"{len(added)} added, 0 removed, 0 existing CRC changes")
        lines.append(f"  vermagic: {before_vm} -> {after_vm}")
        for symbol in sorted(added):
            providers = [p.decode() for p in tables if symbol in tables[p]]
            source = ", ".join(providers) or "vmlinux (checked by offline gate)"
            lines.append(f"  + {symbol} 0x{after[symbol]:08x} {source}")
        if name == KGSL:
            require({sym: after[sym] for sym in added} == EXTRA_KGSL,
                    "unexpected KGSL import delta")
            for sym, crc in EXTRA_KGSL.items():
                require(tables[MEM][sym] == crc, f"{sym}: mem_buf_dev CRC mismatch")
            require("mem_buf_dev" in meta(new[name], "depends")[0].split(","),
                    "KGSL ELF lacks mem_buf_dev dependency")
            require(after["hyp_assign_table"] == tables[SEC]["hyp_assign_table"] == 0x6218b1cc,
                    "hyp_assign_table CRC mismatch")
            lines.append("  = hyp_assign_table 0x6218b1cc secure_buffer.ko")
        else:
            require(after["qcom_scm_assign_mem_regions"]
                    == tables[SCM]["qcom_scm_assign_mem_regions"] == 0x192fe500,
                    "SCM assignment CRC mismatch")
            require(after["qcom_scm_is_available"] == tables[SCM]["qcom_scm_is_available"]
                    == 0x99094fb2, "SCM readiness CRC mismatch")
            lines.append("  = qcom_scm_assign_mem_regions 0x192fe500 qcom-scm.ko")
    return lines


def verify(image):
    base = BUILD["checked"](BASE, BASE_SHA)
    candidate = image.read_bytes()
    old, new = map(BUILD["unpack"], (base, candidate))
    require(len(candidate) < 96 * 1024**2, "boot image exceeds 96 MiB")
    require(base[:16] == candidate[:16] and base[20:4096] == candidate[20:4096],
            "boot header changed outside ramdisk_size")
    bh = R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img"
    bj = R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img"
    require(new["kernel"] == old["kernel"] == BUILD["unpack"](bh.read_bytes())["kernel"],
            "display Image differs from E5BS or E5BH")
    require(new["dtb"] == old["dtb"] == BUILD["unpack"](bj.read_bytes())["dtb"],
            "GPU DTB differs from E5BS or E5BJ")
    require(b"qcom,secure-buffer\0" not in new["dtb"], "DTB already supplies a secure-buffer node")
    cmdline = b"".join(BUILD["cmdline_fields"](candidate)).split()
    require(b"firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image" in cmdline,
            "firmware_class.path missing")
    require(not any(t.startswith(b"msm_kgsl.") for t in cmdline), "KGSL cmdline override")

    old_records, new_records = map(records, (old["ramdisk"], new["ramdisk"]))
    require([r[0] for r in old_records] == [r[0] for r in new_records], "newc order changed")
    changes = set()
    for (name, old_fields, before, old_record), (_, new_fields, after, new_record) in zip(
            old_records, new_records):
        require(old_fields[:6] == new_fields[:6] and old_fields[7:] == new_fields[7:],
                f"newc metadata changed for {name!r}")
        if old_record != new_record:
            require(before != after, f"non-payload change for {name!r}")
            changes.add(name)
    require(changes == {KGSL, SEC}, f"unexpected newc deltas: {changes!r}")

    old_members = {r[0]: r[2] for r in old_records}
    members = {r[0]: r[2] for r in new_records}
    modules = {n[len(MOD):] for n in members if n.startswith(MOD) and n.endswith(b".ko")}
    load = members[MOD + b"modules.load"].split()
    require(len(modules) == len(load) == 71 and modules == set(load),
            "expected the same 71 modules loaded exactly once")
    dep_line, = [line for line in members[MOD + b"modules.dep"].splitlines()
                 if line.startswith(b"msm_kgsl.ko:")]
    require(b"mem_buf_dev.ko" in dep_line.split(), "modules.dep lacks the pre-existing mem_buf edge")
    require(b"msm_kgsl" not in members[MOD + b"modules.options"], "KGSL module option override")
    helper = members[b"fx3-drm-test"]
    require(b"kgsl_override_removed" in helper and b"data/local/tmp/fx3_kgsl_stage" not in helper
            and b"data/local/tmp/fx3_kgsl_wdt_sec" not in helper, "unexpected helper override path")
    require(b"FX3_SECURE_BUFFER: Kona DMA device ready" in members[SEC],
            "Kona provider readiness marker absent from packed module")
    defaults = DEFAULTS(members[KGSL], ("fx3_kgsl_stop_stage", "fx3_kgsl_wdt_sec"))
    require(defaults["fx3_kgsl_stop_stage"]["value"] == 2
            and defaults["fx3_kgsl_wdt_sec"]["value"] == 0, "wrong packed KGSL defaults")
    probe = (b"rb_ucode_gmu_init", b"gmu_gdsc_clks", b"gmu_fw_load", b"gmu_device_start",
             b"pdc_rsc_ucode", b"gmu_hfi_start", b"mmu_oob_hfi_msg", b"gpu_start_rb_cp_init",
             b"zap_mdt_load", b"zap_pas_auth_reset", b"cp_set_secure_mode")
    require(all(label + b"\0" in members[KGSL] for label in probe)
            and b"FX3_KGSL: preemption_init ret=%d\n" in members[KGSL],
            "KGSL probe markers missing")

    tmp = D / "work/tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TMPDIR": str(tmp), "PYTHONDONTWRITEBYTECODE": "1"}
    abi = verify_abi(old_members, members, tmp)
    proc = subprocess.run(["python3", TOOLS / "offline-gate.py", KERNEL / "vmlinux",
                           KERNEL / "modules.builtin", image],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    require(proc.returncode == 0 and "RESULT PASS" in proc.stdout, proc.stdout)

    ordered = [SCM, SEC, MEM, KGSL]
    positions = [load.index(n[len(MOD):]) + 1 for n in ordered]
    require(positions == sorted(positions), f"wrong secure provider load order: {positions}")
    hashes = [f"{key} {BUILD['digest'](new[key])} {len(new[key])} bytes"
              for key in ("kernel", "dtb", "ramdisk")]
    hashes += [f"{name.decode()} {BUILD['digest'](members[name])} {len(members[name])} bytes"
               for name in (KGSL, SEC, SCM, MEM, MOD + b"msm_drm.ko", b"fx3-drm-test")]
    proof = [f"image {BUILD['digest'](candidate)} {len(candidate)} bytes",
             f"E5BS base {BASE_SHA}", *hashes, *abi,
             "PASS E5BH Image, E5BJ DTB, complete cmdline and firmware_class.path byte-identical",
             "PASS only msm_kgsl.ko and secure_buffer.ko changed; all newc metadata preserved",
             "PASS 71 modules, 69 unchanged; modules.load/dep/options and fx3-drm-test unchanged",
             "PASS load positions: " + " -> ".join(f"{i} {n[len(MOD):].decode()}"
                                                   for i, n in zip(positions, ordered)),
             "PASS packed defaults stop_stage=2 wdt_sec=0 and stage/preemption markers",
             "PASS full kernel/module CRC, export, dependency and load-order gate"]
    return "\n".join(proof) + "\n", proc.stdout


if __name__ == "__main__":
    proof, _gate = verify(IMAGE)
    sha = BUILD["digest"](IMAGE.read_bytes())
    expected = f"{sha}  {IMAGE.name}"
    require(expected in (D / "SHA256SUMS").read_text().splitlines(), "SHA256SUMS mismatch")
    require(expected in (D / "ALLOW_RUN").read_text().splitlines(), "ALLOW_RUN hash mismatch")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=D, check=True)
    print(proof, end="")
