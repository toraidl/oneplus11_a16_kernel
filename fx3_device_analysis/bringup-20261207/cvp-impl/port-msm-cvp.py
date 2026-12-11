#!/usr/bin/env python3
from pathlib import Path

base = Path("fx3_device_analysis/bringup-20261207/cvp-impl/msm-cvp")
inc = base / "include"
(inc / "linux").mkdir(parents=True, exist_ok=True)
(inc / "soc/qcom").mkdir(parents=True, exist_ok=True)
(inc / "asm").mkdir(parents=True, exist_ok=True)

# 1. Compat headers
(inc / "synx_api.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_SYNX_COMPAT_H_
#define _CVP_SYNX_COMPAT_H_

#include <linux/errno.h>
#include <linux/types.h>

#define SYNX_STATE_INVALID           0
#define SYNX_STATE_ACTIVE            1
#define SYNX_STATE_SIGNALED_SUCCESS  2
#define SYNX_STATE_SIGNALED_ERROR    3

static inline int synx_initialize(void *params) { return 0; }
static inline int synx_uninitialize(void) { return 0; }
static inline int synx_import(s32 h_synx, u32 secure_key, s32 *new_h_synx)
{
\tif (new_h_synx)
\t\t*new_h_synx = 0;
\treturn -ENODEV;
}
static inline int synx_wait(s32 h_synx, u64 timeout_ms) { return -ENODEV; }
static inline int synx_signal(s32 h_synx, u32 status) { return -ENODEV; }
static inline int synx_release(s32 h_synx) { return 0; }

#endif
""")

(inc / "linux/msm-bus.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_MSM_BUS_COMPAT_H_
#define _CVP_MSM_BUS_COMPAT_H_

#include <linux/types.h>

struct msm_bus_client_handle {
\tint dummy;
};

static inline struct msm_bus_client_handle *
msm_bus_scale_register(u32 mas, u32 slv, char *name, bool active_only)
{
\treturn (struct msm_bus_client_handle *)(uintptr_t)0x1;
}

static inline void msm_bus_scale_unregister(struct msm_bus_client_handle *cl)
{
}

static inline int msm_bus_scale_update_bw(struct msm_bus_client_handle *cl,
\tu64 ab, u64 ib)
{
\treturn 0;
}

#endif
""")

(inc / "linux/msm-bus-board.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_MSM_BUS_BOARD_COMPAT_H_
#define _CVP_MSM_BUS_BOARD_COMPAT_H_
#endif
""")

(inc / "linux/msm_ion.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_MSM_ION_COMPAT_H_
#define _CVP_MSM_ION_COMPAT_H_

#include <linux/bitops.h>

#define ION_FLAG_CACHED         BIT(0)
#define ION_FLAG_CP_TOUCH       BIT(17)
#define ION_FLAG_CP_BITSTREAM   BIT(18)
#define ION_FLAG_CP_PIXEL       BIT(19)
#define ION_FLAG_CP_NON_PIXEL   BIT(20)
#define ION_FLAG_CP_CAMERA      BIT(21)
#define ION_FLAG_CP_SEC_DISPLAY BIT(25)
#define ION_FLAG_CP_APP         BIT(26)
#define ION_FLAG_SECURE         BIT(31)

#define ION_SYSTEM_HEAP_ID      25
#define ION_ADSP_HEAP_ID        22
#define ION_SECURE_HEAP_ID      9
#define ION_HEAP(bit)           (1U << (bit))

#endif
""")

(inc / "linux/ion_kernel.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_ION_KERNEL_COMPAT_H_
#define _CVP_ION_KERNEL_COMPAT_H_
#endif
""")

(inc / "linux/coresight-stm.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_CORESIGHT_STM_COMPAT_H_
#define _CVP_CORESIGHT_STM_COMPAT_H_
#endif
""")

(inc / "soc/qcom/subsystem_restart.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_SUBSYS_RESTART_COMPAT_H_
#define _CVP_SUBSYS_RESTART_COMPAT_H_

#include <linux/printk.h>

static inline void subsystem_crashed(const char *subsys_name)
{
\tpr_warn("msm_cvp: subsystem_crashed(%s)\\n", subsys_name ? subsys_name : "");
}

#endif
""")

(inc / "soc/qcom/scm.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_SCM_COMPAT_H_
#define _CVP_SCM_COMPAT_H_
#include <linux/qcom_scm.h>
#endif
""")

(inc / "asm/dma-iommu.h").write_text("""/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CVP_ASM_DMA_IOMMU_COMPAT_H_
#define _CVP_ASM_DMA_IOMMU_COMPAT_H_
#endif
""")

# 2. Kbuild
(base / "Kbuild").write_text("""# SPDX-License-Identifier: GPL-2.0-only
ccflags-y += -I$(src)
ccflags-y += -I$(src)/include
ccflags-y += -I$(KERNEL_ROOT)/include
ccflags-y += -Wno-unused-function -Wno-unused-variable -Wno-format

msm-cvp-y := msm_v4l2_cvp.o \\
\tmsm_v4l2_private.o \\
\tmsm_cvp_platform.o \\
\tmsm_cvp_common.o \\
\tmsm_cvp_core.o \\
\tmsm_cvp.o \\
\tmsm_smem.o \\
\tmsm_cvp_debug.o \\
\tmsm_cvp_res_parse.o \\
\tcvp_hfi.o \\
\thfi_response_handler.o \\
\thfi_packetization.o \\
\tcvp_core_hfi.o \\
\tmsm_cvp_clocks.o \\
\tmsm_cvp_dsp.o

obj-m := msm-cvp.o
""")

# 3. Patch msm_cvp_debug.h
p = base / "msm_cvp_debug.h"
t = p.read_text()
old_tictoc = """static inline void tic(struct msm_cvp_inst *i, enum profiling_points p,
\t\t\t\t char *b)
{
\tstruct timeval __ddl_tv;

\tif (!i->debug.pdata[p].name[0])
\t\tmemcpy(i->debug.pdata[p].name, b, 64);
\tif ((msm_cvp_debug & CVP_PROF) &&
\t\ti->debug.pdata[p].sampling) {
\t\tdo_gettimeofday(&__ddl_tv);
\t\ti->debug.pdata[p].start =
\t\t\t(__ddl_tv.tv_sec * 1000) + (__ddl_tv.tv_usec / 1000);
\t\t\ti->debug.pdata[p].sampling = false;
\t}
}

static inline void toc(struct msm_cvp_inst *i, enum profiling_points p)
{
\tstruct timeval __ddl_tv;

\tif ((msm_cvp_debug & CVP_PROF) &&
\t\t!i->debug.pdata[p].sampling) {
\t\tdo_gettimeofday(&__ddl_tv);
\t\ti->debug.pdata[p].stop = (__ddl_tv.tv_sec * 1000)
\t\t\t+ (__ddl_tv.tv_usec / 1000);
\t\ti->debug.pdata[p].cumulative += i->debug.pdata[p].stop -
\t\t\ti->debug.pdata[p].start;
\t\ti->debug.pdata[p].sampling = true;
\t}
}"""
new_tictoc = """static inline void tic(struct msm_cvp_inst *i, enum profiling_points p,
\t\t\t\t char *b)
{
\tstruct timespec64 __ddl_ts;

\tif (!i->debug.pdata[p].name[0])
\t\tmemcpy(i->debug.pdata[p].name, b, 64);
\tif ((msm_cvp_debug & CVP_PROF) &&
\t\ti->debug.pdata[p].sampling) {
\t\tktime_get_real_ts64(&__ddl_ts);
\t\ti->debug.pdata[p].start =
\t\t\t(__ddl_ts.tv_sec * 1000) + (__ddl_ts.tv_nsec / 1000000);
\t\ti->debug.pdata[p].sampling = false;
\t}
}

static inline void toc(struct msm_cvp_inst *i, enum profiling_points p)
{
\tstruct timespec64 __ddl_ts;

\tif ((msm_cvp_debug & CVP_PROF) &&
\t\t!i->debug.pdata[p].sampling) {
\t\tktime_get_real_ts64(&__ddl_ts);
\t\ti->debug.pdata[p].stop = (__ddl_ts.tv_sec * 1000)
\t\t\t+ (__ddl_ts.tv_nsec / 1000000);
\t\ti->debug.pdata[p].cumulative += i->debug.pdata[p].stop -
\t\t\ti->debug.pdata[p].start;
\t\ti->debug.pdata[p].sampling = true;
\t}
}"""
if old_tictoc in t:
    p.write_text(t.replace(old_tictoc, new_tictoc))

# 4. Patch msm_cvp_platform.c & msm_cvp_dsp.c
ddrtype_helper = """
static int cvp_of_fdt_get_ddrtype(void)
{
\tstruct device_node *mem;
\tu32 ddr_type = DDR_TYPE_LPDDR5;

\tmem = of_find_node_by_path("/memory");
\tif (!mem)
\t\treturn -ENOENT;
\tif (of_property_read_u32(mem, "ddr_device_type", &ddr_type)) {
\t\tof_node_put(mem);
\t\treturn -ENOENT;
\t}
\tof_node_put(mem);
\treturn (int)ddr_type;
}
"""
p = base / "msm_cvp_platform.c"
t = p.read_text()
if "of_fdt_get_ddrtype()" in t:
    t = t.replace("void *cvp_get_drv_data(struct device *dev)", ddrtype_helper + "\nvoid *cvp_get_drv_data(struct device *dev)")
    t = t.replace("of_fdt_get_ddrtype()", "cvp_of_fdt_get_ddrtype()")
    p.write_text(t)

p = base / "msm_cvp_dsp.c"
t = p.read_text()
if "of_fdt_get_ddrtype()" in t:
    t = t.replace("#include <linux/of_fdt.h>", "#include <linux/of.h>")
    t = t.replace("local_cmd_msg.ddr_type = of_fdt_get_ddrtype();",
"""{
\t\tstruct device_node *mem = of_find_node_by_path("/memory");
\t\tu32 ddr_type = 0x7;
\t\tif (mem) {
\t\t\tof_property_read_u32(mem, "ddr_device_type", &ddr_type);
\t\t\tof_node_put(mem);
\t\t}
\t\tlocal_cmd_msg.ddr_type = ddr_type;
\t}""")
    p.write_text(t)

# 5. Patch hfi_response_handler.c (CFI-safe direct calls)
p = base / "hfi_response_handler.c"
t = p.read_text()
old_disp = """int cvp_hfi_process_msg_packet(u32 device_id,
\t\tstruct cvp_hal_msg_pkt_hdr *msg_hdr,
\t\tstruct msm_cvp_cb_info *info)
{
\ttypedef int (*pkt_func_def)(u32, void *, struct msm_cvp_cb_info *info);
\tpkt_func_def pkt_func = NULL;

\tif (!info || !msg_hdr || msg_hdr->size < CVP_IFACEQ_MIN_PKT_SIZE) {
\t\tdprintk(CVP_ERR, "%s: bad packet/packet size\\n",
\t\t\t__func__);
\t\treturn -EINVAL;
\t}

\tdprintk(CVP_DBG, "Received HFI MSG with type %#x\\n", msg_hdr->packet);
\tswitch (msg_hdr->packet) {
\tcase HFI_MSG_EVENT_NOTIFY:
\t\tpkt_func = (pkt_func_def)hfi_process_event_notify;
\t\tbreak;
\tcase  HFI_MSG_SYS_INIT_DONE:
\t\tpkt_func = (pkt_func_def)hfi_process_sys_init_done;
\t\tbreak;
\tcase HFI_MSG_SYS_SESSION_INIT_DONE:
\t\tpkt_func = (pkt_func_def)hfi_process_session_init_done;
\t\tbreak;
\tcase HFI_MSG_SYS_PROPERTY_INFO:
\t\tpkt_func = (pkt_func_def)hfi_process_sys_property_info;
\t\tbreak;
\tcase HFI_MSG_SYS_SESSION_END_DONE:
\t\tpkt_func = (pkt_func_def)hfi_process_session_end_done;
\t\tbreak;
\tcase HFI_MSG_SESSION_CVP_SET_BUFFERS:
\t\tpkt_func = (pkt_func_def) hfi_process_session_set_buf_done;
\t\tbreak;
\tcase HFI_MSG_SESSION_CVP_RELEASE_BUFFERS:
\t\tpkt_func = (pkt_func_def)hfi_process_session_rel_buf_done;
\t\tbreak;
\tcase HFI_MSG_SYS_SESSION_ABORT_DONE:
\t\tpkt_func = (pkt_func_def)hfi_process_session_abort_done;
\t\tbreak;
\tcase HFI_MSG_SESSION_CVP_OPERATION_CONFIG:
\tcase HFI_MSG_SESSION_CVP_SET_PERSIST_BUFFERS:
\tcase HFI_MSG_SESSION_CVP_SET_MODEL_BUFFERS:
\t\tpkt_func =
\t\t\t(pkt_func_def)hfi_process_session_cvp_operation_config;
\t\tbreak;
\tcase HFI_MSG_SESSION_CVP_DS:
\tcase HFI_MSG_SESSION_CVP_DFS:
\tcase HFI_MSG_SESSION_CVP_DME:
\tcase HFI_MSG_SESSION_CVP_FD:
\t\tpkt_func = (pkt_func_def)hfi_process_session_cvp_msg;
\t\tbreak;
\tdefault:
\t\tdprintk(CVP_DBG, "Use default msg handler: %#x\\n",
\t\t\t\tmsg_hdr->packet);
\t\tpkt_func = (pkt_func_def)hfi_process_session_cvp_msg;
\t\tbreak;
\t}

\treturn pkt_func ?
\t\tpkt_func(device_id, (void *)msg_hdr, info) : -ENOTSUPP;
}"""
new_disp = """int cvp_hfi_process_msg_packet(u32 device_id,
\t\tstruct cvp_hal_msg_pkt_hdr *msg_hdr,
\t\tstruct msm_cvp_cb_info *info)
{
\tif (!info || !msg_hdr || msg_hdr->size < CVP_IFACEQ_MIN_PKT_SIZE) {
\t\tdprintk(CVP_ERR, "%s: bad packet/packet size\\n",
\t\t\t__func__);
\t\treturn -EINVAL;
\t}

\tdprintk(CVP_DBG, "Received HFI MSG with type %#x\\n", msg_hdr->packet);
\tswitch (msg_hdr->packet) {
\tcase HFI_MSG_EVENT_NOTIFY:
\t\treturn hfi_process_event_notify(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SYS_INIT_DONE:
\t\treturn hfi_process_sys_init_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SYS_SESSION_INIT_DONE:
\t\treturn hfi_process_session_init_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SYS_PROPERTY_INFO:
\t\treturn hfi_process_sys_property_info(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SYS_SESSION_END_DONE:
\t\treturn hfi_process_session_end_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SESSION_CVP_SET_BUFFERS:
\t\treturn hfi_process_session_set_buf_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SESSION_CVP_RELEASE_BUFFERS:
\t\treturn hfi_process_session_rel_buf_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SYS_SESSION_ABORT_DONE:
\t\treturn hfi_process_session_abort_done(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SESSION_CVP_OPERATION_CONFIG:
\tcase HFI_MSG_SESSION_CVP_SET_PERSIST_BUFFERS:
\tcase HFI_MSG_SESSION_CVP_SET_MODEL_BUFFERS:
\t\treturn hfi_process_session_cvp_operation_config(device_id, (void *)msg_hdr, info);
\tcase HFI_MSG_SESSION_CVP_DS:
\tcase HFI_MSG_SESSION_CVP_DFS:
\tcase HFI_MSG_SESSION_CVP_DME:
\tcase HFI_MSG_SESSION_CVP_FD:
\t\treturn hfi_process_session_cvp_msg(device_id, (void *)msg_hdr, info);
\tdefault:
\t\tdprintk(CVP_DBG, "Use default msg handler: %#x\\n",
\t\t\t\tmsg_hdr->packet);
\t\treturn hfi_process_session_cvp_msg(device_id, (void *)msg_hdr, info);
\t}
}"""
if old_disp in t:
    p.write_text(t.replace(old_disp, new_disp))

# 6. Patch msm_v4l2_cvp.c
p = base / "msm_v4l2_cvp.c"
t = p.read_text()
if "static unsigned int cvp_poll(" in t:
    t = t.replace("static unsigned int cvp_poll(", "static __poll_t cvp_poll(")
if "cvp_devnode(" not in t:
    devnode_fn = """static char *cvp_devnode(struct device *dev, umode_t *mode)
{
\tif (mode)
\t\t*mode = 0666;
\treturn NULL;
}

static const struct file_operations cvp_fops = {"""
    t = t.replace("static const struct file_operations cvp_fops = {", devnode_fn, 1)
    t = t.replace(
        "\tcore->dev = device_create(core->class, NULL,\n\t\tcore->dev_num, NULL, DRIVER_NAME);",
        "\tcore->class->devnode = cvp_devnode;\n\tcore->dev = device_create(core->class, NULL,\n\t\tcore->dev_num, NULL, DRIVER_NAME);",
        1,
    )
    p.write_text(t)

# 7. Patch msm_smem.c
p = base / "msm_smem.c"
t = p.read_text()
if "<linux/dma-heap.h>" not in t:
    t = t.replace(
        "#include <linux/dma-buf.h>",
        "#include <linux/dma-buf.h>\n#include <linux/dma-heap.h>\n#include <linux/qcom-dma-mapping.h>\n#include <linux/mem-buf.h>\n#include <soc/qcom/secure_buffer.h>",
    )
    t = t.replace("attach->dma_map_attrs = DMA_ATTR_DELAYED_UNMAP;", "attach->dma_map_attrs = 0;")

    old_get_flags = """\trc = dma_buf_get_flags(dbuf, &ion_flags);
\tif (rc) {
\t\tdprintk(CVP_ERR, "Failed to get dma buf flags: %d\\n", rc);
\t\tgoto exit;
\t}
\tif (ion_flags & ION_FLAG_CACHED)
\t\tsmem->flags |= SMEM_CACHED;

\tif (ion_flags & ION_FLAG_SECURE)
\t\tsmem->flags |= SMEM_SECURE;"""

    new_get_flags = """\t{
\t\tint *vmid_list = NULL, *perms_list = NULL, nelems = 0, i;
\t\tint vrc = mem_buf_dma_buf_copy_vmperm(dbuf, &vmid_list, &perms_list, &nelems);
\t\tif (!vrc && vmid_list) {
\t\t\tfor (i = 0; i < nelems; i++) {
\t\t\t\tif (vmid_list[i] == VMID_CP_PIXEL) {
\t\t\t\t\tion_flags |= ION_FLAG_SECURE | ION_FLAG_CP_PIXEL;
\t\t\t\t\tsmem->flags |= SMEM_SECURE;
\t\t\t\t} else if (vmid_list[i] == VMID_CP_NON_PIXEL) {
\t\t\t\t\tion_flags |= ION_FLAG_SECURE | ION_FLAG_CP_NON_PIXEL;
\t\t\t\t\tsmem->flags |= SMEM_SECURE;
\t\t\t\t}
\t\t\t}
\t\t}
\t\tkfree(vmid_list);
\t\tkfree(perms_list);
\t\tsmem->flags |= SMEM_CACHED;
\t}"""
    assert old_get_flags in t, "old_get_flags missing"
    t = t.replace(old_get_flags, new_get_flags, 1)

    old_alloc = """\ttrace_msm_cvp_smem_buffer_dma_op_start("ALLOC", (u32)ion_flags,
\t\theap_mask, size, align, flags, map_kernel);
\tdbuf = ion_alloc(size, heap_mask, ion_flags);
\tif (IS_ERR_OR_NULL(dbuf)) {
\t\tdprintk(CVP_ERR,
\t\t"Failed to allocate shared memory = %x bytes, %llx, %x\\n",
\t\tsize, heap_mask, ion_flags);
\t\trc = -ENOMEM;
\t\tgoto fail_shared_mem_alloc;
\t}"""

    new_alloc = """\ttrace_msm_cvp_smem_buffer_dma_op_start("ALLOC", (u32)ion_flags,
\t\theap_mask, size, align, flags, map_kernel);
\t{
\t\tconst char *heap_name = (flags & SMEM_CACHED) ? "qcom,system" : "qcom,system-uncached";
\t\tstruct dma_heap *heap = dma_heap_find(heap_name);
\t\tif (!heap)
\t\t\theap = dma_heap_find("qcom,system");
\t\tif (!heap)
\t\t\theap = dma_heap_find("system");
\t\tif (!heap) {
\t\t\tdprintk(CVP_ERR, "Failed to find dma_heap %s\\n", heap_name);
\t\t\trc = -ENOMEM;
\t\t\tgoto fail_shared_mem_alloc;
\t\t}
\t\tdbuf = dma_heap_buffer_alloc(heap, size, O_RDWR | O_CLOEXEC, 0);
\t\tdma_heap_put(heap);
\t}
\tif (IS_ERR_OR_NULL(dbuf)) {
\t\tdprintk(CVP_ERR,
\t\t"Failed to allocate shared memory = %zx bytes, %lx, %x\\n",
\t\tsize, heap_mask, ion_flags);
\t\trc = -ENOMEM;
\t\tgoto fail_shared_mem_alloc;
\t}"""
    assert old_alloc in t, "old_alloc missing"
    t = t.replace(old_alloc, new_alloc, 1)

    old_vmap = """\tif (map_kernel) {
\t\tdma_buf_begin_cpu_access(dbuf, DMA_BIDIRECTIONAL);
\t\tmem->kvaddr = dma_buf_vmap(dbuf);
\t\tif (!mem->kvaddr) {"""
    new_vmap = """\tif (map_kernel) {
\t\tstruct dma_buf_map dmap;
\t\tdma_buf_begin_cpu_access(dbuf, DMA_BIDIRECTIONAL);
\t\tif (!dma_buf_vmap(dbuf, &dmap) && !dma_buf_map_is_null(&dmap))
\t\t\tmem->kvaddr = dmap.vaddr;
\t\tif (!mem->kvaddr) {"""
    assert old_vmap in t, "old_vmap missing"
    t = t.replace(old_vmap, new_vmap, 1)

    old_vunmap = """\tif (mem->kvaddr) {
\t\tdma_buf_vunmap(mem->dma_buf, mem->kvaddr);
\t\tmem->kvaddr = NULL;
\t\tdma_buf_end_cpu_access(mem->dma_buf, DMA_BIDIRECTIONAL);
\t}"""
    new_vunmap = """\tif (mem->kvaddr) {
\t\tstruct dma_buf_map dmap = DMA_BUF_MAP_INIT_VADDR(mem->kvaddr);
\t\tdma_buf_vunmap(mem->dma_buf, &dmap);
\t\tmem->kvaddr = NULL;
\t\tdma_buf_end_cpu_access(mem->dma_buf, DMA_BIDIRECTIONAL);
\t}"""
    assert old_vunmap in t, "old_vunmap missing"
    t = t.replace(old_vunmap, new_vunmap, 1)

    old_cache = """\t/* Return if buffer doesn't support caching */
\trc = dma_buf_get_flags(dbuf, &flags);
\tif (rc) {
\t\tdprintk(CVP_ERR, "%s: dma_buf_get_flags failed, err %d\\n",
\t\t\t__func__, rc);
\t\treturn rc;
\t} else if (!(flags & ION_FLAG_CACHED)) {
\t\treturn rc;
\t}"""
    assert old_cache in t, "old_cache missing"
    t = t.replace(old_cache, "\t(void)flags;", 1)
    p.write_text(t)

# 8. Patch cvp_hfi.c
p = base / "cvp_hfi.c"
t = p.read_text()
if "cvp_pas_load_fw" not in t:
    t = t.replace(
        "#include <linux/of.h>",
        "#include <linux/of.h>\n#include <linux/of_address.h>\n#include <linux/firmware.h>\n#include <linux/soc/qcom/mdt_loader.h>\n#include <linux/clk-provider.h>",
    )
    t = t.replace("devm_ioremap_nocache(", "devm_ioremap(")
    t = t.replace("clk_set_flags(", "qcom_clk_set_flags(")
    t = t.replace("pm_qos_add_request(&dev->qos, PM_QOS_CPU_DMA_LATENCY,", "cpu_latency_qos_add_request(&dev->qos,")
    t = t.replace("pm_qos_add_request(&device->qos, PM_QOS_CPU_DMA_LATENCY,", "cpu_latency_qos_add_request(&device->qos,")
    t = t.replace("pm_qos_request_active(&device->qos)", "cpu_latency_qos_request_active(&device->qos)")
    t = t.replace("pm_qos_remove_request(&device->qos)", "cpu_latency_qos_remove_request(&device->qos)")

    old_tzstate = """static int __tzbsp_set_cvp_state(enum tzbsp_subsys_state state)
{
\tint tzbsp_rsp = 0;
\tint rc = 0;
\tstruct scm_desc desc = {0};

\tdesc.args[0] = state;
\tdesc.args[1] = TZBSP_CVP_PAS_ID;
\tdesc.arginfo = SCM_ARGS(2);

\trc = scm_call2(SCM_SIP_FNID(SCM_SVC_BOOT,
\t\t\tTZBSP_PIL_SET_STATE), &desc);
\ttzbsp_rsp = desc.ret[0];

\tif (rc) {
\t\tdprintk(CVP_ERR, "Failed scm_call %d\\n", rc);
\t\treturn rc;
\t}

\tdprintk(CVP_DBG, "Set state %d, resp %d\\n", state, tzbsp_rsp);
\tif (tzbsp_rsp) {
\t\tdprintk(CVP_ERR,
\t\t\t"Failed to set cvp core state to suspend: %d\\n",
\t\t\ttzbsp_rsp);
\t\treturn -EINVAL;
\t}

\treturn 0;
}"""
    new_tzstate = """static int __tzbsp_set_cvp_state(enum tzbsp_subsys_state state)
{
\tint rc = qcom_scm_set_remote_state(state, TZBSP_CVP_PAS_ID);

\tif (rc) {
\t\tdprintk(CVP_ERR, "Failed qcom_scm_set_remote_state(%d): %d\\n", state, rc);
\t\treturn rc;
\t}
\tdprintk(CVP_DBG, "Set state %d ok\\n", state);
\treturn 0;
}"""
    assert old_tzstate in t, "old_tzstate missing"
    t = t.replace(old_tzstate, new_tzstate, 1)

    t = t.replace("\tstruct scm_desc desc = {0};\n", "")
    t = t.replace("desc.args[1] = ", "")
    t = t.replace("desc.args[2] = ", "")
    t = t.replace("desc.args[3] = ", "")
    t = t.replace("\tdesc.arginfo = SCM_ARGS(4);\n", "")
    t = t.replace("resp = desc.ret[0];", "resp = 0;")

    old_clkget = """\t\t\tcl->clk = clk_get(&device->res->pdev->dev, cl->name);
\t\t\tif (IS_ERR_OR_NULL(cl->clk)) {"""
    new_clkget = """\t\t\tcl->clk = clk_get(&device->res->pdev->dev, cl->name);
\t\t\tif (!IS_ERR_OR_NULL(cl->clk) && !strcmp(cl->name, "gcc_video_axi1") &&
\t\t\t    strcmp(__clk_get_name(cl->clk), "gcc_video_axi1_clk") != 0) {
\t\t\t\tstruct device_node *gcc_np = of_find_compatible_node(NULL, NULL, "qcom,gcc-sm8250");
\t\t\t\tif (gcc_np) {
\t\t\t\t\tstruct of_phandle_args clkspec = {
\t\t\t\t\t\t.np = gcc_np,
\t\t\t\t\t\t.args_count = 1,
\t\t\t\t\t\t.args = { 198 }, /* 5.15 GCC_VIDEO_AXI1_CLK */
\t\t\t\t\t};
\t\t\t\t\tstruct clk *fixed = of_clk_get_from_provider(&clkspec);
\t\t\t\t\tof_node_put(gcc_np);
\t\t\t\t\tif (!IS_ERR_OR_NULL(fixed)) {
\t\t\t\t\t\tpr_info("msm_cvp: remapped gcc_video_axi1 %s -> %s\\n",
\t\t\t\t\t\t\t__clk_get_name(cl->clk), __clk_get_name(fixed));
\t\t\t\t\t\tclk_put(cl->clk);
\t\t\t\t\t\tcl->clk = fixed;
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t\tif (IS_ERR_OR_NULL(cl->clk)) {"""
    assert old_clkget in t, "old_clkget missing"
    t = t.replace(old_clkget, new_clkget, 1)

    fw_helpers = """
static void *cvp_pas_load_fw(struct device *dev, const char *fw_name)
{
\tstruct device_node *pil_np = NULL, *mem_np = NULL;
\tconst struct firmware *fw = NULL;
\tstruct resource res = {0};
\tchar fw_file[64];
\tu32 pas_id = TZBSP_CVP_PAS_ID;
\tsize_t res_size;
\tssize_t fw_size;
\tvoid *virt = NULL;
\tint rc;

\tfor_each_compatible_node(pil_np, NULL, "qcom,pil-tz-generic") {
\t\tconst char *name = NULL;
\t\tif (!of_property_read_string(pil_np, "qcom,firmware-name", &name) &&
\t\t    !strcmp(name, fw_name ? fw_name : "cvpss"))
\t\t\tbreak;
\t}
\tif (!pil_np) {
\t\tdprintk(CVP_ERR, "%s: failed to find DT pil node for %s\\n",
\t\t\t__func__, fw_name ? fw_name : "cvpss");
\t\treturn ERR_PTR(-ENODEV);
\t}

\tof_property_read_u32(pil_np, "qcom,pas-id", &pas_id);
\tmem_np = of_parse_phandle(pil_np, "memory-region", 0);
\tof_node_put(pil_np);
\tif (!mem_np) {
\t\tdprintk(CVP_ERR, "%s: missing memory-region for %s\\n", __func__, fw_name);
\t\treturn ERR_PTR(-EINVAL);
\t}

\trc = of_address_to_resource(mem_np, 0, &res);
\tof_node_put(mem_np);
\tif (rc) {
\t\tdprintk(CVP_ERR, "%s: of_address_to_resource failed: %d\\n", __func__, rc);
\t\treturn ERR_PTR(rc);
\t}
\tres_size = resource_size(&res);

\tscnprintf(fw_file, sizeof(fw_file), "%s.mdt", fw_name ? fw_name : "cvpss");
\trc = request_firmware(&fw, fw_file, dev);
\tif (rc) {
\t\tdprintk(CVP_ERR, "%s: request_firmware(%s) failed: %d\\n", __func__, fw_file, rc);
\t\treturn ERR_PTR(rc);
\t}

\tfw_size = qcom_mdt_get_size(fw);
\tif (fw_size < 0 || res_size < (size_t)fw_size) {
\t\tdprintk(CVP_ERR, "%s: invalid fw size %zd vs region %zu\\n",
\t\t\t__func__, fw_size, res_size);
\t\trelease_firmware(fw);
\t\treturn ERR_PTR(-EINVAL);
\t}

\tvirt = memremap(res.start, res_size, MEMREMAP_WC);
\tif (!virt) {
\t\trelease_firmware(fw);
\t\treturn ERR_PTR(-ENOMEM);
\t}

\trc = qcom_mdt_load(dev, fw, fw_file, pas_id, virt, res.start, res_size, NULL);
\tif (rc) {
\t\tdprintk(CVP_ERR, "%s: qcom_mdt_load(%s) failed: %d\\n", __func__, fw_file, rc);
\t\tmemunmap(virt);
\t\trelease_firmware(fw);
\t\treturn ERR_PTR(rc);
\t}

\trc = qcom_scm_pas_auth_and_reset(pas_id);
\tmemunmap(virt);
\trelease_firmware(fw);
\tif (rc) {
\t\tdprintk(CVP_ERR, "%s: qcom_scm_pas_auth_and_reset(%u) failed: %d\\n",
\t\t\t__func__, pas_id, rc);
\t\treturn ERR_PTR(rc);
\t}

\tpr_info("msm_cvp: loaded and authenticated %s (pas_id=%u, pa=%pa, size=%#zx)\\n",
\t\tfw_file, pas_id, &res.start, res_size);
\treturn (void *)(uintptr_t)pas_id;
}

static void cvp_pas_unload_fw(void *cookie)
{
\tu32 pas_id = (u32)(uintptr_t)cookie;
\tif (pas_id)
\t\tqcom_scm_pas_shutdown(pas_id);
}

static int __load_fw(struct iris_hfi_device *device)"""

    assert "static int __load_fw(struct iris_hfi_device *device)" in t
    t = t.replace("static int __load_fw(struct iris_hfi_device *device)", fw_helpers, 1)
    t = t.replace(
        'subsystem_get_with_fwname("cvpss",\n\t\t\t\tdevice->res->fw_name);',
        'cvp_pas_load_fw(&device->res->pdev->dev, device->res->fw_name);',
    )
    t = t.replace("subsystem_put(device->resources.fw.cookie);", "cvp_pas_unload_fw(device->resources.fw.cookie);")
    p.write_text(t)

print("All msm-cvp 5.15 patches applied successfully!")
