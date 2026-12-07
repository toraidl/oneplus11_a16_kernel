#!/usr/bin/env python3
"""Exercise the IFE QUERY_CAP implementation at a guarded buffer boundary."""
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMERA = HERE / "camera-kernel"
UAPI = CAMERA / "include/uapi/camera/media"


def extract(path, declaration, terminator):
    pattern = rf"^{re.escape(declaration)}\b.*?^\}}{terminator}$"
    return re.search(pattern, path.read_text(), re.M | re.S)[0]


def main():
    defs = UAPI / "cam_defs.h"
    isp = UAPI / "cam_isp.h"
    compat = CAMERA / "drivers/cam_utils/cam_uapi_compat.h"
    manager = CAMERA / "drivers/cam_isp/isp_hw_mgr/cam_ife_hw_mgr.c"
    structures = (
        (defs, "cam_hw_version"), (defs, "cam_iommu_handle"),
        (defs, "cam_query_cap_cmd"), (isp, "cam_isp_dev_cap_info"),
        (isp, "cam_isp_query_cap_cmd"), (compat, "cam_419_isp_dev_cap"),
        (compat, "cam_419_isp_cap"),
    )
    prelude = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
typedef uint32_t __u32;
typedef int32_t __s32;
typedef uint64_t __u64;
#define CAM_IFE_HW_NUM_MAX 2
#define CAM_IFE_CSID_HW_NUM_MAX 2
#define CAM_DBG(...) do {} while (0)
#define u64_to_user_ptr(address) ((void *)(uintptr_t)(address))
#define copy_to_user(dst, src, len) (memcpy(dst, src, len), 0)
static bool legacy;
static bool cam_uapi_legacy(void) { return legacy; }
struct cam_ife_csid_hw_caps {
    bool is_lite;
    unsigned major_version, minor_version, version_incr;
};
struct cam_ife_hw_mgr {
    struct {
        int img_iommu_hdl, img_iommu_hdl_secure;
        int cmd_iommu_hdl, cmd_iommu_hdl_secure;
    } mgr_common;
    bool ife_devices[CAM_IFE_HW_NUM_MAX];
    struct { bool is_lite; unsigned major, minor, incr; }
        ife_dev_caps[CAM_IFE_HW_NUM_MAX];
    bool csid_devices[CAM_IFE_CSID_HW_NUM_MAX];
    struct cam_ife_csid_hw_caps csid_hw_caps[CAM_IFE_CSID_HW_NUM_MAX];
};
"""
    checks = r"""
int main(void)
{
    struct cam_ife_hw_mgr mgr = {
        .mgr_common = {101, 102, 201, 202},
        .ife_devices = {true, true},
        .ife_dev_caps = {{false, 4, 8, 0}, {true, 4, 8, 0}},
        .csid_devices = {true, true},
        .csid_hw_caps = {{false, 4, 8, 0}, {true, 4, 8, 0}},
    };
    size_t page = sysconf(_SC_PAGESIZE);
    unsigned char *mapping = mmap(NULL, page * 2, PROT_READ | PROT_WRITE,
        MAP_ANON | MAP_PRIVATE, -1, 0);
    assert(mapping != MAP_FAILED);
    assert(mprotect(mapping + page, page, PROT_NONE) == 0);

    struct cam_419_isp_cap *old = (void *)(mapping + page - sizeof(*old));
    struct cam_isp_query_cap_cmd *native = (void *)(mapping + page - sizeof(*native));
    struct cam_query_cap_cmd query = {.caps_handle = (uintptr_t)old};
    assert(sizeof(*old) == 144 && sizeof(*native) == 216);

    legacy = true;
    memset(old, 0xa5, sizeof(*old));
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == 0);
    assert(old->num_dev == 2 && old->reserved == 0);
    assert(old->device_iommu.non_secure == 101 && old->device_iommu.secure == 102);
    assert(old->cdm_iommu.non_secure == 201 && old->cdm_iommu.secure == 202);
    for (int i = 0; i < 2; ++i) {
        assert(old->dev_caps[i].hw_type == CAM_ISP_HW_IFE);
        assert(old->dev_caps[i].reserved == 0);
        assert(old->dev_caps[i].hw_version.major == 1);
        assert(old->dev_caps[i].hw_version.minor == 7);
        assert(old->dev_caps[i].hw_version.incr == 0);
        assert(old->dev_caps[i].hw_version.reserved == 0);
    }
    struct cam_419_isp_dev_cap zero = {0};
    for (int i = 2; i < 5; ++i)
        assert(memcmp(&old->dev_caps[i], &zero, sizeof(zero)) == 0);
    query.size = sizeof(*old);
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == 0);
    query.size = sizeof(*old) - 1;
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == -EINVAL);
    query.size = sizeof(*native);
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == -EINVAL);

    legacy = false;
    query.size = sizeof(*old);
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == 0);
    query.size = sizeof(*native);
    query.caps_handle = (uintptr_t)native;
    memset(native, 0xa5, sizeof(*native));
    assert(cam_ife_mgr_get_hw_caps(&mgr, &query) == 0);
    assert(native->num_dev == 4 && native->reserved == 0);
    assert(native->dev_caps[0].hw_type == CAM_ISP_HW_IFE);
    assert(native->dev_caps[1].hw_type == CAM_ISP_HW_IFE_LITE);
    assert(native->dev_caps[2].hw_type == CAM_ISP_HW_CSID);
    assert(native->dev_caps[3].hw_type == CAM_ISP_HW_CSID_LITE);
    for (int i = 0; i < 4; ++i)
        assert(native->dev_caps[i].num_hw == 1);
    assert(munmap(mapping, page * 2) == 0);
    puts("IFE QUERY_CAP: 144 B stock caps and 216 B native caps pass guarded-buffer checks");
    puts("IFE QUERY_CAP: legacy implicit/explicit sizes, wrong size and native explicit legacy size pass");
}
"""
    constants = re.findall(r"^#define CAM_ISP_HW_\w+\s+\d+[^\S\n]*$", isp.read_text(), re.M)
    declarations = [extract(path, "struct " + name, ";") for path, name in structures]
    functions = [
        extract(manager, "static int " + name, "")
        for name in ("cam_ife_mgr_get_legacy_hw_caps", "cam_ife_mgr_get_hw_caps")
    ]
    with tempfile.TemporaryDirectory(dir=HERE / "out") as temp:
        source = Path(temp) / "verify.c"
        binary = source.with_suffix("")
        source.write_text("\n".join([prelude, *constants, *declarations, *functions, checks]))
        subprocess.run(["cc", "-O2", "-std=c11", str(source), "-o", str(binary)], check=True)
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    main()
