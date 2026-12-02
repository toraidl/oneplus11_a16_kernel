# E5m single-run plan after 09:00 Asia/Shanghai

> **HOLD / SUPERSEDED 2026-12-02.**  The E5l reserve5 tail proved that
> the first DRM master bind failed because the display SMMU child
> devices (`qcom,smmu_sde_unsec`/`_sec`) were never created; every
> aspace lookup returned -22 and the error path hit
> `kernel BUG at mm/slub.c:369`.  This E5m image was built before that
> evidence and does not contain the aspace fix, so it would fail SDE
> hw init at the reg-dma allocation.  Do not run it.  The next image is
> the E5n MDP-only build with the targeted population fix; its own
> reviewed test plan replaces this one.  See
> `../e5l-tail-capture-20261202T010807Z/FINDING.md`.

Execute only after stock recovery and approval of this exact image for
one temporary boot. Use one host. Keep E5e GPU on hold. The last STOP
reason was e5l-primary-only-hang. Reconnect and power-cycle physically
as needed, then verify stock before changing the host-side markers.

## Host and ADB key

**Workstation.** Prefer reuse of the authorized 8T key for the existing
image. If transferring it is approved, connect the 8T under its
verified management serial and stream the pair from root into a
private directory outside all repos. Never log the private key. Use a
socket-isolated ADB server with the staged key via ADB_VENDOR_KEYS so
the normal server and default key are preserved. Stop the test server
after capture and remove the temporary copy under the operator's key
handling policy. Run the preflight with this server before rebooting
the X3, including authorization on stock.

```bash
umask 077
keydir=$(mktemp -d)
# Set HOST8T to the verified 8T management serial first.
adb -s "$HOST8T" exec-out su -c 'cat /data/local/tmp/fx3host/.android/adbkey' > "$keydir/adbkey"
adb -s "$HOST8T" exec-out su -c 'cat /data/local/tmp/fx3host/.android/adbkey.pub' > "$keydir/adbkey.pub"
chmod 600 "$keydir/adbkey"
adb pubkey "$keydir/adbkey" | awk '{print $1}' | base64 -d | sha256sum
awk '{print $1}' "$keydir/adbkey.pub" | base64 -d | sha256sum
# Both must equal d0b8bb1d8adb59b143fc3c358a5f7ff863f0ae66d70677c41d097b68e4c1c383.
ADB_VENDOR_KEYS="$keydir/adbkey" adb -P 5039 start-server
```

Use `adb -P 5039` throughout this run. If host USB ownership prevents
the isolated server from claiming the X3, resolve the conflict before
arming. If stock accepts only the workstation key, authorize the staged
server on the stock device before proceeding.

**Workstation public-key alternative.** Supply a public key only to the
existing `../review-adbd-exit-opus-20261201/build-r46.sh` helper build
recipe. Its validated `host-key.h` embeds the Android RSA public
key in `fx3-early-adb`. Rebuild that helper with the same source/NDK
and replace only its E5m ramdisk member through a separate packaging
spec. Keep the E5m wrapper and other members. Read back the new key
hash, check the ramdisk diff, rerun payload/ABI gates and review the
new boot-image SHA before arming. This alternative image is separate
from E5m. Never add a private key to the ramdisk.

**8T OTG.** Stage the exact image and SHA256SUMS on the 8T at
`/data/local/tmp/fx3-r47m-sg` from the workstation. Keep
`HOME=/data/local/tmp/fx3host`, verify the public key hash above and
use the existing adb-ndk binaries under root with their bundled
library path as in the E5l runner. Keep the adb-ndk module disabled.
Use the runner's identity, capture and post-capture flow with the
checklist below. The archived E5l runner retries fastboot boot and
hard-codes the rejected image, so run these reviewed commands with
the E5m image. On 8T skip fastboot getvar, which previously wedged the
client. Pull the entire new run directory to workstation after capture.

## Preflight, arm and boot once

1. Create a new UTC-named evidence directory and verify the image
   against SHA256SUMS. Record local and UTC time, host and tool
   versions, and start a host USB event log covering the transition.
   Verify X3 USB serial `7f95dee9`, model PEDM00, device OP4E5D,
   platform kona, kernel `4.19.325-perf+` and uname -v `#155`,
   `sys.boot_completed=1`. Record build fingerprint, slot,
   verified boot state and stock boot ID. Verify root `su -c id`.
   Abort on ambiguous transport or identity mismatch.
2. Use the established host gate directory
   (`/data/local/tmp/fx3-r47m-sg` on 8T, a dedicated local run base on
   workstation). Preserve a dated copy of the last STOP marker and
   its reason, including the 8T marker if moving hosts. Only after
   approval and successful preflight archive the active STOP and
   create `ALLOW_RUN` containing this run ID and image SHA.
3. Resolve `/dev/block/by-name/oplusreserve5` with stock root.
   Require a size of exactly 67,108,864 bytes. Save a full original
   read with `adb exec-out su -c "cat $BLK"` and hash it. If stock
   policy requires temporary permissive for raw access, record the
   prior state and restore it immediately after capture. Never
   guess a block device on resolution failure. Clear only the last
   2 MiB for the established collector, using stock root
   `dd if=/dev/zero of=$BLK bs=1048576 seek=62 count=2 conv=notrunc`.
   Read the full zero-tail pre-image, verify exact size and all-zero
   last 2 MiB, then hash and preserve it.
4. Reboot stock to bootloader once using serial-targeted ADB.
   Verify the same USB fastboot serial. Consume/remove ALLOW_RUN
   immediately before the sole boot attempt. Run
   `timeout 45 fastboot -s 7f95dee9 boot E5m-mdp-only.img` using
   the verified path and save full output/status. A timeout or
   ambiguous transfer counts as the attempt. Set STOP on failure.
5. For up to 120 seconds after the attempt, poll only the verified
   USB ADB serial with bounded commands. Capture first successful
   5.15 ADB identity and full dmesg immediately, then
   `ls -l /dev/dri /sys/class/drm`, `/proc/cmdline`, module list,
   deferred devices, boot ID and boot_completed. Preserve raw
   dmesg and USB events. Take a second read after
   `FX3COL collector_done` if available in the same boot. Card and
   connector inventory plus stable 5.15 ADB are the positive
   observation. A clean bind failure requires a live error log and
   working ADB, with no card. An unauthorized transport is evidence
   for the key/ADB path and does not establish a SoC hang.
6. On no 5.15 ADB by 120 seconds, USB disappearance, or inconsistent
   capture, set STOP with reason, archive evidence and end the
   candidate test. Recover stock with one normal reboot if reachable
   or a physical power-cycle if required. For a live candidate,
   finish the first-boot capture then use a normal reboot to stock.
   Never issue a second candidate boot.
7. Once stock #155 is fully booted again, verify identity and changed
   boot ID. Read and hash the full post image using stock ADB and
   root. Extract tail and marker on the host:
   `dd if=oplusreserve5-post.img of=tail-post.bin bs=4096 skip=15872 count=512`
   and `dd if=tail-post.bin of=marker-page.bin bs=4096 skip=511 count=1`.
   Keep raw files, hashes, USB and dmesg logs, and decoded FX3ADB/FX3COL
   evidence. Record an unavailable post tail explicitly if stock
   recovery is blocked. Do not clear a new STOP to obtain a retry.

All boots are temporary. No flash, slot/vbmeta/verity changes, or
writes outside the reserve5 tail. Keep existing stock partitions and
credentials out of artifact storage. E5e GPU stays queued until this
display isolation is resolved.
