# PEDM00 / OP4E5D QSEE and Keymaster ABI review

Date: 2026-12-01  
Scope: read-only review for the r47 Linux 5.15 port. No image was built and no device state was changed.

## Findings at a glance

- Device checked through the read-only nested ADB bridge: `PEDM00 / OP4E5D`, Android 17, SDK 37, fingerprint `OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e:user/release-keys`. Its vendor fingerprint is the same Android 12 `qti/kona/kona` build recorded in `fx3_device_analysis/vendor_meta/build.prop` (SDK 30, incremental `1783665270043`).
- The local port-ROM vendor tree and the mounted device `/vendor` have matching SHA-256 for the inspected daemons, QSEE services/libraries, init rc files and VINTF manifest. This ties the inspected userspace to the device's current vendor partition for these files.
- QSEE userspace exposes the legacy `/dev/qseecom` ioctl API. `libQSEEComAPI.so` exists in ARM32 and AArch64 builds. The ARM32 API has direct `libion.so` dependency and legacy ION strings; the ARM64 API also has this dependency. The Keymaster support library directly imports QSEECom APIs and has `keymaster`, `keymaster64`, and `sp_keymaster` TA-name strings.
- qseecomd and the QSEE HIDL service are separate processes. `vendor.qseecomd` waits for `/dev/qseecom`; `qseecom-service` publishes `vendor.qti.hardware.qseecom@1.0::IQSEECom/default`. Android Keymaster 4.1 is HIDL. The Android 17 live observation from r46 found `android.security.compat.IKeystoreCompatService`, but did not find the keystore2 AIDL service or KeyMint AIDL device. This is not evidence that the Keymaster HIDL service itself completed a successful transaction.
- No live syscall/ioctl trace was captured. The request numbers below are the source UAPI's exact encodings and are mapped to exported API methods and ELF error strings; runtime invocation of each request remains unverified. Do not treat a method name or an error string as proof that the request ran.

## Sources and artifact hashes

Source vendor root: `/home/bruce/coloros_port/build/portrom/images/vendor`. Device identity and selected remote hashes were read with nested ADB (`192.168.144.228:5555` bridge, inner serial `7f95dee9`). No binaries were pulled from the phone; the static ELF and text evidence already in this review directory is derived from the local port-ROM vendor tree. Proprietary ELF copies under `vendor/` and any extracted vendor payloads must not be committed. Text reports/manifests and ELF metadata/string listings may be committed.

All remote/local hashes below matched byte-for-byte:

| Artifact | SHA-256 |
|---|---|
| `bin/qseecomd` | `cfd943f933885891b3f858a56810604895b0a4b0c3b8d2ee1923070dd1d95988` |
| `bin/keymasterd` | `d6c85e8f3fd53b0bba7482d86b6ee335fa719045ac9943bc4e016d24b9048585` |
| `bin/hw/vendor.qti.hardware.qseecom@1.0-service` | `af035ebbfc687d101510020ca2614687cd55854c6e2c03a8b7dbaf20352984c6` |
| `bin/hw/android.hardware.keymaster@4.0-service-qti` | `fd2597901ab5686d2f55c876bfb39fe18059c5f793fab58c735c64ba270fb3db` |
| `bin/hw/android.hardware.keymaster@4.1-service-qti` | `8937ce65e634d26d57d529ac1e8375735085d6bca58d2be95de3a582f51f9a02` |
| `lib64/libQSEEComAPI.so` | `561ffea5839bd732eaa0729ec96232793f7a47f93d68a72a7dc2ac4a75ecf203` |
| `lib/libQSEEComAPI.so` | `2476746a4040879736b12bdb19cf2ff6e09d7e3a73d6a16cffe6e0331e56f14e` |
| `lib64/vendor.qti.hardware.qseecom@1.0.so` | `c7a44495c6818b14d9778480a3c2a85d033002182e615f76f2b75a1bf3bc371c` |
| `lib64/hw/vendor.qti.hardware.qseecom@1.0-impl.so` | `9f2dbb65ba5b0f5e7d96057087c074426b54c36098b250701765e2e62d8702a1` |
| `etc/init/qseecomd.rc` | `baae5cd3a786819cc931058a92d9fa72fb3728a0989defd1c7eea5612904769f` |
| `etc/init/vendor.qti.hardware.qseecom@1.0-service.rc` | `fe3a6b4c1fbd70e60f8688be4f580f08ab3bb7949189aabea0750db5d001db79` |
| `etc/init/keymasterd.rc` | `4197f2249d6ff840596a6525e1fbcc852ed689130cc0dadd9e59bf45e8b790da` |
| `etc/init/android.hardware.keymaster@4.1-service-qti.rc` | `3da2bc55b1929b6bcfa6daeb0f472dcae34c5804ed259c5746c25a2daf9c46f1` |
| `etc/vintf/manifest.xml` | `16e211ca31c280112fb26db68d6dcf290dab303afd8084318145c961a1250474` |

Other inspected ELF hashes are the 12-hex prefixes used in `evidence/` filenames: Keymaster 4.0 StrongBox service `6cd6794df0492472f95aad9454ef3ad1fe966873c440e34dabfe4bdeb6c4752e`, `vendor.qti.hardware.qseecom@1.0-impl.so` `9f2dbb65ba5b`, interface library `c7a44495c681`, ARM32 `libion.so` `79799d63`, ARM64 `libion.so` `a9210be8`, ARM32 `libdmabufheap.so` `b40e599a`, ARM64 `libdmabufheap.so` `8cbb40a7`, `libqtikeymaster4.so` `96750312`, `libkeymasterdeviceutils.so` `b4a8585f`, `libkeymasterutils.so` `8d92872b`, and `libkeymasterprovision.so` `3173eae9`. These extra hashes are local-tree hashes; no device-side comparison was made for them. The regular Keymaster 4.0 service hash is in the matching-hash table above.

ELF metadata and dynamic dependencies are recorded in `evidence/*.readelf.txt`; printable strings are in `evidence/*.strings.txt`. Highlights:

| ELF | Class / machine / interpreter | Relevant direct dependencies or imports |
|---|---|---|
| `qseecomd` | ELF64 / AArch64 / `/system/bin/linker64` | `libQSEEComAPI.so`, `libdrmfs.so`, libcutils, libutils, liblog |
| `libQSEEComAPI.so` ARM64 | ELF64 / AArch64 / shared object | `libion.so`, libcutils, libutils, liblog; imports `ioctl` |
| `libQSEEComAPI.so` ARM32 | ELF32 / ARM / shared object | `libion.so`, libcutils, libutils, liblog; imports `ioctl` |
| QSEE HAL service | ELF64 / AArch64 / `/system/bin/linker64` | `libQSEEComAPI.so`, QSEE HIDL implementation/interface libs |
| QSEE HAL impl | ELF64 / AArch64 / shared object | `libQSEEComAPI.so`, `libhidlmemory.so`, QSEE HIDL interface |
| Keymaster 4.0 service | ELF64 / AArch64 / `/system/bin/linker64` | HIDL Keymaster 4.0, `libqtikeymaster4.so` |
| Keymaster 4.0 StrongBox service | ELF64 / AArch64 / `/system/bin/linker64` | HIDL Keymaster 4.0, `libqtikeymaster4.so` |
| Keymaster 4.1 service | ELF64 / AArch64 / `/system/bin/linker64` | `libqtikeymaster4.so`, HIDL Keymaster 4.0 and 4.1 |
| `libkeymasterdeviceutils.so` | ELF64 / AArch64 / shared object | `libQSEEComAPI.so`, `libion.so`, `libspcom.so`; references `QSEECom_start_app`, `QSEECom_send_cmd`, and `QSEECom_send_modified_cmd_64` |

The two QSEE API libraries export corresponding methods including start/shutdown app, listener register/unregister, send command, modified command (including `_64`), receive/respond, modified response (including `_64`), service command, app-load query, external ELF, and key-management calls. This is evidence of client ABI surface, not proof that every operation is used during boot.

Imported-symbol scan of the inspected QSEE/Keymaster ELF set found `ioctl` in `libQSEEComAPI` and `libdmabufheap`, `ion_open`/`ion_alloc_fd`/`ion_close` in the QSEE and Keymaster memory clients, the `QSEECom_*` imports listed above, and `spcom_*` calls in `libkeymasterdeviceutils.so`. No direct userspace SMC, `smcinvoke`, or `sg*` symbol import was found in qseecomd or the inspected QSEE client libraries. This cannot exclude syscalls hidden in a transitive library or implementation reachable by a different path.

## Init, VINTF and service names

| Role | Exact service / instance | Evidence |
|---|---|---|
| QSEE daemon | init service `vendor.qseecomd`, executable `/vendor/bin/qseecomd` | `etc/init/qseecomd.rc`: `on init` waits for `/dev/qseecom`, then starts service; class `core`, user/group `root` |
| QSEE HAL | init service `qseecom-service`, executable `/vendor/bin/hw/vendor.qti.hardware.qseecom@1.0-service` | rc starts on init; class `hal`, user `system`, groups `system drmrpc`; VINTF HIDL `vendor.qti.hardware.qseecom@1.0::IQSEECom/default` |
| Keymaster 4.1 HAL | init service `vendor.keymaster-4-1`, executable `/vendor/bin/hw/android.hardware.keymaster@4.1-service-qti` | class `early_hal`, user `system`, groups `system drmrpc`; VINTF `android.hardware.keymaster@4.1::IKeymasterDevice/default` |
| Keymaster daemon | init service `vendor.keymasterd`, executable `/vendor/bin/keymasterd` | starts on `late-fs`, class `core`, user/group `system`; no corresponding VINTF HAL declaration in the inspected manifest |

The image also contains Keymaster 4.0 regular and StrongBox service binaries, but the inspected top-level manifest declares Keymaster 4.1/default. A Keymaster 4.0 service rc was not found in the enumerated init files. Android 17 r46 runtime evidence reports `vendor.keymaster-4-1=running`, absent `android.system.keystore2.IKeystoreService/default` and `android.hardware.security.keymint.IKeyMintDevice/default`, plus `android.security.compat.IKeystoreCompatService` in service listing. The live observation does not establish whether a Keymaster 4.1 HIDL transaction succeeds.

## `/dev` usage evidence

ELF evidence is strongest for legacy ION: both `libQSEEComAPI` variants need `libion.so`; the QSEE API strings include `Cannot open ION device`, `ion_alloc_fd`, `ion_alloc`, `/dev/qseecom`, and the Keymaster utility uses `km_ION_memalloc`. The mounted PEDM00 device read-only node inventory showed `/dev/ion` (major/minor 10:62), `/dev/dma_heap/system`, `/dev/smcinvoke` (234:0), and `/dev/sg0` through `/dev/sg8`. Node existence does not prove which process opens a node.

No `/dev/dma_heap/*` path, `/dev/smcinvoke`, or `/dev/sg*` reference was identified in qseecomd or `libQSEEComAPI` strings. The `libdmabufheap.so` libraries contain `/dev/dma_heap/`, but that library's presence in the vendor image is not evidence qseecomd or Keymaster invokes it. The Keymaster support library also references `libspcom.so`; any SPCOM path is separate from the QSEE ioctl contract. Process-specific open/ioctl tracing is still needed to prove actual fd use and the runtime request subset.

## UAPI ioctl and structure table

Definitions were compared against `/home/bruce/android_kernel_oneplus_sm8250/include/uapi/linux/qseecom.h` and `drivers/misc/compat_qseecom.h`. Magic is `0x97`; directions and encoded size are part of the request value. Sizes below are the ABI struct sizes implied by those definitions on ARM64 and compat ARM32. API method names/strings link the public operations to these command families, but no execution trace was collected.

Legend: **Header** = exact request and structure in checked-in source; **ELF-linked** = matching public method/error strings found in both architecture libraries; **Runtime unknown** = no live ioctl trace proving the request was issued. ELF-linked does not mean the request was observed executing.

| Nr | Encoded request (ARM64 / ARM32 compat) | Request / direction | Argument structure, ARM64 / ARM32 | Evidence/status |
|---:|---|---|---|---|
| 1 | `0xc0189701` / `0xc0109701` | `_IOWR` register_listener | 24 / 16 bytes: listener id, ION fd, user VA, shared-buffer size | Header; `QSEECom_register_listener` ELF-linked; runtime unknown |
| 2 | `0x00009702` / `0x00009702` | `_IO` unregister_listener | none | Header; `QSEECom_unregister_listener` ELF-linked; runtime unknown |
| 3 | `0xc0209703` / `0xc0109703` | `_IOWR` send_cmd | 32 / 16 bytes: request VA/length and response VA/length | Header; `QSEECom_send_cmd` ELF-linked; runtime unknown |
| 4 | `0xc0409704` / `0xc0309704` | `_IOWR` send_modfd_cmd | 64 / 48 bytes: request/response VA+length, four `{fd,offset}` entries | Header; `QSEECom_send_modified_cmd` ELF-linked; runtime unknown |
| 5 | `0x00009705` / `0x00009705` | `_IO` receive | none | Header; `QSEECom_receive_req` ELF-linked; runtime unknown |
| 6 | `0x00009706` / `0x00009706` | `_IO` send_resp | none | Header; `QSEECom_send_resp` ELF-linked; runtime unknown |
| 7 | `0xc0509707` / `0xc0509707` | `_IOWR` load_img | 80 / 80 bytes: MDT length, image length, fd, 64-byte TA name, architecture, output app id | Header; `QSEECom_start_app` / `start_app_V2` ELF-linked; runtime unknown |
| 8 | `0xc0189708` / `0xc00c9708` | `_IOWR` set_sb_mem_param | 24 / 12 bytes: fd, user VA, size | Header; corresponding error string in ELF; runtime unknown |
| 9 | `0x00009709` / `0x00009709` | `_IO` unload_app | none | Header; `QSEECom_shutdown_app` ELF-linked; runtime unknown |
| 10 | `0xc004970a` / `0xc004970a` | `_IOWR` qseos_version | 4 / 4 bytes | Header; version-related API strings; runtime unknown |
| 13 | `0xc050970d` / `0xc050970d` | `_IOWR` load_external_elf | 80 / 80 bytes, same layout as #7 | Header; `QSEECom_load_external_elf` ELF-linked; runtime unknown |
| 14 | `0x0000970e` / `0x0000970e` | `_IO` unload_external_elf | none | Header; `QSEECom_unload_external_elf` ELF-linked; runtime unknown |
| 15 | `0xc048970f` / `0xc048970f` | `_IOWR` app_load_query | 72 / 72 bytes: 64-byte name, app id, architecture | Header; `QSEECom_app_load_query` ELF-linked; runtime unknown |
| 16 | `0xc0289710` / `0xc0149710` | `_IOWR` send_svc_cmd | 40 / 20 bytes: command id and request/response pointer-length pairs | Header; `QSEECom_send_service_cmd` ELF-linked; runtime unknown |
| 21 | `0xc0309715` / `0xc0289715` | `_IOWR` send_modfd_listener_resp | 48 / 40 bytes: response VA/length and four `{fd,offset}` entries | Header; modified response API/error strings ELF-linked; runtime unknown |
| 35 | `0xc0409723` / `0xc0309723` | `_IOWR` send_modfd_cmd_64 | 64 / 48 bytes, same layout as #4 | Header; `_64` modified-command API and error string ELF-linked; runtime unknown |
| 36 | `0xc0309724` / `0xc0289724` | `_IOWR` send_modfd_listener_resp_64 | 48 / 40 bytes, same layout as #21 | Header; `_64` modified-response API and error string ELF-linked; runtime unknown |

Also present in the header but outside the requested initial set: #11/#12 performance, #17–20 key management/partition query, #23 bus scaling, #24 user-info, #30–34 QTEEC/MDTP, and #40–44 crypto-engine/ICE. Do not infer these are needed by the first daemon milestone solely because matching API exports exist.

### Listener and buffer contract

- Listener registration #1 binds a 32-bit service/listener id and fd-backed shared memory to a userspace virtual address and byte size. The ARM64 and compat structures differ in pointer width, field alignment, and encoded ioctl-size; the compat request cannot be passed to a native handler unchanged. The target is ARM64 kernel + 64-bit qseecomd/HAL/Keymaster processes, but the vendor also ships 32-bit clients/libraries, so compat support is part of the userspace-facing vendor ABI.
- #2 unregisters the listener without an ioctl argument. #5 blocks for a secure-world request, #6 returns a userspace listener response. Modified response #21/#36 carries response VA/length plus up to four fd/offset substitutions.
- #3 carries plain request and response userspace pointers and byte lengths. #4/#35 add four signed fd / unsigned command-buffer-offset slots for fd-backed memory substitution. Preserve fd lifetime, bounds, alignment, request/response overlap validation and offset arithmetic; do not treat an fd as a physical address.
- #7/#13 carry an ION fd and lengths for the MDT plus image segments, a NUL-terminated name in a 64-byte field, caller-selected app architecture, and returned app id. #8 associates an fd, user VA, and size with a shared buffer. #15 checks loaded app name and returns app id/architecture. #10 returns the QSEOS version. Keep the distinct app ELF architecture field independent of process bitness and kernel/SMC convention.
- The public API indicates TA path construction using `"%s/%s.mdt"`; exact runtime search root, loaded TA names, file access result and secure authentication were not recovered. `keymaster`, `keymaster64`, and `sp_keymaster` are visible in Keymaster utility strings. Treat these as candidate TA names, not proof that each is loaded on the checked boot.

## 32/64-bit compatibility matrix

| Layer | 32-bit | 64-bit | r47 requirement |
|---|---|---|---|
| Userspace | ARM32 `libQSEEComAPI.so` | AArch64 daemons/HAL and ARM64 `libQSEEComAPI.so` | Keep native and compat layouts and ioctl request encodings. |
| Pointers | 32-bit user pointers, compat `long`/`ulong` are 32-bit | 64-bit user pointers; pointer padding affects structures such as service command | Use `compat_ptr()` and explicit decode/copyback. Never reinterpret user pointer as physical or secure address. |
| `fd_info` | 32-bit fd and offset; four entries | 32-bit fd and offset; four entries | Preserve signed fd, unsigned offset, count=4 and checked overflow/length. |
| Load image | Compat/native structs both 80 bytes in this header | Native struct 80 bytes | Keep field order and fixed 64-byte app-name; preserve `app_arch` and output id. |
| Modified request | #4/#35 compat size 48 | #4/#35 native size 64 | Implement both encodings; #35 is not interchangeable with #4 because the ioctl nr differs. |
| Modified listener response | #21/#36 compat size 40 | #21/#36 native size 48 | Implement both encodings and maintain listener wait/response semantics. |
| Kernel/firmware calling convention | Not determined by client ELF width | Not determined by client ELF width | Keep ARM64 kernel, client ABI, TA architecture, and SCM SMC convention separate. |

## Required r47 behavior and first milestone exclusions

### Must preserve for the qseecomd/listener milestone

1. Exact QSEECOM magic, ioctl number, direction and `_IOC_SIZE` encoding for the native and compat forms in the table. Keep request #4/#35 and #21/#36 distinct.
2. `/dev/qseecom` open/readiness semantics expected by init. The daemon's rc waits for the node before service start; a prematurely published node or startup-success stub would break this dependency.
3. Listener registration, per-open/session ownership, listener id, fd reference, userspace VA and shared-buffer length semantics; blocking receive and wake/unregister/release behavior; response delivery and fd cleanup. Preserve the mapped buffer lifetime across secure-world call and listener callback.
4. Plain send command plus the fd-modified command and modified listener response paths represented by API methods. Maintain per-buffer fd/offset replacement and length validation without truncating 64-bit user pointers.
5. TA load/query/unload path using MDT/image lengths, caller name, architecture, fd and returned app id. Preserve signed firmware inputs and the required load order; do not synthesize successful load/query responses.
6. Native ARM64 and 32-bit compat userspace, including explicit compat structure conversion and output copyback. Ship a 64-bit kernel implementation while still accepting the vendor's ARM32 shared library ABI.
7. SCM transport, QSEE response values, busy/retry behavior, shared-memory bridge/allocator prerequisites and correct buffer cache/lifetime handling must be valid before advertising the device as ready. UAPI compatibility alone does not establish a valid TEE transport.

### Can be rejected or deferred for the first milestone

- Optional key-management ioctls #17–20/#24, performance/bus-frequency control, QTEEC #30–33, MDTP #34, CE/ICE #40–44, and external ELF #13/#14 unless a bounded stock trace or the minimal boot path proves they are required.
- 32-bit TA execution, ARM32 kernel, SMC32 convention, arbitrary scatter-gather, secure/VMID allocation flags, unobserved allocator variants, and unrelated secure applications. The caller ELF compatibility requirement does not imply support for every TA architecture.
- Keymaster transaction correctness, KeyMint AIDL, keystore2 AIDL availability, wrapped-key/ICE/UFS and full Android boot acceptance. These are later milestones with independent firmware and storage gates.
- Unknown ioctl numbers should return `-ENOTTY`; recognized but deliberately unimplemented commands may return `-EOPNOTSUPP`. Do not return success with fabricated outputs.

## Open questions

1. No syscall trace establishes the exact requests/ordering or which API methods run during qseecomd startup. Capture a bounded, unmodified stock `open/ioctl/mmap/close` trace before freezing the minimum command set.
2. Listener ids, listener shared-buffer sizes, callback sequence, number of listeners and the first required receive/respond transaction are not resolved from ELF strings alone.
3. TA search directories, full loaded TA set, file hashes, MDT segment layout, app architecture values, commonlib dependencies and secure-world authentication outcome remain unknown.
4. Device node inventory proves `/dev/ion`, `/dev/dma_heap/system`, `/dev/smcinvoke` and `/dev/sg*` exist, not which exact daemon/HAL opens them. Need process-specific fd/open evidence. Absence of a string in one ELF cannot exclude an indirect library path.
5. Although matching file hashes strongly confirm the selected vendor files are from the local port-ROM base, the mounted Android 17 runtime may apply additional overlays/odm files; full partition identity and whole-tree equivalence were not checked.
6. Keymaster 4.1 service is declared and starts by init, but live successful registration/transaction, Keymaster TA load and Android 17 keystore compatibility were not established.

## Evidence index

- `evidence/*.readelf.txt`: ELF header, interpreter, dynamic dependencies and symbols.
- `evidence/*.strings.txt`: printable strings and API/TA/device path names.
- `vendor/qseecomd.rc`: local text copy of the daemon init rc; other rc/VINTF content is quoted/recorded in this report and can be rehashed from the local vendor tree.
- Kernel ABI source: `/home/bruce/android_kernel_oneplus_sm8250/include/uapi/linux/qseecom.h` and `/home/bruce/android_kernel_oneplus_sm8250/drivers/misc/compat_qseecom.h`.
- Device read-only identity/hash observations: nested ADB bridge through host serial `192.168.144.228:5555`, inner serial `7f95dee9`. This report contains hashes only, not pulled proprietary binaries.
