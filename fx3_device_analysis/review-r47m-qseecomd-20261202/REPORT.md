# r47m qseecomd startup failure

The strongest diagnosis is **RPMB UFS device discovery fails before any QSEE listener ioctl**. The first fatal operation inferred from the shipped binary is `rpmb_init_service() → rpmb_init() → rpmb_ufs_init()`. With no `/dev/sg0…sg15` entries, the scan returns **−2**. This is the library's explicit return value and corresponds to a missing-device condition. On that path it never opens an SG node, so there is no observed `open()` returning `ENOENT` or an ioctl errno. The daemon's first userspace error line is still missing.

The offline candidate `r47m-sg.img` adds the existing SCSI generic module to the r47m first-stage ramdisk. The QSEE, SCM, kernel Image, UFS, DTB and SELinux inputs are carried over byte-for-byte. The artifact passes the module and payload gates. It has not been booted.

## Run evidence

The existing post capture came from the 8T bridge on `192.168.144.228:5555`. Nested USB ADB identified `7f95dee9` as PEDM00/OP4E5D on stock `4.19.325-perf+`. The staged script had already finished, including SELinux restoration. This investigation only read the device identities and pulled existing capture files.

The capture is the custom 2 MiB FX3E4LG1 tail at 62 MiB in the 64 MiB reserve5 post image. The format-aware parser validates boot magic `0x46583345049e8268`, 510 current blocks, 4,959 framed records, and zero recorded sequence gaps or losses. The pulled tail and marker match the staged SHA-256 and the tail also matches the original local run capture. The banner in this tail is r47m `#8 SMP PREEMPT Tue Dec 1 23:40:48 CST 2026`.

| Time | Observation |
|---|---|
| 0.956 s | QTEE bridge reported `enabled=1 pool=1`. |
| 1.103 s | SCSI discovered UFS well-known LUN 49476 (`0xc144`, RPMB). The block SCSI generic (`bsg`) driver was present. |
| 1.787 s | QSEE probe reported `QSEE version=0x1402000 whitelist=1 reentrancy=2`. |
| 4.680–4.684 s | Init's wait for `/dev/qseecom` took 0 ms and it started PID 413. |
| 4.888 s | Init recorded PID 413 exiting with status 255. The active tail contains no first listener-registration SCM marker. |
| 6, 13, 25 s | Collector saw both device nodes, `vendor.qseecomd=restarting` and QSEE HAL, Keymaster 4.1, keystore2 and vold running. `sys.boot_completed` was empty. |

The saved logcat starts later and is dominated by ADSP RPC errors. Exit 255 alone cannot distinguish RPMB initialization, SSD initialization or a credential-transition failure. The binary and packed kernel config establish the missing RPMB prerequisite. The parsed tail provides no TA authentication or firmware-load failure for this daemon.

## Shipped startup order

1. `qseecomd` main at ELF VA `0x2334` calls the fatal RPMB hook at `0x2384`, then the fatal SSD hook at `0x23ac`. It changes gid/uid before starting listener threads. A failed RPMB hook returns from main with `-1`, which appears to init as status 255. REA and LLVM disassembly agree on this order.
2. `librpmb.so` runs `rpmb_init_service` at `0x5a70`. `rpmb_init` resolves `/dev/block/bootdevice` and uses the UFS path when it contains `ufshc`. The run had functional UFS and used `/dev/block/bootdevice/by-name` for mounts. Exact daemon readlink output was not captured.
3. The UFS path scans `/dev` for `sg` entries and iterates indexes 0–15. It opens discovered entries with `O_RDWR|O_NONBLOCK` at `0x7028`, asks `SCSI_IOCTL_GET_IDLUN` (`0x5382`) at `0x703c` and compares the low LUN byte against `0x44`. It then issues `UFS_IOCTL_QUERY` (`0x5388`) for device and geometry descriptors. Exhaustion branches to `0x7230`, sets return `-2`, logs it, and propagates the failure to `qseecomd`. The r47m config has `CONFIG_CHR_DEV_SG` disabled and the packed ramdisk has no `sg.ko`. BSG does not supply the path this library enumerates. Stock read-only evidence listed `/dev/sg0` through `/dev/sg8`.
4. Only later does `rpmb_start` call `QSEECom_register_listener` with listener `0x2000` and length 25,600. The SSD init hook opens one of the `ssd` partition paths before `ssd_start` can register `0x3000` with length 20,480. A missing SSD path after RPMB succeeds would be a distinct startup failure.

## QSEE and ION ABI cross-check

- The listener API opens `/dev/qseecom` O_RDWR, issues the ARM64 `GET_QSEOS_VERSION` request `0xc004970a`, allocates/maps shared memory, then issues `REGISTER_LISTENER` `0xc0189701`. The version request copies out `0x14` in both vendor 4.19 and the module. The probe's `0x1402000` is the separate QSEE feature version used by kernel transport.
- The listener allocator uses heap ID 27, mask `0x08000000`, flags `1` (cached), zero alignment, and maps the fd shared R/W. The API path aligns the length to 4 KiB and issues `DMA_BUF_IOCTL_SYNC` on the result. The r47m heap table includes cached fd allocations on ID 27. The TA helper also accepts ID 19, mask `0x00080000`, and the module includes ID 19. ID 26 is the separate user-contiguous heap. Secure allocation flags remain rejected. No such rejection is evidenced for the daemon.
- The port tree has a system `libion.so` stub whose `ion_open` returns `-1`. It also ships a real libion in the VNDK v30 APEX (`d7552b64…`), consistent with vendor `ro.vndk.version=30`. Runtime namespace resolution for this process was not captured. If listener startup reaches ION and fails without opening `/dev/ion`, identify the actual mapped library before changing the allocator.
- Keymaster names `keymaster`, `keymaster64` and `sp_keymaster` come from the Keymaster utility, outside this daemon's fatal pre-listener path. The module sends real secure-world app lookup/load requests and tracks the caller-reported/loaded app architecture separately from the ARM64 daemon. There is no evidence to alter TA names, ELF architecture, bridge behaviour or authentication.

## Candidate and next runtime evidence

The repair is an initramfs packaging change. `sg.ko` registers the SCSI class interface and exposes devices such as the already discovered UFS RPMB LUN under `/dev/sg*`. The SCSI core implements `0x5382` with the same masked LUN encoding as 4.19. The module imports the core `scsi_ioctl`, which forwards vendor requests to the host hook. The exact packaged `ufs_qcom.ko` contains a `0x5388` dispatch in `ufs_qcom_ioctl`; its runtime acceptance of the descriptor queries is unverified.

The next authorized capture should record SG registration and the node that maps to LUN `0xc144`, then collect the first seconds of `QSEECOMD`, `rpmb_ufs`, SSD and `QSEECOMAPI` logs before the ADSP traffic displaces them. Expected checkpoints are RPMB and SSD init success, the first listener registration SCM attempt, a listener request/response, and the daemon still running at 13 and 25 s. Keymaster TA/HAL transactions and keystore2 progress require their own evidence beyond process state. Attribute the run by image SHA and SG module load as the kernel banner is shared with r47m.

If the daemon still exits, the earliest captured error should distinguish SG node access, `0x5382` or `0x5388` failure, SSD partition open, privilege drop, and listener/ION startup. For a subsequent TA/firmware failure, retain its exact TA path, request, return code and secure response before considering a change.

## Evidence

- `evidence/post/` contains raw captures, checksums and parsed output.
- `evidence/qseecomd-rea.json` and the disassembly files record userspace control flow and ioctl arguments.
- `evidence/r47m-control-gate.txt`, `verification.txt`, `payload-readback.txt` and `SHA256SUMS` record the baseline and candidate checks.
