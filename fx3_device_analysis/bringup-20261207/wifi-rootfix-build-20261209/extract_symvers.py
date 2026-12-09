#!/usr/bin/env python3
"""Extract Module.symvers lines from shipped .ko files via __crc_* symbols.
Every exported symbol with CONFIG_MODVERSIONS has an absolute __crc_<sym>
symbol in symtab whose value is the CRC. Export type GPL-vs-normal is taken
from readelf relocations against __ksymtab_gpl (if present)."""
import subprocess, sys, re

def gpl_symbols(path):
    # sections named __ksymtab_gpl ?
    secs=subprocess.run(["readelf","-S","-W",path],capture_output=True,text=True).stdout
    if "__ksymtab_gpl" not in secs:
        return set()
    rel=subprocess.run(["readelf","-r","-W",path],capture_output=True,text=True).stdout
    # strings section content
    # simpler: collect addends for relocs in the gpl rela section, map via strings below
    return None  # fallback handled by caller marking EXPORT_SYMBOL_GPL if section exists and parse fails

def extract(path, modname):
    nm=subprocess.run(["nm",path],capture_output=True,text=True).stdout
    gpl_secs=subprocess.run(["readelf","-S","-W",path],capture_output=True,text=True).stdout
    has_gpl="__ksymtab_gpl" in gpl_secs
    gpl=set()
    if has_gpl:
        # parse rela section for __ksymtab_gpl: name relocs point to __ksymtab_strings+off
        # get strings section via readelf -x is messy; use python ELF parse for strings
        gpl=parse_gpl_names(path)
    out=[]
    for line in nm.splitlines():
        m=re.match(r"([0-9a-fA-F]{16}) A __crc_(\S+)",line)
        if m:
            crc=int(m.group(1),16); sym=m.group(2)
            et="EXPORT_SYMBOL_GPL" if sym in gpl else "EXPORT_SYMBOL"
            out.append(f"0x{crc:08x}\t{sym}\t{modname}\t{et}\t")
    return out

def parse_gpl_names(path):
    import struct
    data=open(path,'rb').read()
    secs={}
    out=subprocess.run(["readelf","-S","-W",path],capture_output=True,text=True).stdout
    for line in out.splitlines():
        m=re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)",line)
        if m: secs[m.group(1)]=(int(m.group(4),16),int(m.group(5),16))
    if "__ksymtab_gpl" not in secs or "__ksymtab_strings" not in secs: return set()
    soff,ssize=secs["__ksymtab_strings"]; strings=data[soff:soff+ssize]
    def getstr(o):
        e=strings.find(b"\x00",o); return strings[o:e].decode()
    names=set()
    for n,(off,size) in secs.items():
        if "rela" in n and "__ksymtab_gpl" in n:
            for i in range(size//24):
                r_off,r_info,r_add=struct.unpack_from("<QQq",data,off+i*24)
                # name field at entry+4 (PREL32, entry 12) -> offset%12==4
                if r_off%12==4 and 0<=r_add<len(strings):
                    names.add(getstr(r_add))
    return names

if __name__=="__main__":
    base="/home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15"
    mods={"cnss2.ko":"cnss2","cnss_utils.ko":"cnss_utils","cnss_prealloc.ko":"cnss_prealloc",
          "wlan_firmware_service.ko":"wlan_firmware_service","cnss_plat_ipc_qmi_svc.ko":"cnss_plat_ipc_qmi_svc",
          "cnss_nl.ko":"cnss_nl","cfg80211.ko":"cfg80211","oplus_project.ko":"oplus_project"}
    lines=[]
    for f,m in mods.items():
        e=extract(f"{base}/{f}",m)
        print(f"{f} ({m}): {len(e)} exports",file=sys.stderr)
        lines+=e
    open(sys.argv[1],"w").write("\n".join(lines)+"\n")
    print(f"total {len(lines)} -> {sys.argv[1]}",file=sys.stderr)
