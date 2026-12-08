# Operator runbook

Use only in the coordinator's approved read-only observation window. Preserve the existing cable, source, display state and other conditions. Do not trigger charging telemetry or any other bus transaction.

## 1. Host preflight

Run this first from the task worktree. It makes no ADB call.

```sh
python3 fx3_device_analysis/geni-sameboot-capture-20261208/collect.py preflight
```

Use Python 3.11+, the pinned local files under /home/bruce/kernel_build, and an existing direct USB ADB connection for later arms. The device must be the expected boot-28. Do not change the boot or slot to satisfy the gate. Locate any separately approved same-boot image attribution record. Its source must tie the exact boot, base DTB, vendor and DTBO digests to the same boot ID, serial and slot. Never substitute a local reference, running release, rebuilt tree or stock overlay for this record.

On the host only, choose a new private parent and new output paths.

```sh
CAPTURE=fx3_device_analysis/geni-sameboot-capture-20261208
EVIDENCE=/absolute/host/path/approved-geni-run
mkdir -m 700 "$EVIDENCE"
```

Use an existing ADB server and one authorized USB Find X3. The collector enumerates once per arm, checks 7f95dee9 PEDM00/OP4E5D and pins the transport ID. It issues no connect, restart or root command. A bridge or network transport is outside this script's supported path.

## 2. Arm S, ordinary shell

```sh
python3 "$CAPTURE/collect.py" shell --output "$EVIDENCE/S"
```

1. Verify the host STOP markers and local baseline hashes.
2. Use one host ADB enumeration and one streamed shell session with UID 2000.
3. Record UTC and device-uptime anchors, boot ID, slot, build, SELinux, cmdline and bootconfig.
4. Capture live OF properties and referenced nodes, controller/adapter/client and binding inventory, supplier links, dmesg, modules, deferred status, SMB5 owner and two passive IRQ/PM samples.
5. Verify ending device identity and seal raw stdout/stderr and the first-outcome receipt.

Retain permission failures. They can be resolved in the approved P arm.

## 3. Arm P, separate authorization on the same boot

The coordinator reviews the sealed S receipt and prepares P-approval.json as specified in the [evidence schema](EVIDENCE_SCHEMA.md). Use existing-root for an already privileged transport. Use su-c only if the separately approved existing launcher has been verified noninteractive and free of writes or service/policy changes. If privilege would require device mutation, leave the datum open. Never run adb root.

```sh
python3 "$CAPTURE/collect.py" privileged --shell "$EVIDENCE/S" \
  --approval "$EVIDENCE/P-approval.json" --output "$EVIDENCE/P"
```

The host rechecks STOP, baseline, S receipt/files and approval before transport. The P text session repeats identity, effective OF, device links and privileged dmesg/deferred reads, then samples passive clock counters, pin ownership, ICC/OPP/DMAengine, IRQs and runtime PM. It lists pstore and filters /proc/kallsyms to read-only GENI symbol names and types with addresses removed. It samples passively without attempting bus transfers.

The next shell uses read-only dd of /sys/firmware/fdt to stdout. If separately selected in the approval, it streams the 64 MiB oplusreserve5 snapshot, restricted to /dev/block/sdf17 after alias and block-device validation. Each binary stream independently checks same UID, boot ID, slot and serial before and after, with markers on stderr. Files are created only on the host. There are no other block reads, device file outputs or tmpfs use.

## 4. Combined review, host only

```sh
python3 "$CAPTURE/collect.py" review --shell "$EVIDENCE/S" \
  --privileged "$EVIDENCE/P" --attestation "$EVIDENCE/image-attestation.json" \
  --output "$EVIDENCE/review.json"
```

Omit P or attestation when unavailable to obtain the gap report. A STOP receipt in S remains the first outcome and precludes P. A partial P receipt is preserved and cannot establish any missing datum. Resolve numeric adapter IDs by controller parent; use Linux IRQ action names to map each controller's virq. Compare the raw live FDT and supplier links with actual binding, runtime pin/clock/ICC/OPP and PM evidence. Missing child links require a recorded deferred/probe reason to answer why. Confirm dmesg covers boot start and review errors around both bus addresses. Do not promote clock references, idle PM counts, an adapter bind, or a generic DMA capability message to successful hardware transfer evidence.

## STOP conditions and preservation

- **Host and authority** — existing STOP marker, missing/wrong baseline file, existing output location, ambiguous/offline/wrong transport, or missing/changed S receipt or separate P approval. A forbidden action needed for any read is a STOP for that datum.
- **Identity and transport** — wrong serial/model/device, kernel, privilege, Enforcing status or boot completion. Missing/changed boot ID or slot, lost transport, timeout, incomplete protocol or raw binary, fatal kernel log, changed SMB5 owner or unexpected charging/GENI module. Preserve the first attempt and do not retry.
- **Evidence gate** — live DT index mismatch or absence, missing or inconsistent boot/vendor/base DTB/DTBO attribution, raw same-boot FDT unavailable or wrong, controller or I²C parent/binding mismatch, unknown client state or reason, missing dmesg start, missing required resources or unobserved IRQ/PM/transfer mode. Shell permissions alone are resolved after approved P; absent in both arms stays UNVERIFIED and stops the datum. Never substitute the stock DTBO reference for a live read.
- **Forbidden changes** — no partition writes, /data writes, device tmpfs files, service or SELinux changes, module insertion/removal, binding/unbinding, clock/IRQ/trace controls, register access, i2cdetect, forced runtime PM, boot/reboot/flash, or slot/vbmeta changes.
- **First outcome** — keep raw S/P stdout and stderr, receipts, hashes and operator notes. Use the existing STOP lifecycle and document cause before any authorized clearance. Restrict optional reserve5 and logs to the reviewed host and coordinator.

**Rollback** — End the read-only session and leave the baseline, connection and slot as observed. If an unrelated fault intervenes, preserve first host evidence and hand back to the coordinator. Stock #155 recovery remains an independently authorized operator action. [Device authorization](../DEVICE_AUTHORIZATION.md:21)
