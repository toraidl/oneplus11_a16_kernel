#!/usr/bin/env python3
"""Gate 7: compare the rebuilt 7-clock DISPCC against the Stage A unpatched module.

Only the seven clk_init_data.flags words may change, each by exactly
CLK_DONT_HOLD_STATE; every other differing section must be provenance only
(debug info, build-id, scmversion and the symbol entries that describe them).
"""
import hashlib
import runpy
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

rebuilt, reference, gate_path = map(Path, sys.argv[1:])
gate = runpy.run_path(str(gate_path))
new, old = rebuilt.read_bytes(), reference.read_bytes()

CLK_SET_RATE_PARENT = 1 << 2
CLK_DONT_HOLD_STATE = 1 << 14  # msm-kernel include/linux/clk-provider.h:35
FLAGS_OFF = 48                 # clk_init_data: name ops parent_names parent_data parent_hws num_parents flags
EXPECTED = {
    "disp_cc_mdss_byte0_clk_src": "clk_byte2_ops",
    "disp_cc_mdss_esc0_clk_src": "clk_rcg2_ops",
    "disp_cc_mdss_pclk0_clk_src": "clk_pixel_ops",
    "disp_cc_mdss_byte0_clk": "clk_branch2_ops",
    "disp_cc_mdss_byte0_intf_clk": "clk_branch2_ops",
    "disp_cc_mdss_esc0_clk": "clk_branch2_ops",
    "disp_cc_mdss_pclk0_clk": "clk_branch2_ops",
}

print(f"rebuilt={rebuilt} sha256={hashlib.sha256(new).hexdigest()}")
print(f"stage_a={reference} sha256={hashlib.sha256(old).hexdigest()}")

nelf, oelf = ELFFile(open(rebuilt, "rb")), ELFFile(open(reference, "rb"))
nsec = {s.name: s for s in nelf.iter_sections()}
osec = {s.name: s for s in oelf.iter_sections()}
assert list(nsec) == list(osec), "section list differs"
print(f"sections={len(nsec)} names/order identical")
nsym, osym = nelf.get_section_by_name(".symtab"), oelf.get_section_by_name(".symtab")


def cstring(elf, symtab, rel):
    sym = symtab.get_symbol(rel["r_info_sym"])
    sec = elf.get_section(sym["st_shndx"])
    data = sec.data()
    off = sym["st_value"] + rel["r_addend"]
    return data[off:data.index(b"\0", off)].decode()


def relocs_for(elf, name):
    """Relocations applied to section `name` (lld names .rela sections after their first symbol)."""
    target = elf.get_section_index(name)
    out = {}
    for s in elf.iter_sections():
        if isinstance(s, RelocationSection) and s["sh_info"] == target:
            out.update({r["r_offset"]: r for r in s.iter_relocations()})
    return out


def provenance(name):
    return name.startswith((".debug_", ".rela.debug_")) or name in {
        ".note.gnu.build-id", ".modinfo", ".symtab"}


flag_hits = {}
other = []
for name, n in nsec.items():
    o = osec[name]
    hdr = ("sh_type", "sh_flags", "sh_addr", "sh_addralign", "sh_entsize", "sh_link", "sh_info")
    assert all(n[k] == o[k] for k in hdr if not (name == ".symtab" and k == "sh_info")), (name, "header")
    if n["sh_type"] == "SHT_NOBITS":
        assert n["sh_size"] == o["sh_size"], name
        continue
    nd, od = n.data(), o.data()
    if nd == od:
        continue
    if name.startswith(".rodata..compoundliteral."):
        assert len(nd) == len(od) == 56, name
        diff = [i for i in range(len(nd)) if nd[i] != od[i]]
        assert all(FLAGS_OFF <= i < FLAGS_OFF + 8 for i in diff), (name, diff)
        nf, of = (struct.unpack_from("<Q", d, FLAGS_OFF)[0] for d in (nd, od))
        assert of == CLK_SET_RATE_PARENT and nf == of | CLK_DONT_HOLD_STATE, (name, hex(of), hex(nf))
        nrel, orel = relocs_for(nelf, name), relocs_for(oelf, name)
        # name, ops, then parent_data (RCG, +24) or parent_hws (branch, +32)
        assert sorted(nrel) == sorted(orel) and sorted(nrel) in ([0, 8, 24], [0, 8, 32]), (name, sorted(nrel))
        clk = cstring(nelf, nsym, nrel[0])
        assert clk == cstring(oelf, osym, orel[0])
        ops = nsym.get_symbol(nrel[8]["r_info_sym"]).name
        assert EXPECTED.get(clk) == ops, (name, clk, ops)
        flag_hits[clk] = (name, of, nf, ops)
        continue
    assert provenance(name), f"unexpected differing section {name}"
    other.append((name, len(od), len(nd)))

assert set(flag_hits) == set(EXPECTED), sorted(set(EXPECTED) ^ set(flag_hits))
print("clock\tsection\tops\told_flags\tnew_flags")
for clk in EXPECTED:
    sec, of, nf, ops = flag_hits[clk]
    print(f"{clk}\t{sec}\t{ops}\t{of:#06x}\t{nf:#06x}")
print(f"flag changes={len(flag_hits)} (3 RCG + 4 branch), each exactly |= CLK_DONT_HOLD_STATE ({CLK_DONT_HOLD_STATE:#x})")

# .data holds the clk_rcg2/clk_branch objects whose hw.init points at the literals.
# Every SHT_RELA section outside .rela.debug_* was already proven byte-identical above.
rela_same = [n for n, sec in nsec.items() if sec["sh_type"] == "SHT_RELA" and not n.startswith(".rela.debug_")]
print(f"non-debug relocation sections byte-identical: {len(rela_same)}")
for clk, (sec, *_rest) in flag_hits.items():
    lit = nelf.get_section_index(sec)
    users = [r["r_offset"] for r in relocs_for(nelf, ".data").values()
             if nsym.get_symbol(r["r_info_sym"])["st_shndx"] == lit]
    other_users = [x.name for x in nelf.iter_sections() if isinstance(x, RelocationSection)
                   and x["sh_info"] != nelf.get_section_index(".data")
                   and not x.name.startswith(".rela.debug_")
                   and any(nsym.get_symbol(r["r_info_sym"])["st_shndx"] == lit for r in x.iter_relocations())]
    assert len(users) == 1 and not other_users, (clk, users, other_users)
    owners = [s.name for s in nsym.iter_symbols() if s["st_shndx"] == nelf.get_section_index(".data")
              and s["st_info"]["type"] == "STT_OBJECT"
              and any(s["st_value"] <= u < s["st_value"] + s["st_size"] for u in users)]
    assert owners == [clk], (clk, owners)
    print(f"{clk}: literal {sec} referenced once, from .data+{users[0]:#x} inside object {owners[0]}")
print("each changed literal is referenced only by its own .data clock object (hw.init)")

# Symbol table: same names/types/binding/sections; values may differ only for
# symbols located in debug sections and for the scmversion string size.
nsyms, osyms = list(nsym.iter_symbols()), list(osym.iter_symbols())
assert len(nsyms) == len(osyms)
symdiff = []
for a, b in zip(nsyms, osyms):
    assert (a.name, a["st_info"], a["st_shndx"], a["st_other"]) == (b.name, b["st_info"], b["st_shndx"], b["st_other"]), a.name
    if (a["st_value"], a["st_size"]) != (b["st_value"], b["st_size"]):
        where = nelf.get_section(a["st_shndx"]).name if isinstance(a["st_shndx"], int) else a["st_shndx"]
        assert where.startswith(".debug_") or a.name.startswith("__UNIQUE_ID_scmversion"), (a.name, where)
        symdiff.append(f"{a.name}@{where} value {b['st_value']:#x}->{a['st_value']:#x} size {b['st_size']}->{a['st_size']}")

for name, osz, nsz in other:
    print(f"provenance_section={name} old_size={osz} new_size={nsz}")
for line in symdiff:
    print(f"provenance_symbol={line}")

code = [n for n, sec in nsec.items() if sec["sh_flags"] & 0x4]  # SHF_EXECINSTR
for name in code + [".rodata", ".data", "__versions", ".gnu.linkonce.this_module",
                    ".rela.gnu.linkonce.this_module", "__ksymtab", "__ksymtab_strings", ".strtab"]:
    if name in nsec:
        assert nsec[name].data() == osec[name].data(), name
        print(f"identical {name} size={nsec[name]['sh_size']}")
assert nsec[".gnu.linkonce.this_module"]["sh_size"] == 960

ninfo, oinfo = gate["modinfo"](new), gate["modinfo"](old)
print(f"rebuilt_scmversion={ninfo.pop('scmversion')} stage_a_scmversion={oinfo.pop('scmversion')}")
assert ninfo == oinfo
print("modinfo identical apart from scmversion: " + ", ".join(f"{k}={v}" for k, v in ninfo.items() if k != "alias"))
assert gate["nm"](rebuilt) == gate["nm"](reference)
assert dict(gate["versions"](new)) == dict(gate["versions"](old))
print(f"llvm-nm identical; __versions identical ({len(gate['versions'](new))} CRCs)")
print("DISPCC 7-clock flag-only delta PASS")
