# Find X3 5.15 TLMM read-prefix boundary — 2026-11-29

## Scope and outcome

Device: USB serial 7f95dee9, PEDM00 / OP4E5D, board platform kona, build C.3601857-f47121-f4775e, single boot partition, stock recovery kernel 4.19.325-perf+ #155. Each test used the strict temporary fastboot boot runner, with a 300 s observation ceiling, one-shot FFS read, and stock identity/boot-complete checks.

The controlled prefix arms reused the exact v30h diagnostic module pair and common CPIO payload. Only init module parameters changed; the successful v30h A input image hash is c2694cb5f1eb1fabe7c75f927726866cfe464200f53160b216911ae2f98ff146. The frozen 5.15 Image (0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d), DTB (7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55), cmdline (91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27), helper-original PDC (a0db04dbdb3a1d894b721f1a156489e08c209908abe971ba648f073ad4e12159), module bytes, and ABI were held fixed. Each successful new arm audited 24 modules / 1,057 imports with zero CRC mismatch and zero untracked import.

## Prefix results

| Actual read offsets | Image SHA256 | FFS result | TLMM result | Stock recovery |
|---|---|---|---|---|
| 0..28, first run | aacfdecfb35f700fc7557faf8d6f943781603922343e2db984ca95a96eda1e91 | No reader/capture; no 5.15 trace | Unknown; capture unavailable | ADB normal t=47, stock boot complete t=60 |
| 0..25 | dcb389de4e51841ecb37f5a16600d68315a6f6e75b5c8d93359782e0d36354d9 | 4,194,304-byte DBGC capture, SHA256 9deddc553d02cdf443adb6360998b035cde381730688cff8fe6a323dcafd6b7f | GPIO23/24/25 ctl 0x1/0x3/0x1; all actual/returned input; gpiochip, MSM and Kona probe rc=0 | Stock 4.19, boot complete t=183, runner rc=0 |
| 0..26 | 0cfcdd7ed948afd91108928c08d2dba6ae8191bdd14a743d140e72870135675f | 4,194,304-byte DBGC capture, SHA256 beef39bc2a891135766e3876de305a981c48e34f5a91b55bbfe6099e1a504923 | GPIO26 ctl 0x1; actual/returned input; gpiochip, MSM and Kona probe rc=0 | Stock 4.19, boot complete t=183, runner rc=0 |
| 0..27 | f65e55e3a5f95d46e453235b9f1ddefeeecaa915617e83d993bec6af57baa9b8 | 4,194,304-byte DBGC capture, SHA256 e489f70218aecac04c66c63cd3726e256ab903eba1c3907d1fcaa5988c5d9f0a | GPIO27 ctl 0x1; actual/returned input; gpiochip, MSM and Kona probe rc=0 | Stock 4.19, boot complete t=183, runner rc=0 |
| 0..28, exact-image repeat | aacfdecfb35f700fc7557faf8d6f943781603922343e2db984ca95a96eda1e91 | No reader/capture; no 5.15 trace | Unknown; capture unavailable | Recovery at t=89, empty pstore, reset log says “PM: HARD RESET by PS_HOLD”; stock boot complete t=121, runner rc=98 |

Across all three successful prefix captures, the control direction scan had 181 callbacks; only GPIO8 returned output. Offsets 23 through each tested endpoint were forced to return input, matching the intended cached-direction behavior. These captures verify the 5.15 TLMM/Kona initialization path reaches probe return; they do not establish UDC/gadget acceptance. SMB5 and PDPHY remained unbound and UDC remained absent.

## Interpretation

The reproducible observations are: actual-read prefixes through GPIO27 produced valid captures on three consecutive runs; prefix 0..28 produced no capture twice. The 0..27 success arm skips GPIO28 during the registration scan; the 0..28 arms request an additional actual read. This is an adjacent read-prefix/capture correlation. The 0..28 failures yielded no 5.15 capture, so neither run proves that GPIO28's callback was reached, that GPIO28 is secure-owned, or that a panic occurred. The repeat's Recovery reset line is preserved verbatim, but empty pstore and absent 5.15 reserve5 records leave the failing kernel path unknown.

No single GPIO has been identified as the fault source. Existing static audit evidence finds no target DT reserved mask, gpio-hog, or secure-ownership entry for GPIO0..45; the 4.19 and 5.15 GPIO0..45 mappings match. Do not turn assumed-input return or a broad reserved mask into a production fix. A narrowly targeted change to avoid a specific registration-time read is only a diagnostic direction until a fault-stage trace or target-specific ownership evidence explains why.

## reserve5 evidence

All pre/post dumps were streamed read-only from the host directly from /dev/block/sdf17, with /proc/boot_dmesg sidecars. Reports were generated with fx3_device_analysis/reserve5-tools/README.md procedure and each run's actual ADB identity sidecar.

- Prefix 0..28 first run: post bootcount 1484, slot 4, stock 4.19.325-perf+; active writer extent was bound to the same-boot /proc sidecar. No 5.15 record.
- Prefix 0..25: post bootcounts 1485/1486 in slots 5/6, both stock 4.19.325-perf+; active slot6 writer bound to /proc. No 5.15 record.
- Prefix 0..26: post bootcounts 1487/1488 in slots 7/0, both stock 4.19.325-perf+; active slot0 writer bound to /proc. No 5.15 record.
- Prefix 0..27: post bootcounts 1489/1490 in slots 1/2, both stock 4.19.325-perf+; active slot2 writer bound to /proc. No 5.15 record.
- Prefix 0..28 repeat: post bootcounts 1491/1492 in slots 3/4, both stock 4.19.325-perf+; active slot4 writer bound to /proc. No 5.15 record.

Every analyzer validated the 64 MiB geometry, all eight slot headers, slot mapping N mod 8, and same-boot writer extent where available. Timeout strings beyond the bound active writer extents were classified as stale; they were not attributed to these boots.

## Artifacts and changes

- Diagnostic builders: exp-boot1/build_tlmm_prefix_28_reuse_v30h.py, build_tlmm_prefix_25_reuse_v30h.py, build_tlmm_prefix_26_reuse_v30h.py, and build_tlmm_prefix_27_reuse_v30h.py.
- Candidate image packages and per-image manifests: exp-boot1/candidates/usb-cascade-repair-20261129-v30j-tlmm-read-prefix-0-28/, v30k-tlmm-read-prefix-0-25/, v30l-tlmm-read-prefix-0-26/, and v30m-tlmm-read-prefix-0-27/.
- Per-run logs, captures, identity snapshots, raw reserve5/proc snapshots, parsed TLMM reports, reserve5 reports, and exact STOP archives are under exp-boot1/device-logs/usbfix-tlmm-v30j-prefix-28/, usbfix-tlmm-v30k-prefix-25/, usbfix-tlmm-v30l-prefix-26/, usbfix-tlmm-v30m-prefix-27/, and usbfix-tlmm-v30j-prefix-28-repeat1/.
- fx3_device_analysis/PROGRESS.md has one entry per arm and records hashes and recovery outcomes.

At the time of the initial boundary report, the last no-capture run's STOP marker was intentionally still present at `exp-boot1/device-logs/STOP_ALL_TESTS`; its byte-identical archive is in the repeat1 run directory, SHA256 `e5c35971925e7cb1189567e026925c25e921754e545b689dc890738ae71bec2d`. The later authorized GPIO28 causal pair and current STOP state are recorded below.

## GPIO28 isolated-read causal pair (2026-11-29)

The authorized pair reused the exact v30h diagnostic module pair/common CPIO and frozen Image (`0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d`), DTB (`7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55`), cmdline, helper-original PDC, and reader. Both candidates passed the 24-module / 1,057-import CRC audit with zero mismatches or untracked imports. The paired CPIOs differ only in `init`.

| Arm | Actual reads | Returned cache for offsets >=23 | Image SHA256 | FFS/capture | Stock recovery |
|---|---|---|---|---|---|
| A: singleton GPIO28 | 0..22 and 28 | input | `bebab03d73cf939b66336e5d4df056548dfd342793a67118e29f1cb13544e48a` | no reader/capture | stock 4.19 at t=59s, boot complete, runner exit 98 |
| B: exclude GPIO28 | 0..34 except 28 | input | `06a25e209d21162c13e69b662a9ff5c527865c4fa313e4f527e61615fbb18224` | no reader/capture | stock 4.19 at t=60s, boot complete, runner exit 98 |

Both no-capture outcomes lack a 5.15 trace and do not prove that the selected callback ran, identify a fault, or establish secure ownership. A is compatible with an added-read-path correlation but does not establish sufficiency. B shows that excluding GPIO28 did not restore capture in this 0..34 path; it does not establish GPIO28 necessity because the other read set and ordering differ. The pair therefore does not justify any source-level production fix, direction cache override, or GPIO mask. Do not continue with blind range expansion; any next diagnostic needs a new independent observation that survives the known PS_HOLD reset path.

Both post snapshots validated the 64 MiB reserve5 geometry, every slot header, modulo mapping, and active writer binding. A changed only slot5/count1493; B changed only slot6/count1494. Each active record and `/proc/boot_dmesg` belongs to stock `4.19.325-perf+`; neither post snapshot contains a 5.15 record or fault PC. A/B raw snapshots, sidecars, identity files, runner logs, and reports are under `exp-boot1/device-logs/usbfix-tlmm-v30n-gpio28-only/` and `usbfix-tlmm-v30n-skip-gpio28/`.

The no-capture STOP markers were archived byte-for-byte as `STOP_ALL_TESTS.reviewed-gpio28-causal-pair`, A SHA256 `40d4d617cba6261073f0bbbddb5a565a6771640ee36a9f846146fa25a02b93d9` and B SHA256 `249fa089254bb1f57ea5114be1cf0be4ad7e2eef7d70339dbcc75c93569cdb91`; the root guard was cleared only after stock identity and boot completion checks. Current state is stock PEDM00/OP4E5D, battery 100%, root STOP absent. USB/UDC acceptance remains incomplete.
