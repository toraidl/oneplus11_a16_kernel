#!/usr/bin/env python3
"""Exercise actual adc5_find C against a Linux IIO-bus filesystem fixture."""
import hashlib
import json
import shutil
import struct
import subprocess
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
WORK = TASK / "report/iio-discovery-fixture"
REFERENCE = TASK / "source/input/reference"

PREAMBLE = r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/syscall.h>
#include <errno.h>
enum { ARM_openat=56, ARM_close=57, ARM_getdents64=61, ARM_read=63 };
static const char *fixture;
static long sc4(long nr,long a,long b,long c,long d) {
 char path[4096];
 if(nr!=ARM_openat) abort();
 snprintf(path,sizeof(path),"%s%s",fixture,(const char *)b);
 int fd=openat((int)a,path,(int)c,(mode_t)d);
 return fd<0?-errno:fd;
}
static long sc3(long nr,long a,long b,long c) {
 long rc;
 if(nr==ARM_close) rc=close((int)a);
 else if(nr==ARM_read) rc=read((int)a,(void *)b,(size_t)c);
 else if(nr==ARM_getdents64) rc=syscall(SYS_getdents64,(int)a,(void *)b,(size_t)c);
 else abort();
 return rc<0?-errno:rc;
}
static int exists(const char *p) {
 long fd=sc4(ARM_openat,AT_FDCWD,(long)p,O_RDONLY,0);
 if(fd<0)return 0;
 sc3(ARM_close,fd,0,0);return 1;
}
static int addstr(char *out,int p,int cap,const char *s) {
 while(*s&&p<cap-1)out[p++]=*s++;
 out[p]=0;return p;
}
'''


def extract(path):
    text = path.read_text()
    begin = text.index("static int readprop(")
    end = text.index("static void diag_adc5_nodes(", begin)
    return text[begin:end].replace("SYS_", "ARM_")


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value)


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    fixture = WORK / "root"
    if fixture.exists():
        shutil.rmtree(fixture)
    bus = fixture / "sys/bus/iio/devices"
    driver = fixture / "sys/bus/platform/drivers/qcom-spmi-adc5"
    bus.mkdir(parents=True)
    driver.mkdir(parents=True)
    target = None
    for index, (sid, pmic) in enumerate([(0, "pm8150"), (2, "pm8150b"), (4, "pm8150l")]):
        dt = fixture / f"sys/firmware/devicetree/base/soc/qcom,spmi@c440000/qcom,{pmic}@{sid}/vadc@3100"
        put(dt / "compatible", b"qcom,spmi-adc5\0")
        put(dt / "reg", struct.pack(">II", 0x3100, 0x100))
        put(dt.parent / "compatible", b"qcom,spmi-pmic\0")
        put(dt.parent / "reg", struct.pack(">II", sid, 0))
        parent = fixture / f"sys/devices/platform/adc-sid-{sid}"
        iio = parent / f"iio:device{index}"
        iio.mkdir(parents=True)
        (iio / "of_node").symlink_to(dt.resolve(), target_is_directory=True)
        (parent / "driver").symlink_to(driver.resolve(), target_is_directory=True)
        fullname = f"/soc/qcom,spmi@c440000/qcom,{pmic}@{sid}/vadc@3100"
        put(parent / "uevent", f"DRIVER=qcom-spmi-adc5\nOF_FULLNAME={fullname}\n".encode())
        (bus / iio.name).symlink_to(iio.resolve(), target_is_directory=True)
        assert not (iio / "device").exists()
        if sid == 2:
            target = (dt, parent, iio, fullname)

    executables = {}
    source_hashes = {}
    for version, name in [("before", "v3-init-before-iio-path-fix.c"), ("after", "v3-init-provider-diagnostics.c")]:
        block = extract(REFERENCE / name)
        source_hashes[version] = hashlib.sha256(block.encode()).hexdigest()
        source = WORK / f"{version}.c"
        source.write_text(PREAMBLE + block + '\nint main(int argc,char **argv){char out[512]={0};if(argc!=2)return 2;fixture=argv[1];int found=adc5_find(out,sizeof(out));printf("%d %s\\n",found,out);return 0;}\n')
        executable = WORK / version
        subprocess.run(["cc", "-std=gnu11", "-O2", str(source), "-o", str(executable)], check=True)
        executables[version] = executable

    cases = []

    def check(label, version, expected):
        result = subprocess.run([str(executables[version]), str(fixture.resolve())], capture_output=True, text=True, check=True).stdout.strip()
        observed = int(result.split(" ", 1)[0])
        assert observed == expected, (label, result)
        if observed:
            assert result.endswith("/iio:device1"), result
        cases.append({"case": label, "version": version, "expected": expected, "result": result})

    check("old helper rejects valid bus layout", "before", 0)
    check("new helper selects SID2 among three bound ADC devices", "after", 1)
    dt, parent, iio, fullname = target
    put(dt.parent / "reg", struct.pack(">II", 0, 0))
    check("wrong target SID rejected", "after", 0)
    put(dt.parent / "reg", struct.pack(">II", 2, 0))
    (parent / "driver").unlink()
    check("unbound target rejected", "after", 0)
    (parent / "driver").symlink_to(driver.resolve(), target_is_directory=True)
    put(parent / "uevent", b"DRIVER=qcom-spmi-adc5\nOF_FULLNAME=/wrong/node\n")
    check("wrong full node path rejected", "after", 0)
    put(parent / "uevent", f"DRIVER=qcom-spmi-adc5\nOF_FULLNAME={fullname}\n".encode())
    put(dt / "reg", struct.pack(">II", 0x3200, 0x100))
    check("wrong ADC register base rejected", "after", 0)
    put(dt / "reg", struct.pack(">II", 0x3100, 0x100))
    check("restored valid target accepted", "after", 1)
    report = {"scope": "actual C discovery function on host filesystem fixtures; no hardware or ADC values", "fixture_models": "bus IIO child with own of_node, parent platform driver/uevent, no class-style device link", "extracted_c_sha256": source_hashes, "cases": cases, "passed": True}
    (TASK / "report/iio-discovery-regression.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"cases": len(cases), "passed": True, "hardware_test": False}))


if __name__ == "__main__":
    main()
