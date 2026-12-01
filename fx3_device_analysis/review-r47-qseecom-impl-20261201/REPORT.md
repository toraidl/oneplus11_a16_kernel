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
