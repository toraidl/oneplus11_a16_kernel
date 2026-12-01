# r47 offline QSEE boot candidate

The candidate combines Devin's original transport with fd-returning ION, an explicit SCM firmware node, and QSEE transaction lifetime fixes. The kernel linked and the packed boot payloads matched byte-for-byte. Device boot, driver probe, listener registration and a Keymaster transaction remain unverified.

## ION ABI

The ABI review's `a9210be8` and `79799d63` libion copies are Android 17 system stubs. The functional ARM64 and ARM32 libraries are inside the port image's `system_ext/apex/com.android.vndk.v30.apex`. The AArch64 library SHA-256 is `d7552b6425080e814dac185d4c149d0be7773fb9e23b30d5ce27c189fda59b36`. See [ion-abi-evidence.txt](ion-abi-evidence.txt) for both hashes, instructions, caller classes and masks. REA/Ghidra evidence `ev_70b55e8d50cda68c8dcd1a66b2e81af154f602d973853a99ee800dbe04c976b5` independently identifies the AArch64 call sites. The actual boot's vendor linker namespace still needs to resolve this VNDK library.

| ION operation | Wire format and behavior |
|---|---|
| `FREE` ABI probe | `0xc0044901`, zero handle. Returns `-ENOTTY` as in both supplied vendor 4.19 drivers, which selects the fd-returning branch in libion. |
| `ALLOC` | `0xc0184900`, 24 bytes. Offsets 0/8/12/16/20 hold u64 length, u32 heap mask, flags, fd and unused. The fd is a real dma-buf, installed with CLOEXEC only after successful output copy. |
| `HEAP_QUERY` | `0xc0184908`, 24 bytes. Offsets 0/8 hold u32 count and u64 user pointer. Reserved fields must be zero. NULL pointer returns the available count. The 52-byte heap records contain a 32-byte name, u32 type/id and three zero u32s. |
| Handle `ALLOC/MAP/SHARE/FREE/IMPORT/SYNC` | Return `-ENOTTY`. These operations belong to the older handle ABI, which the vendor 4.19 driver also leaves unsupported. The QSEE library uses mmap and `DMA_BUF_IOCTL_SYNC` on the returned dma-buf. |

The three DMA heaps are `qsecom_ta` (19), `user_contig` (26), and `qsecom` (27), using the existing DT reserved-CMA regions. The QSEE library constructs masks for 19 and 27, page-rounds the length, passes alignment 0 and sets `ION_FLAG_CACHED`. The fd ABI carries no alignment field. The allocator checks length overflow, page-aligns, caps CMA alignment at `CONFIG_CMA_ALIGNMENT`, considers matching heaps in descending ID priority, and supports flags 0 and 1. Secure and other unsupported flags are rejected. The misc minor is dynamically allocated, following the vendor driver.

## DT and compatibility

The supplied runtime DTB already had an enabled `/firmware/qcom_scm` with the generic matching compatible. This corrects the earlier diagnosis. The candidate replaces that child with enabled `/firmware/scm` and the compatible list `"qcom,scm-sm8250", "qcom,scm"`. Linux 5.15 matches the generic entry. There is exactly one SCM device and no clock or reserved-memory delta. Download mode remains off by default.

The required qseecomd, QSEE HIDL service and Keymaster 4.1 service executables are ELF64 AArch64. ION uses fixed-width ioctl structures on both ABIs. QSEECOM compat still returns `-ENOTTY`. The deferred translations are #1 register (16 bytes), #3 send (16), #4/#35 modfd send (48), #8 shared memory (12), #21/#36 modfd response (40), and #16 service send (20, also outside native scope). Compat dispatch still needs the no-argument listener operations #2/#5/#6 and the other supported fixed-layout requests. The complete encodings are in the sibling ABI report.

## Changes from Devin's milestone

- `0003` exposes ION using the same reserved-CMA exporter as dma-heap. It checks the DMA heap type, the reusable CMA DT binding and the actual CMA base/size. Region publication follows successful heap registration. The ION node is registered before publishing the QSEE node and unwinds if QSEE publication fails.
- `0004` obtains secure physical addresses from the original physical SG list. It pins modified-command and listener-response dma-bufs through firmware consumption, cleans the bounce buffer before SMC and invalidates it before copyback. It unwinds mapped fds and transient SG metadata after an error. It fixes listener lock ordering and holds references across receive/blocked waits. Unregister wakes an in-flight response and waits for it before deregistration.
- `0004` restores native app-query behavior from the vendor source. A hit binds the current fd to the matching app and returns `-EEXIST` with the app id and known architecture. A miss returns 0. Apps found in firmware can be bound, and `keymaste` is normalized to `keymaster` with vendor-style retention. Partial bridge registration unwinds, and cdev cleanup only deletes a published cdev.
- `0005` validates bridge alignment, allocates tracking before issuing firmware CREATE, and preserves initialization failure when default bridge registration fails. SCM calling conventions and the transport implementation from `0001` remain as delivered.

## Runtime boundaries

Use the first reviewed run to establish SCM probe and SMC64 convention, shared-bridge registration, vendor linker resolution, node access and SELinux labeling, qseecomd listener setup, and a real HAL/Keymaster request. The application lifecycle and listener reentrancy changes have compile and static evidence only. Failed firmware deregistration during final listener release leaves the buffer pinned for safety. Concurrent callbacks, failed teardown and retry behavior still need runtime coverage.

The QSEE path remains limited to physically contiguous buffers. Secure heaps, SPCOM/SPU, RPMB/UFS services, commonlib loading, QTEEC, external ELF, ICE and wrapped-key/FBE support remain outside this candidate. The optional Keymaster SPU path explicitly requests secure heap 13 and flags `0x81000000`; that request is rejected. Firmware and service selection determine whether the native Keymaster TA path is reached.

See [BUILD.md](BUILD.md), [verification.txt](verification.txt) and [payload-readback.txt](payload-readback.txt). Device access, flash, module installation and Git commits were outside this offline work.

---

## Historical report from Devin's first milestone

# r47 QSEECOM first implementation milestone report

## Delivered

This milestone is implemented in the isolated copy `/home/bruce/kernel_build/fx3_device_analysis/r47-kernel-work/kernel`; the patch series is:

1. `patches/0001-firmware-qcom-add-qsee-scm-transport-and-shm-bridge.patch`
2. `patches/0002-misc-add-legacy-qseecom-transport-and-cma-heaps.patch`

The final kernel `Image` links successfully. See `BUILD.md` for exact commands, hashes, configuration and symbol evidence.

### SCM adapter

Implemented a QSEE-private adapter behind `include/soc/qcom/scm-qsee.h`:

- `scm_call2()` and `scm_call2_noretry()` vendor-compatible entry points.
- FNID owner/service/command decoding; accepted owners are SIP, trusted apps (48), and QSEE OS (50).
- SMC64-only transport on ARM64; SMC32 and legacy conventions return `-EOPNOTSUPP`.
- x0-x5 argument shape, zeroed unused lanes, x6 continuation initialized to zero.
- raw negative transport status is remapped with vendor-compatible errno, including `-EBUSY` and `-EOPNOTSUPP`.
- the x1-x5 register values are live inline-asm register variables across interrupted re-entry, matching the vendor resume semantics more closely than the generic mainline SMCCC helper.
- standard-call serialization uses the existing `qcom_scm_lock` in `qcom_scm-smc.c`; existing generic SCM consumers were not changed.
- calls with more than four arguments use a qtee-shmbridge-backed extended argument block rather than the generic ordinary DMA allocation.

`CONFIG_QSEECOM` selects hidden `CONFIG_QCOM_SCM`; final `.config` confirms `CONFIG_QCOM_SCM=y`.

### qtee_shmbridge

Implemented `drivers/firmware/qtee_shmbridge.c` and its public scoped header:

- firmware enable, create/register, delete/deregister, duplicate query;
- 4 MiB contiguous page-aligned default pool;
- page-order gen_pool suballocator;
- `allocate/free` for firmware-visible small control objects;
- explicit `qtee_shmbridge_init_once()` called only after SCM availability has been established;
- failures are fail-closed for QSEECOM probe rather than a silent successful no-op.

### Reserved-CMA dma-buf heaps

Implemented `drivers/misc/qseecom_mem.c` from the 5.15 CMA dma-buf heap exporter model:

- binds legacy kona heap IDs 19 (`qseecom_ta_region`), 27 (`qseecom_region`), and 26 (`user_contig_region`) through the runtime DT `qcom,msm-ion` children and their `memory-region` phandles;
- obtains the real reserved-memory `struct cma` through `of_reserved_mem_lookup()` rather than inventing addresses;
- exports dma-buf heaps backed by those CMA regions;
- rejects all nonzero heap flags with `-EOPNOTSUPP`; no secure/VMID flag emulation is attempted;
- probe uses the verified physical base/size of all three regions for shmbridge registration.

### /dev/qseecom transport subset

Implemented a new scoped `drivers/misc/qseecom.c` rather than copying all ~9900 lines of the 4.19 driver. It contains:

- platform probe for `compatible = "qcom,qseecom"` and late character-device publication only after SCM, bridge, heap binding and bridge registration succeed;
- copy of the 4.19 UAPI header and QSEE wire header;
- listener register/unregister;
- blocking listener receive with release/abort wakeup;
- plain listener response and modfd listener response;
- client `SET_MEM_PARAM` with fd import, CPU mapping, contiguous-run validation and userspace-window validation;
- `LOAD_APP`, `UNLOAD_APP`, and `APP_LOADED_QUERY` with local refcounting plus firmware lookup/start/shutdown commands;
- plain `SEND_CMD`;
- 32-bit-address and 64-bit-address modfd send paths for **contiguous single-run external dma-bufs**, with sglist metadata and cleanup of transient in-buffer edits;
- `GET_QSEOS_VERSION` returning the legacy `0x14` userspace interface version;
- QSEE phase-2-oriented incomplete/listener handling: wakeup of the registered listener, waiting for its response, listener-response SCM, and continuation of a listener-blocked request;
- explicit `-EOPNOTSUPP` for PFK/ICE/CE, bus scaling/performance, external ELF, secure services/RPMB, QTEEC, MDTP and other recognized but deliberately unsupported ioctls; unknown ioctl numbers return `-ENOTTY`.

## Deliberately not implemented / stubbed by rejection

These are real limitations, not hidden successes:

1. **Compat ioctls are not implemented.** `compat_ioctl` currently returns `-ENOTTY` for every call. The exact 32-bit layout translation remains a required follow-up. Native AArch64 userspace is the only supported caller in this milestone.
2. **Legacy `/dev/ion` is not implemented.** The qseecom ioctls accept dma-buf fds regardless of origin and the three reserved-CMA dma-buf heaps exist, but there is no legacy ION frontend or heap-id mask ABI. If stock qseecomd/libQSEEComAPI requires `/dev/ion`, this milestone is not sufficient.
3. **External ELF loading/unloading is rejected.** Commonlib loading from firmware files is also not implemented. On this target the DT evidence says `qcom,commonlib64-loaded-by-uefi`; whether all required TAs are 64-bit and whether cmnlib/cmnlib64 state is sufficient must be proven on stock.
4. **QTEEC ioctls 30-33 are rejected.** They were outside the requested first daemon/listener milestone.
5. **RPMB/secure-service commands, UFS SG backend, key creation/wipe/update, CE pipe data, ICE and PFK/FBE operations are rejected.** No storage or wrapped-key capability is advertised.
6. **Only contiguous imported dma-bufs are accepted.** Multi-entry/non-contiguous SG layouts are rejected instead of implementing the full legacy whitelist/SG version-2 relocation behavior.
7. **No subsystem restart, socinfo, msm-bus or clock voting implementation.** The runtime DT has `qcom,no-clock-support`, so probe does not require clocks; a DT that requests bus scaling currently has no implementation.
8. **The keymaster/keymaste vendor special case is not preserved.** The 4.19 driver avoided unloading keymaster in some paths; this implementation uses normal refcounted unload semantics. This must be reviewed before real Keymaster testing.
9. **No host mock/offline ioctl harness was written in this milestone.** Verification is compile/link/symbol/patch validation only; there has been no runtime execution.

## Important correctness and ABI notes

- The imported userspace dma-buf must map as one physically contiguous DMA run. This is stricter than legacy ION but intentionally fail-closed for the first milestone.
- `dma_buf_get_flags()` in this 5.15 tree returns success even when an exporter has no `get_flags` op; therefore secure-bit rejection is reliable for the new r47 heap exporter path but cannot prove the security metadata of arbitrary third-party dma-bufs. Secure ION flags are not meaningfully available without the legacy ION frontend.
- CPU/cache ownership is tracked per imported buffer: CPU access is ended before firmware use and re-acquired before CPU reads. This still needs runtime validation against the actual exporters and firmware memory contract.
- The QSEE version and whitelist feature are queried at probe. The code supports pre-`QSEE_VERSION_40` 32-bit wire structures and the expected 64-bit structures, but only the stock firmware can establish which path is actually exercised.
- The implemented reentrancy path is a simplified faithful subset. It handles `INCOMPLETE`, listener wakeup/response, and `BLOCKED_ON_LISTENER` continuation, but it does not reproduce every vendor race/deferred-unregister/deferred-unload kthread behavior.
- Listener unregister and TA unload are performed synchronously in release/ioctl rather than through the vendor pending-list kthreads. This is simpler and compiles, but corner-case behavior under concurrent blocked clients is not yet proven.

## Device-tree follow-up still required

The runtime embedded DT already contains `/soc/qseecom@82400000`, `qseecom_region`, `qseecom_ta_region`, and the three `qcom,msm-ion` heap child phandles, so no DTB change was made in this milestone. It still lacks the SCM platform node required by mainline `qcom_scm` probe:

```dts
/firmware/scm {
    compatible = "qcom,scm-sm8250", "qcom,scm";
};
```

This is a mandatory follow-up patch in the DT source or patch layer that actually feeds the boot image. `qcom,scm-sm8250` is not in the current 5.15 `qcom_scm_dt_match` table; the generic `"qcom,scm"` fallback must match. Without this node `qcom_scm_is_available()` remains false and QSEECOM probe will keep deferring. Review download-mode defaults and shutdown behavior before runtime.

## Precise next step for r47 runtime

Before any device boot attempt:

1. Add/review the SCM DT node in the actual boot-image DT source or overlay/patch layer.
2. Freeze the real PEDM00 qseecomd/libQSEEComAPI ABI: ELF class, ioctl numbers, whether `/dev/ion` or `/dev/dma_heap/*` is used, listener IDs, and exact first transaction ordering.
3. Decide and implement the missing allocation frontend (`/dev/ion` compatibility or dma_heap userspace transition) from that evidence.
4. Implement proper compat decoding if any required caller is 32-bit.
5. Only then run the reviewed runtime ladder: confirm SCM probe/convention, bridge enable/register success, exact three registered ranges, `/dev/qseecom` node creation/label/permissions, and an authorized open/version ioctl.

No adb, fastboot, device access, flash, push, module install, or commit in the main repository was performed.
