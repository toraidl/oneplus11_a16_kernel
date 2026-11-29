#!/usr/bin/env python3
"""Build a paired pre-TLMM isolation image from immutable v15 inputs."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/bruce/kernel_build")
EXP = ROOT / "fx3_device_analysis/exp-boot1"
V15 = EXP / "candidates/usb-cascade-repair-20261128-v15"
V14 = EXP / "candidates/usb-cascade-repair-20261128-v14"
TOOLCHAIN = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
KERNEL_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/common/Module.symvers"
PEER_SYMVERS = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel/Module.symvers"
EXPECTED_KERNEL = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
DIRECT_PDC = "92beb5198a50148aea61a1ec417fe14efdfae39bc9c401ebacab76b60b4601f5"
NOP_PDC = "44155ababe3d2a5a54071c19e1f4b5f924d2fb2fc8908313b322861723f9357d"
HELPER_PDC = "a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159"
HELPER_PDC_SOURCE = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/staging/lib/modules/5.15.197-g8b939bbf6d30-dirty/kernel/drivers/irqchip/qcom-pdc.ko"
DROP_TLMM_MODULES = {
    "modules/pinctrl-msm.ko", "modules/pinctrl-kona.ko",
}
DROP_USB_MODULES = {
    "modules/usbpd.ko", "modules/qpnp-pdphy.ko",
    "modules/phy-msm-snps-hs.ko", "modules/phy-msm-ssusb-qmp.ko",
    "modules/redriver.ko", "modules/dwc3-msm.ko",
}
DROP_SMB5 = {"modules/qpnp-smb5-main.ko"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_newc(data: bytes) -> list[tuple[str, list[int], bytes]]:
    records = []
    off = 0
    while off + 110 <= len(data):
        hdr = data[off:off + 110]
        if hdr[:6] != b"070701":
            raise ValueError(f"invalid newc magic at {off}")
        vals = [int(hdr[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        size, namesize = vals[6], vals[11]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        payload_off = (name_off + namesize + 3) & ~3
        end = payload_off + size
        if end > len(data):
            raise ValueError(f"truncated newc entry {name}")
        payload = data[payload_off:end]
        off = (end + 3) & ~3
        if name == "TRAILER!!!":
            return records
        records.append((name, vals, payload))
    raise ValueError("newc archive has no TRAILER!!!")


def p4(data: bytes) -> bytes:
    return data + b"\0" * ((4 - len(data) % 4) % 4)


def build_newc(records: list[tuple[str, list[int], bytes]]) -> bytes:
    out = bytearray()
    for ino, (name, old, payload) in enumerate(records, 1):
        fields = list(old)
        fields[0] = ino
        fields[4] = 1
        fields[5] = 0
        fields[6] = len(payload)
        fields[11] = len(name.encode()) + 1
        fields[12] = 0
        header = ("070701" + "".join(f"{v:08x}" for v in fields)).encode()
        out += p4(header + name.encode() + b"\0")
        out += p4(payload)
    name = "TRAILER!!!"
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name) + 1, 0]
    out += p4(("070701" + "".join(f"{v:08x}" for v in fields)).encode() + name.encode() + b"\0")
    return bytes(out)


def fdt_remove_property(blob: bytes, target_path: str, target_prop: str) -> bytes:
    """Remove one FDT property with equal-size NOP tokens, preserving offsets."""
    if len(blob) < 40 or struct.unpack_from(">I", blob, 0)[0] != 0xD00DFEED:
        raise ValueError("invalid flattened device tree header")
    total = struct.unpack_from(">I", blob, 4)[0]
    off_struct = struct.unpack_from(">I", blob, 8)[0]
    off_strings = struct.unpack_from(">I", blob, 12)[0]
    size_strings = struct.unpack_from(">I", blob, 32)[0]
    size_struct = struct.unpack_from(">I", blob, 36)[0]
    if total > len(blob) or off_struct + size_struct > total or off_strings + size_strings > total:
        raise ValueError("FDT block bounds are invalid")
    strings = blob[off_strings:off_strings + size_strings]
    off = off_struct
    end_struct = off_struct + size_struct
    stack: list[str] = []
    hits: list[tuple[int, int]] = []
    while off + 4 <= end_struct:
        token = struct.unpack_from(">I", blob, off)[0]
        off += 4
        if token == 1:  # FDT_BEGIN_NODE
            end = blob.find(b"\0", off, end_struct)
            if end < 0:
                raise ValueError("unterminated FDT node name")
            stack.append(blob[off:end].decode("utf-8", errors="strict"))
            off = (end + 4) & ~3
        elif token == 2:  # FDT_END_NODE
            if not stack:
                raise ValueError("unbalanced FDT_END_NODE")
            stack.pop()
        elif token == 3:  # FDT_PROP
            if off + 8 > end_struct:
                raise ValueError("truncated FDT_PROP")
            length, nameoff = struct.unpack_from(">II", blob, off)
            prop_start = off - 4
            data_start = off + 8
            prop_end = (data_start + length + 3) & ~3
            if prop_end > end_struct or nameoff >= len(strings):
                raise ValueError("FDT property bounds are invalid")
            nend = strings.find(b"\0", nameoff)
            if nend < 0:
                raise ValueError("unterminated FDT property name")
            name = strings[nameoff:nend].decode("utf-8", errors="strict")
            path = "/" + "/".join(part for part in stack if part)
            if path == target_path and name == target_prop:
                hits.append((prop_start, prop_end - prop_start))
            off = prop_end
        elif token == 4:  # FDT_NOP
            continue
        elif token == 9:  # FDT_END
            break
        else:
            raise ValueError(f"unexpected FDT token {token} at {off - 4:#x}")
    if len(hits) != 1:
        raise ValueError(f"expected one {target_path}:{target_prop}, found {len(hits)}")
    start, length = hits[0]
    if length % 4:
        raise ValueError("FDT property record size is not word aligned")
    out = bytearray(blob)
    nop = struct.pack(">I", 4) * (length // 4)
    out[start:start + length] = nop
    patched = bytes(out)
    # A second full walk must find no target property.
    try:
        fdt_remove_property_check(patched, target_path, target_prop)
    except ValueError as exc:
        if "expected none" not in str(exc):
            raise
    return patched


def fdt_remove_property_check(blob: bytes, target_path: str, target_prop: str) -> None:
    if len(blob) < 40:
        raise ValueError("invalid FDT")
    off_struct = struct.unpack_from(">I", blob, 8)[0]
    off_strings = struct.unpack_from(">I", blob, 12)[0]
    size_strings = struct.unpack_from(">I", blob, 32)[0]
    size_struct = struct.unpack_from(">I", blob, 36)[0]
    strings = blob[off_strings:off_strings + size_strings]
    off = off_struct
    end_struct = off_struct + size_struct
    stack: list[str] = []
    while off + 4 <= end_struct:
        token = struct.unpack_from(">I", blob, off)[0]
        off += 4
        if token == 1:
            end = blob.find(b"\0", off, end_struct)
            if end < 0:
                raise ValueError("unterminated FDT node")
            stack.append(blob[off:end].decode())
            off = (end + 4) & ~3
        elif token == 2:
            stack.pop()
        elif token == 3:
            length, nameoff = struct.unpack_from(">II", blob, off)
            data_start = off + 8
            prop_end = (data_start + length + 3) & ~3
            nend = strings.find(b"\0", nameoff)
            name = strings[nameoff:nend].decode()
            path = "/" + "/".join(part for part in stack if part)
            if path == target_path and name == target_prop:
                raise ValueError("expected none of target property, still found one")
            off = prop_end
        elif token == 4:
            continue
        elif token == 9:
            return
        else:
            raise ValueError(f"unexpected FDT token {token}")


def fdt_replace_string(blob: bytes, target_path: str, target_prop: str,
                       old_value: str, new_value: str) -> bytes:
    """Replace one FDT string without changing property or structure size."""
    old = old_value.encode() + b"\0"
    new = new_value.encode() + b"\0"
    if len(old) != len(new):
        raise ValueError("FDT string replacement must preserve byte length")
    if len(blob) < 40 or struct.unpack_from(">I", blob, 0)[0] != 0xD00DFEED:
        raise ValueError("invalid flattened device tree header")
    off_struct = struct.unpack_from(">I", blob, 8)[0]
    off_strings = struct.unpack_from(">I", blob, 12)[0]
    size_strings = struct.unpack_from(">I", blob, 32)[0]
    size_struct = struct.unpack_from(">I", blob, 36)[0]
    strings = blob[off_strings:off_strings + size_strings]
    off = off_struct
    end_struct = off_struct + size_struct
    stack: list[str] = []
    hits: list[tuple[int, int]] = []
    while off + 4 <= end_struct:
        token = struct.unpack_from(">I", blob, off)[0]
        off += 4
        if token == 1:
            end = blob.find(b"\0", off, end_struct)
            if end < 0:
                raise ValueError("unterminated FDT node")
            stack.append(blob[off:end].decode())
            off = (end + 4) & ~3
        elif token == 2:
            if not stack:
                raise ValueError("unbalanced FDT_END_NODE")
            stack.pop()
        elif token == 3:
            length, nameoff = struct.unpack_from(">II", blob, off)
            record_start = off - 4
            data_start = off + 8
            prop_end = (data_start + length + 3) & ~3
            nend = strings.find(b"\0", nameoff)
            if nend < 0 or prop_end > end_struct:
                raise ValueError("invalid FDT property")
            name = strings[nameoff:nend].decode()
            path = "/" + "/".join(part for part in stack if part)
            if path == target_path and name == target_prop:
                if length != len(old):
                    raise ValueError(
                        f"{target_path}:{target_prop} is not the pinned single-string property"
                    )
                if blob[data_start:data_start + len(old)] != old:
                    raise ValueError(f"{target_path}:{target_prop} does not begin with pinned string")
                hits.append((data_start, length))
            off = prop_end
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError(f"unexpected FDT token {token}")
    if len(hits) != 1:
        raise ValueError(f"expected one {target_path}:{target_prop}, found {len(hits)}")
    out = bytearray(blob)
    data_start, length = hits[0]
    out[data_start:data_start + length] = new
    patched = bytes(out)
    if patched[data_start:data_start + length] != new:
        raise ValueError("FDT replacement did not persist")
    return patched


def transform_init(src: str, stage: str, async_kona_load: bool = False,
                   prestage_kexec_before_kona: bool = False,
                   force_kona_bind_child: bool = False,
                   panic_on_oops: bool = False) -> str:
    prestage_helper = ""
    if force_kona_bind_child:
        prestage_helper = (
            "static long fx3_sysfs_write(const char *path,const char *value,long len){"
            "long fd=sc4(SYS_openat,AT_FDCWD,(long)path,1,0);if(fd<0)return fd;"
            "long r=sc3(SYS_write,fd,(long)value,len);sc3(SYS_close,fd,0,0);return r;}\n"
        )
    if prestage_kexec_before_kona:
        needle = "static char cmdl[]="
        if src.count(needle) != 1:
            raise ValueError("expected one pinned reader cmdline declaration")
        cmdl_pos = src.index(needle)
        cmdl_line_start = src.rfind("\n", 0, cmdl_pos) + 1
        cmdl_line_end = src.index("\n", cmdl_pos)
        cmdl_declaration = src[cmdl_line_start:cmdl_line_end].strip()
        prestage_helper += (
            "static long fx3_prestage_reader(void){\n"
            "long kfd=sc4(SYS_openat,AT_FDCWD,(long)\"/rkernel\",O_RDONLY,0);\n"
            "long ifd=sc4(SYS_openat,AT_FDCWD,(long)\"/rinitrd\",O_RDONLY,0);\n"
            + cmdl_declaration + "\n"
            + "log_iso_inputs(kfd,ifd);\n"
            + "if(kfd<0||ifd<0){long e=kfd<0?kfd:ifd;"
              "if(kfd>=0)sc3(SYS_close,kfd,0,0);if(ifd>=0)sc3(SYS_close,ifd,0,0);"
              "log_iso_num(\"FX3ISO: kexec_file_load_failed rc=\",e);return e;}\n"
            + "log_iso_kexec(\"kexec_file_load_before\",kfd,ifd,sizeof(cmdl)-1);\n"
            + "long r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);\n"
            + "if(r<0)log_iso_num(\"FX3ISO: kexec_file_load_failed rc=\",r);"
              "else log_iso_num(\"FX3ISO: kexec_file_load_rc=\",r);\n"
            + "sc3(SYS_close,kfd,0,0);sc3(SYS_close,ifd,0,0);return r;\n}\n"
        )
    helpers = (
        'static void log_iso_num(const char *tag,long value){char nb[24],line[256];int p=0;'
        'num2str(value,nb);p=addstr(line,p,sizeof(line),tag);p=addstr(line,p,sizeof(line),nb);'
        'p=addstr(line,p,sizeof(line),"\\n");klog(line);}\n'
        'static void log_iso_kexec(const char *phase,long kfd,long ifd,long cmdbytes){'
        'char nb[24],line[256];int p=0;p=addstr(line,p,sizeof(line),"FX3ISO: ");'
        'p=addstr(line,p,sizeof(line),phase);p=addstr(line,p,sizeof(line)," kernel_fd=");'
        'num2str(kfd,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," initrd_fd=");'
        'num2str(ifd,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," cmdline_bytes=");'
        'num2str(cmdbytes,nb);p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line),"\\n");klog(line);}\n'
        'static void log_iso_inputs(long kfd,long ifd){char nb[24],line[256];int p=0;'
        'p=addstr(line,p,sizeof(line),"FX3ISO: kexec_file_load_inputs kernel_fd_open=");'
        'num2str(kfd>=0?1:0,nb);p=addstr(line,p,sizeof(line),nb);'
        'p=addstr(line,p,sizeof(line)," initrd_fd_open=");num2str(ifd>=0?1:0,nb);'
        'p=addstr(line,p,sizeof(line),nb);p=addstr(line,p,sizeof(line)," cmdline_len_pending=1\\n");klog(line);}\n'
    )
    if prestage_helper:
        helpers += prestage_helper
    if src.count("void _start(void){") != 1:
        raise ValueError("expected unique init entry point")
    src = src.replace("void _start(void){", helpers + "void _start(void){")
    if panic_on_oops:
        old_panic_setup = (
            '\t{long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/sys/kernel/panic_on_oops",1,0);'
            'if(pf>=0){sc3(SYS_write,pf,(long)"0",1);sc3(SYS_close,pf,0,0);}}'
        )
        new_panic_setup = (
            '\t{long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/sys/kernel/panic_on_oops",1,0);long pr=-2;'
            'if(pf>=0){pr=sc3(SYS_write,pf,(long)"1",1);sc3(SYS_close,pf,0,0);}'
            'log_iso_num("FX3ISO: panic_on_oops_write_rc=",pr);}\n'
            '\t{long pf=sc4(SYS_openat,AT_FDCWD,(long)"/proc/sys/kernel/panic",1,0);long pr=-2;'
            'if(pf>=0){pr=sc3(SYS_write,pf,(long)"5",1);sc3(SYS_close,pf,0,0);}'
            'log_iso_num("FX3ISO: panic_timeout_write_rc=",pr);}'
        )
        if src.count(old_panic_setup) != 1:
            raise ValueError("expected one pinned panic_on_oops sysctl setup")
        src = src.replace(old_panic_setup, new_panic_setup)
    pdc_start = src.index("\t\tlong cpid=sc5(SYS_clone,SIGCHLD,0,0,0,0);", src.index("panic_on_oops"))
    pdc_end_marker = 'else klog("FX3DIAG: pdc-not-bound\\n");'
    pdc_end = src.index(pdc_end_marker, pdc_start) + len(pdc_end_marker)
    new_pdc = (
        '\t\tklog("FX3ISO: pdc_before load_rc=-999\\n");\n'
        '\t\tlong cpid=sc5(SYS_clone,SIGCHLD,0,0,0,0);\n'
        '\t\tif(cpid==0){\n'
        '\t\t\tklog("FX3ISO: pdc_load_before rc=-999\\n");\n'
        '\t\t\tlong pr=load1("/modules/qcom-pdc.ko");char pnb[24];num2str(pr,pnb);\n'
        '\t\t\tlog_iso_num("FX3ISO: pdc_after load_rc=",pr);\n'
        '\t\t\tlog_iso_num("FX3DIAG: load /modules/qcom-pdc.ko rc=",pr);\n'
        '\t\t\tsc3(93,0,0,0);\n'
        '\t\t\tfor(;;){}\n'
        '\t\t}\n'
        '\t\t{int w;for(w=0;w<6;w++)nsleep(1);}\n'
        '\t\t{int pb=exists("/sys/bus/platform/devices/b220000.interrupt-controller/driver")?1:0;char pnb[24];num2str(pb,pnb);\n'
        '\t\t\tlog_iso_num("FX3ISO: pdc_after bound=",pb);\n'
        '\t\t\tif(pb)klog("FX3DIAG: pdc-BOUND\\n");else klog("FX3DIAG: pdc-not-bound\\n");}'
    )
    src = src[:pdc_start] + new_pdc + src[pdc_end:]

    if stage != "pre-tlmm":
        smb5_line = '\tloadrep("/modules/qpnp-smb5-main.ko");'
        if src.count(smb5_line) != 1:
            raise ValueError("expected one SMB5 module load for TLMM-only stage")
        src = src.replace(smb5_line, '\tklog("FX3ISO: smb5_driver_load=0\\n");')

    if force_kona_bind_child:
        old_tlmm_diag = '\tdiag_tlmm_live();'
        if src.count(old_tlmm_diag) != 1:
            raise ValueError("expected one post-probe TLMM diagnostic call")
        src = src.replace(
            old_tlmm_diag,
            '\tklog("FX3ISO: post-bind TLMM sysfs read skipped to avoid a possible probe lock\\n");',
        )

    desc_start = src.index('\tloadrep("/modules/pinctrl-msm.ko");')
    desc_end_marker = '\t\tklog("FX3DIAG: dwc3-forked-parent-alive\\n");\n\t}'
    desc_end = src.index(desc_end_marker, desc_start) + len(desc_end_marker)
    if stage in ("pre-tlmm", "pre-tlmm-no-smb5"):
        desc = '\tklog("FX3ISO: downstream_loads=0 tlmm_load=0 usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
    elif stage == "msm-only":
        desc = (
            '\tloadrep("/modules/pinctrl-msm.ko");\n'
            '\tklog("FX3ISO: downstream_loads=0 tlmm_load=1-msm-only usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
        )
    else:
        if force_kona_bind_child:
            stage_step = ""
            if prestage_kexec_before_kona:
                stage_step = (
                    '\tint extra;long pre_rc=fx3_prestage_reader();'
                    'log_iso_num("FX3ISO: pre_kona_kexec_stage_rc=",pre_rc);'
                    'if(pre_rc<0){extra=40+(int)(-pre_rc>45?45:-pre_rc);goto out;}\n'
                )
            desc = (
                '\tloadrep("/modules/pinctrl-msm.ko");\n'
                '\tloadrep("/modules/pinctrl-kona.ko");\n'
                + stage_step
                + '\tdiag_tlmm_live();\n'
                '\t{long bind_pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);'
                'if(bind_pid==0){'
                'log_iso_num("FX3ISO: kona_bind_child_started rc=",0);'
                'static char override[]="kona-pinctrl\\n";'
                'long orc=fx3_sysfs_write("/sys/bus/platform/devices/f000000.pinctrl/driver_override",override,sizeof(override)-1);'
                'log_iso_num("FX3ISO: kona_override_write_rc=",orc);'
                'if(orc>=0){log_iso_num("FX3ISO: kona_bind_before rc=",0);'
                'static char bind_name[]="f000000.pinctrl\\n";'
                'long br=fx3_sysfs_write("/sys/bus/platform/drivers/kona-pinctrl/bind",bind_name,sizeof(bind_name)-1);'
                'log_iso_num("FX3ISO: kona_bind_return rc=",br);}'
                'sc3(93,0,0,0);for(;;){}}'
                'log_iso_num("FX3ISO: kona_bind_child_fork_rc=",bind_pid);'
                'if(bind_pid>0){int kw;for(kw=0;kw<12;kw++)nsleep(1);'
                'log_iso_num("FX3ISO: kona_parent_wait_finished rc=",1);}}\n'
                '\tklog("FX3ISO: downstream_loads=0 tlmm_load=2-forced-child usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
            )
        elif async_kona_load:
            desc = (
                '\tloadrep("/modules/pinctrl-msm.ko");\n'
                '\t{long kona_pid=sc5(SYS_clone,SIGCHLD,0,0,0,0);'
                'if(kona_pid==0){log_iso_num("FX3ISO: kona_child_before_load rc=",0);'
                'long kr=load1("/modules/pinctrl-kona.ko");'
                'log_iso_num("FX3DIAG: load /modules/pinctrl-kona.ko rc=",kr);'
                'log_iso_num("FX3ISO: kona_child_return rc=",kr);sc3(93,0,0,0);for(;;){}}'
                'log_iso_num("FX3ISO: kona_child_fork_rc=",kona_pid);'
                'if(kona_pid>0){int kw;for(kw=0;kw<12;kw++)nsleep(1);'
                'log_iso_num("FX3ISO: kona_parent_wait_finished rc=",1);}}\n'
                '\tklog("FX3ISO: downstream_loads=0 tlmm_load=2-kona-child usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
            )
        else:
            desc = (
                '\tloadrep("/modules/pinctrl-msm.ko");\n'
                '\tloadrep("/modules/pinctrl-kona.ko");\n'
                '\tklog("FX3ISO: downstream_loads=0 tlmm_load=2 usbpd_pdphy_phy_redriver_eud_dwc3_load=0\\n");'
            )
    src = src[:desc_start] + desc + src[desc_end:]

    if prestage_kexec_before_kona:
        kexec_start = src.index('\tlong kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);')
        kexec_end_marker = '\textra=100;'
        kexec_end = src.index(kexec_end_marker, kexec_start) + len(kexec_end_marker)
        reboot_kexec = (
            '\tlong reboot_kexec_rc=sc4(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_KEXEC,0);\n'
            '\tlog_iso_num("FX3ISO: reboot_kexec_return rc=",reboot_kexec_rc);\n'
            '\textra=100;'
        )
        src = src[:kexec_start] + reboot_kexec + src[kexec_end:]
        return src

    old_kexec = (
        '\tlong kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);\n'
        '\tlong ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);\n'
        '\tint extra;\n'
        '\tif(kfd<0||ifd<0){extra=90;goto out;}'
    )
    new_kexec = (
        '\tlong kfd=sc4(SYS_openat,AT_FDCWD,(long)"/rkernel",O_RDONLY,0);\n'
        '\tlong ifd=sc4(SYS_openat,AT_FDCWD,(long)"/rinitrd",O_RDONLY,0);\n'
        '\tint extra;\n'
        '\tlog_iso_inputs(kfd,ifd);\n'
        '\tif(kfd<0||ifd<0){log_iso_num("FX3ISO: kexec_file_load_failed rc=",-2);extra=90;goto out;}'
    )
    if src.count(old_kexec) != 1:
        raise ValueError("expected v15 kexec file open block exactly once")
    src = src.replace(old_kexec, new_kexec)

    old_call = (
        '\t\tlong r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);\n'
        '\t\tif(r<0){extra=40+(int)(-r>45?45:-r);goto out;}'
    )
    new_call = (
        '\t\tlog_iso_kexec("kexec_file_load_before",kfd,ifd,sizeof(cmdl)-1);\n'
        '\t\tlong r=sc5(SYS_kexec_file_load,kfd,ifd,sizeof(cmdl),(long)cmdl,0);\n'
        '\t\tif(r<0){log_iso_num("FX3ISO: kexec_file_load_failed rc=",r);extra=40+(int)(-r>45?45:-r);goto out;}\n'
        '\t\tlog_iso_num("FX3ISO: kexec_file_load_rc=",r);'
    )
    if src.count(old_call) != 1:
        raise ValueError("expected v15 kexec_file_load call exactly once")
    src = src.replace(old_call, new_call)
    return src

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdc-mode", choices=("direct-store", "nop", "helper"), required=True)
    ap.add_argument("--stage", choices=("pre-tlmm", "pre-tlmm-no-smb5", "msm-only", "tlmm-only"), default="pre-tlmm")
    ap.add_argument("--drop-tlmm-wakeup-parent", action="store_true",
                    help="diagnostic-only DT branch: remove /soc/pinctrl@f000000:wakeup-parent")
    ap.add_argument("--no-match-tlmm-compatible", action="store_true",
                    help="diagnostic-only DT branch: change qcom,kona-pinctrl to a same-size unmatched string")
    ap.add_argument("--async-kona-load", action="store_true",
                    help="diagnostic-only: load matching Kona module in a child and wait 12 seconds")
    ap.add_argument("--force-kona-bind-child", action="store_true",
                    help="diagnostic-only: stage reader, then force-bind Kona from a child on the no-match DT branch")
    ap.add_argument("--no-prestage-reader-before-bind", action="store_true",
                    help="diagnostic-only paired arm: use the normal late kexec_file_load after child bind")
    ap.add_argument("--panic-on-oops", action="store_true",
                    help="diagnostic-only: set panic_on_oops=1 and panic timeout=5s before probe")
    ap.add_argument("--output-dir", type=Path, required=True)
    args = ap.parse_args()
    if args.drop_tlmm_wakeup_parent and args.no_match_tlmm_compatible:
        raise SystemExit("choose only one diagnostic DT mutation")
    if args.async_kona_load and (args.stage != "tlmm-only" or args.drop_tlmm_wakeup_parent or args.no_match_tlmm_compatible):
        raise SystemExit("--async-kona-load requires tlmm-only stage and the unmodified pinned DTB")
    if args.force_kona_bind_child and (args.stage != "tlmm-only" or args.drop_tlmm_wakeup_parent or not args.no_match_tlmm_compatible or args.async_kona_load):
        raise SystemExit("--force-kona-bind-child requires tlmm-only, no-match-compatible, and no async module load")
    if args.no_prestage_reader_before_bind and not args.force_kona_bind_child:
        raise SystemExit("--no-prestage-reader-before-bind requires --force-kona-bind-child")
    if args.panic_on_oops and (not args.force_kona_bind_child or not args.no_prestage_reader_before_bind):
        raise SystemExit("--panic-on-oops requires the late-kexec forced-bind diagnostic path")
    out = args.output_dir.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"output directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    scripts = out / "build-scripts"
    scripts.mkdir()
    for name in ("pack_boot.py", "audit_module_abi.py"):
        source = V15 / "build-scripts" / name
        shutil.copy2(source, scripts / name)
    for name, source in (
        ("run-safe-ffs-test.sh", EXP / "run-safe-ffs-test.sh"),
        ("validate_ffs_capture.py", ROOT / "fx3_device_analysis/validate_ffs_capture.py"),
        ("pyusb_read.py", ROOT / "fx3_device_analysis/pyusb_read.py"),
    ):
        shutil.copy2(source, scripts / name)
    this_script = Path(__file__).resolve()
    shutil.copy2(this_script, scripts / this_script.name)

    source = (V15 / "init_kexecfull.c").read_text()
    init_source = transform_init(
        source, args.stage, args.async_kona_load,
        args.force_kona_bind_child and not args.no_prestage_reader_before_bind,
        args.force_kona_bind_child, args.panic_on_oops,
    )
    (out / "init_kexecfull.c").write_text(init_source)
    compile_cmd = [str(TOOLCHAIN), "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib", "-static", "-fno-pie", "-Wl,-e,_start", "-Wl,--build-id=none", "-O2", "-o", str(out / "init_kexecfull"), str(out / "init_kexecfull.c")]
    subprocess.run(compile_cmd, check=True)

    v15_raw = gzip.decompress((V15 / "ramdisk/initramfs-kcap.cpio.gz").read_bytes())
    records = parse_newc(v15_raw)
    blobs = {name: payload for name, _fields, payload in records}
    if blobs.get("init") != (V15 / "init_kexecfull").read_bytes():
        raise SystemExit("v15 packed init does not match preserved v15 init input")
    pdc_name = "modules/qcom-pdc.ko"
    if args.pdc_mode == "direct-store":
        pdc_data = blobs[pdc_name]
        expected_pdc = DIRECT_PDC
    elif args.pdc_mode == "nop":
        nop_records = parse_newc(gzip.decompress((V14 / "ramdisk/initramfs-kcap.cpio.gz").read_bytes()))
        nop_blobs = {name: payload for name, _fields, payload in nop_records}
        pdc_data = nop_blobs[pdc_name]
        expected_pdc = NOP_PDC
    else:
        pdc_data = HELPER_PDC_SOURCE.read_bytes()
        expected_pdc = HELPER_PDC
    if sha(pdc_data) != expected_pdc:
        raise SystemExit(f"unexpected {args.pdc_mode} PDC hash: {sha(pdc_data)}")

    new_records = []
    drop_modules = set(DROP_USB_MODULES)
    if args.stage in ("pre-tlmm", "pre-tlmm-no-smb5"):
        drop_modules |= DROP_TLMM_MODULES
    elif args.stage == "msm-only":
        drop_modules.add("modules/pinctrl-kona.ko")
    if args.stage != "pre-tlmm":
        drop_modules |= DROP_SMB5
    for name, fields, payload in records:
        if name in drop_modules:
            continue
        if name == "init":
            payload = (out / "init_kexecfull").read_bytes()
        elif name == pdc_name:
            payload = pdc_data
        new_records.append((name, fields, payload))
    present = {name for name, _fields, _payload in new_records}
    missing = drop_modules & present
    if missing:
        raise SystemExit(f"forbidden downstream modules remain: {sorted(missing)}")
    needed = {"modules/qcom-pdc.ko", "modules/pinctrl-spmi-gpio.ko", "rkernel", "rinitrd", "init"}
    if args.stage == "pre-tlmm":
        needed.add("modules/qpnp-smb5-main.ko")
        missing_needed = needed - present
    elif args.stage == "msm-only":
        missing_needed = needed - present
        if "modules/pinctrl-msm.ko" not in present:
            missing_needed.add("modules/pinctrl-msm.ko")
    elif args.stage == "tlmm-only":
        missing_needed = needed - present
        if not {"modules/pinctrl-msm.ko", "modules/pinctrl-kona.ko"} <= present:
            missing_needed |= {"modules/pinctrl-msm.ko", "modules/pinctrl-kona.ko"} - present
    else:
        missing_needed = needed - present
    if missing_needed:
        raise SystemExit(f"stage inputs missing: {sorted(missing_needed)}")

    raw = build_newc(new_records)
    ramdisk = gzip.compress(raw, compresslevel=9, mtime=0)
    (out / "ramdisk").mkdir()
    (out / "ramdisk/initramfs-kcap.cpio").write_bytes(raw)
    (out / "ramdisk/initramfs-kcap.cpio.gz").write_bytes(ramdisk)
    shutil.copy2(V15 / "kernel.Image", out / "kernel.Image")
    shutil.copy2(V15 / "dtb-v3e.dtb", out / "dtb-v3e.dtb")
    shutil.copy2(V15 / "cmdline.txt", out / "cmdline.txt")
    dtb_original = None
    if args.drop_tlmm_wakeup_parent or args.no_match_tlmm_compatible:
        dtb_original = out / "dtb-v3e.original.dtb"
        dtb_original.write_bytes((out / "dtb-v3e.dtb").read_bytes())
        if args.drop_tlmm_wakeup_parent:
            patched_dtb = fdt_remove_property(dtb_original.read_bytes(), "/soc/pinctrl@f000000", "wakeup-parent")
        else:
            patched_dtb = fdt_replace_string(
                dtb_original.read_bytes(), "/soc/pinctrl@f000000", "compatible",
                "qcom,kona-pinctrl", "qcom,kona-pinctrx",
            )
        (out / "dtb-v3e.dtb").write_bytes(patched_dtb)
    pdc_out = out / f"qcom-pdc-{args.pdc_mode}.ko"
    pdc_out.write_bytes(pdc_data)

    # Re-audit the exact reduced module set. The direct-store proof remains
    # tied to the pinned v15 Image/vmlinux; it is not recomputed for the NOP arm.
    spec = importlib.util.spec_from_file_location("audit_module_abi", scripts / "audit_module_abi.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    module_blobs = {name: payload for name, _fields, payload in new_records
                    if name.startswith("modules/") and name.endswith(".ko")}
    audit = mod.audit_module_versions(module_blobs, KERNEL_SYMVERS, PEER_SYMVERS, EXPECTED_KERNEL)
    (out / "module-abi-audit.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    if not audit["all_import_crcs_match"]:
        raise SystemExit("reduced initramfs ABI audit failed")

    cmdline = (out / "cmdline.txt").read_text()
    packer = scripts / "pack_boot.py"
    boot = out / "usb-cascade-repair.img"
    subprocess.run([sys.executable, str(packer), str(boot), str(out / "kernel.Image"), str(out / "ramdisk/initramfs-kcap.cpio.gz"), str(out / "dtb-v3e.dtb"), cmdline], check=True)
    image = boot.read_bytes()
    ks, rs, ds = struct.unpack_from("<I", image, 8)[0], struct.unpack_from("<I", image, 16)[0], struct.unpack_from("<I", image, 1648)[0]
    if sha((out / "kernel.Image").read_bytes()) != EXPECTED_KERNEL or sha(pdc_data) != expected_pdc:
        raise SystemExit("packed Image/PDC identity check failed")
    if rs != len(ramdisk) or ds != len((out / "dtb-v3e.dtb").read_bytes()) or ks != (out / "kernel.Image").stat().st_size:
        raise SystemExit("packed component sizes do not match")

    manifest = []
    for label, path in (
        ("base_v15_image", V15 / "usb-cascade-repair.img"),
        ("base_v15_initramfs", V15 / "ramdisk/initramfs-kcap.cpio.gz"),
        ("v15_pdc_direct", V15 / "qcom-pdc-direct.ko"),
        ("v14_initramfs_pdc_nop_source", V14 / "ramdisk/initramfs-kcap.cpio.gz"),
        ("pdc_helper_pristine", HELPER_PDC_SOURCE),
        ("kernel", out / "kernel.Image"), ("dtb", out / "dtb-v3e.dtb"),
        ("cmdline", out / "cmdline.txt"), ("init_source", out / "init_kexecfull.c"),
        ("init_binary", out / "init_kexecfull"), ("pdc_module", pdc_out),
        ("ramdisk_cpio", out / "ramdisk/initramfs-kcap.cpio"),
        ("ramdisk_gz", out / "ramdisk/initramfs-kcap.cpio.gz"),
        ("abi_audit", out / "module-abi-audit.json"), ("boot_image", boot),
    ):
        manifest.append(f"{label} {path} sha256={sha(path.read_bytes())}")
    for name, _fields, payload in new_records:
        if name.startswith("modules/"):
            manifest.append(f"packed_module:{name} sha256={sha(payload)}")
    (out / "SHA256SUMS.txt").write_text("\n".join(manifest) + "\n")
    if dtb_original is not None:
        with (out / "SHA256SUMS.txt").open("a") as f:
            f.write(f"dtb_original {dtb_original} sha256={sha(dtb_original.read_bytes())}\n")
    tag = out.name.replace("usb-cascade-repair-", "usbfix-qti-")
    acceptance = {
        "pre-tlmm": "pre-tlmm-isolation",
        "pre-tlmm-no-smb5": "pre-tlmm-no-smb5-isolation",
        "msm-only": "msm-only-isolation",
        "tlmm-only": "tlmm-only-isolation",
    }[args.stage]
    if args.stage == "tlmm-only" and args.pdc_mode == "nop":
        acceptance = "tlmm-nop-control"
    if args.stage == "tlmm-only" and args.no_match_tlmm_compatible:
        acceptance = "kona-match-disabled"
    if args.stage == "tlmm-only" and args.async_kona_load:
        acceptance = "kona-probe-async"
    if args.stage == "tlmm-only" and args.force_kona_bind_child:
        acceptance = "kona-forced-probe"
    if args.stage == "tlmm-only" and args.force_kona_bind_child and args.no_prestage_reader_before_bind:
        acceptance = "kona-forced-probe-late-kexec"
    if args.stage == "tlmm-only" and args.panic_on_oops:
        acceptance = "kona-forced-probe-panic"
    command = ["bash", str(scripts / "run-safe-ffs-test.sh"), str(boot), tag, "300", acceptance]
    (out / "device-test-command.txt").write_text(" ".join(command) + "\n")
    build_command = "python3 " + str(this_script) + " --pdc-mode " + args.pdc_mode + " --stage " + args.stage
    if args.drop_tlmm_wakeup_parent:
        build_command += " --drop-tlmm-wakeup-parent"
    if args.no_match_tlmm_compatible:
        build_command += " --no-match-tlmm-compatible"
    if args.async_kona_load:
        build_command += " --async-kona-load"
    if args.force_kona_bind_child:
        build_command += " --force-kona-bind-child"
    if args.no_prestage_reader_before_bind:
        build_command += " --no-prestage-reader-before-bind"
    if args.panic_on_oops:
        build_command += " --panic-on-oops"
    build_command += " --output-dir " + str(out) + "\n"
    (out / "build-command.txt").write_text(build_command)
    sums = out / "SHA256SUMS.txt"
    with sums.open("a") as f:
        for path in sorted(scripts.iterdir()):
            if path.is_file():
                f.write(f"script:{path.name} {path} sha256={sha(path.read_bytes())}\n")
        for path in (out / "build-command.txt", out / "device-test-command.txt"):
            f.write(f"{path.name} {path} sha256={sha(path.read_bytes())}\n")
    print(f"image={boot} sha256={sha(image)}")
    print(f"pdc_mode={args.pdc_mode} pdc_sha256={sha(pdc_data)} modules={len(module_blobs)} ABI_imports={audit['total_imports']} CRC_mismatches=0")
    print(f"stage={args.stage} forbidden_modules_absent={len(drop_modules)} cpio_entries={len(new_records)}")


if __name__ == "__main__":
    main()
