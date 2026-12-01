/*
 * E2c rung-U device integration contract (NOT linked into the initramfs).
 *
 * This file is intentionally a compile-time blocker, not a fake writer. The
 * current E2c ADB core accepts only shell/exec text services and limits a
 * command response to ADB_OUT_MAX=3000. It has neither binary WRTE upload nor
 * per-stream backpressure. Linking a stub that can silently accept writes
 * would be unsafe. See TRANSPORT-PROTOCOL.md for the complete integration.
 */
#error "U device integration is not implemented: ADB binary framing/ACK loop required"

/* Required adapter sequence before removing the #error:
 *
 * 1. enumerate /sys/class/block/*/uevent; require exactly one
 *    DEVTYPE=partition + PARTNAME=oplusreserve5;
 * 2. bind canonical parent path, parent/child st_rdev major:minor, start,
 *    size in 512-byte sectors, parent logical_block_size, boot_id and exact
 *    byte size 67108864; reject unreadable/missing fields;
 * 3. verify primary+backup GPT headers/arrays, CRC32, GPT GUIDs and geometry;
 *    accept the OPPO alias opporeserve5 for kernel PARTNAME=oplusreserve5,
 *    still binding by PARTN/start/size, or remain fail-closed;
 * 4. add a binary ADB stream service with one in-flight WRTE, ACK-driven
 *    continuation, explicit BEGIN/DATA/END framing, contiguous offsets,
 *    CRC32+SHA-256 and exact EOF; no temp file, push or sync service;
 * 5. preimage SHA-256 over exactly 64 MiB; re-read boot/identity immediately
 *    before open; one pwrite(...,4096,0x03fff000); fsync; close/reopen ro;
 *    exact readback; latch STOP on any failure. Never retry.
 */
