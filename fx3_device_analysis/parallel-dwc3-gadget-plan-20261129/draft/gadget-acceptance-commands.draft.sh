# DRAFT ONLY — NOT RUN, NOT BUILT INTO ANY INIT, NO DEVICE ACTION AUTHORIZED HERE.
# Final "5.15 UDC + gadget host enumeration" acceptance command draft (scheme-A
# controller release assumed; see report.md Task 3).
#
# Hard preconditions (all external to this task, none claimed done):
#   P-D0 SSPHY provider + USB0 clock contract PASS  (Devin)
#   P-D1 EUD supplier PASS after SCM readiness gate (DeepSeek)
#        (both extcon phandles of ssusb must be registered or the glue probe
#         defers: dwc3_msm_extcon_register returns -EPROBE_DEFER from
#         extcon_get_edev_by_phandle for a bound-but-unregistered extcon idx)
#   P-D2 controller release: redriver.ko -> dwc3-msm.ko insmod rc=0, probe bound
#   P-D3 UDC present: /sys/class/udc/a600000.dwc3 exists (marker: FX3DIAG UDC-GATE)
#   P-G0 IOMMU/DMA audit gate CLOSED with a recorded policy decision
#        (enumeration itself performs ep0 TRB DMA; report.md Task 4). Until
#        P-G0 closes, this script's steps 5+ MUST NOT run.
#
# All device-side writes are RAM-only (configfs/sysfs/kmsg). No partition or
# userdata writes. No mass-storage function is instantiated. No adbd/Android
# userspace. No ADC reads, no charging-policy changes. Stock restore path is the
# existing runner flow and is unchanged by this draft.

# --- device side (freestanding init style; shell shown for review clarity;
# --- the real init is C and performs the same mount/write/symlink syscalls) ---

# 0. marker channel: every step writes a line to /dev/kmsg so the DBGC pstore
#    capture (existing 4 MiB window, validator on host) retains the timeline.
#    Format follows the existing FX3DIAG convention:
#    FX3DIAG: UDC-GATE step=<n> rc=<r> detail="<...>"

# 1. mounts (sysfs already mounted in current gate init; configfs is new,
#    CONFIG_CONFIGFS_FS=y verified in exact ikconfig :6178)
mkdir -p /sys/kernel/config
mount -t configfs none /sys/kernel/config
#    expected rc=0; FX3DIAG line records rc and /sys/kernel/config/usb_gadget presence

# 2. identity parameters (REVIEWED VALUES, distinct from any stock composition):
#    idVendor/idProduct MUST differ from 22d9:2767 (stock 4.19 FFS reader, appears
#    only AFTER stock restore) and from any 4.19 gadget identity. Suggested:
G=/sys/kernel/config/usb_gadget/g515acc
VID=0x1209          # placeholder reviewed VID (0x1209 already used by the
                    # existing host watcher pattern exp-boot1/watch-acm.sh)
PID=0x0515          # placeholder: encodes "5.15"
RUN_ID="<set at build time: e.g. 20261129T<seq>>"

# 3. gadget skeleton + descriptors
mkdir -p $G
echo $VID  > $G/idVendor
echo $PID  > $G/idProduct
echo 0x0200 > $G/bcdUSB            # HS enumeration is sufficient and keeps the
                                    # first acceptance independent of SSPHY lane
                                    # state; max_speed attr can cap to high-speed
echo 0x0001 > $G/bcdDevice          # bump per acceptance attempt for timeline
                                    # uniqueness across runs
mkdir -p $G/configs/b.1 $G/functions/acm.0 $G/strings/0x409
echo 250   > $G/configs/b.1/MaxPower
# strings MUST embed the live 5.15 identity read back from the running kernel
# (never hardcoded-only, so a 4.19 capture cannot satisfy the validator):
OSREL=$(cat /proc/sys/kernel/osrelease)   # expect: 5.15.197-o-g5f6c469e916c-dirty
echo "515-udc-acceptance"      > $G/strings/0x409/manufacturer
echo "$OSREL run=$RUN_ID"      > $G/strings/0x409/product
echo "$RUN_ID"                 > $G/strings/0x409/serialnumber
ln -s $G/functions/acm.0 $G/configs/b.1/f.acm0
#    FX3DIAG line after each write: step, rc, readback value (init re-reads each
#    attr it wrote; mismatch => FAIL marker, no further steps)

# 4. bind to the 5.15 UDC
echo a600000.dwc3 > $G/UDC
#    success markers (all three must appear in the same 5.15 session):
#      a) kmsg: "gadget: configfs-gadget ready"      (composite.c:2409 dev_info,
#         prefix is the gadget dev "gadget"; composite->name = "configfs-gadget",
#         configfs.c:1743)
#      b) sysfs: /sys/class/udc/a600000.dwc3/state -> Powered -> Default/Addressed
#         -> Configured once the host completes SET_CONFIGURATION
#      c) sysfs: /sys/class/udc/a600000.dwc3/function -> "acm.0" style content
#    failure markers (always-on, compiled in vmlinux):
#      "UDC core: couldn't find an available UDC or it's busy: %d"
#      "UDC core: couldn't find an available UDC - added [g515acc] to list of
#       pending drivers"  (udc/core.c:1579 pr_info)
#    glue-side role-change line (always-on): "%s: cur_role:%s new_role:%s"

# 5. wait-for-enumeration with EXPLICIT TIMEOUT (device side)
#    poll /sys/class/udc/a600000.dwc3/state for "Configured" for at most 45 s;
#    on success: FX3DIAG: UDC-GATE step=5 rc=0 state=Configured
#    on timeout: FX3DIAG: UDC-GATE step=5 rc=-ETIME state=<actual>
#    NO retry, NO rebind in the same session.

# 6. optional pure-temporary data loop (only with step 5 PASS; adds no kernel
#    component; /dev/ttyGS0 may need a manual mknod because CONFIG_DEVTMPFS is
#    not set — read /proc/devices for the ttyGS major, mknod in tmpfs):
#      host: open /dev/ttyACM*, write a fixed pattern; device: read ttyGS0 and
#      write the same bytes back; host verifies echo; one FX3DIAG line records
#      byte count. Bulk transfers are the L3 DMA layer (report.md Task 4) and
#      are NOT part of the enumeration acceptance minimum.

# 7. session end marker (before the existing reboot-to-stock / kexec capture
#    handoff): FX3DIAG: SESSION-END ts=<uptime_ms>
#    All markers above are already in the DBGC pstore window at this point;
#    the final kexec capture (DeepSeek domain) reads the same window and needs
#    no format change. Teardown is implicit: fastboot boot session ends; RAM-only
#    state disappears; nothing is restored on the device because nothing
#    persistent was written.

# --- host side (runner wrapper; pattern already exists: exp-boot1/watch-acm.sh) ---
#
# 8. DURING the 5.15 session window (after the runner sees the dwc3-msm stage
#    marker, before SESSION-END), poll for the new identity:
#      for i in $(seq 1 90); do
#        if lsusb | grep -q "1209:0515"; then
#          echo "515-GADGET-APPEARED at $((i*2))s"; lsusb -d 1209:0515 -v | \
#            grep -E "idVendor|idProduct|bcdDevice|iProduct|iSerial|bInterfaceClass"
#          exit 0
#        fi
#        sleep 2
#      done
#      echo "no-515-gadget-in-180s"    # FAIL path: record and proceed to restore
#    acceptance requires ALL of:
#      - host: 515-GADGET-APPEARED with idVendor=1209 idProduct=0515 and
#        iProduct containing the osrelease readback ("5.15.197-...") and RUN_ID
#      - host: bInterfaceClass 02 (CDC-ACM data/control interfaces visible)
#      - host: line timestamped inside the 5.15 session window (the 4.19 reader
#        22d9:2767 can only appear after stock restore; validator rejects any
#        22d9:2767 sighting as 5.15 evidence)
#      - device: DBGC capture contains, in order: UDC-GATE step=4 bind rc=0,
#        "gadget: configfs-gadget ready" (kernel), UDC-GATE step=5
#        state=Configured, SESSION-END — all under the 5.15.197 banner
#      - device+host correlate on RUN_ID and on the same session timeline
#
# 9. stock restore and STOP policy (unchanged from the reviewed runner):
#      after PASS or timeout, the runner continues its existing reboot-to-stock
#      flow; stock restore verification (boot_completed=1, 4.19.325 banner,
#      reserve5 pre/post parse) is not modified; no second arm, no retry;
#      STOP_ALL_TESTS untouched.

# --- closure statement -------------------------------------------------------
# New kernel components required by this acceptance: NONE.
#   CONFIG_USB_GADGET/LIBCOMPOSITE/USB_F_ACM/USB_CONFIGFS(+ACM)/CONFIGFS_FS/
#   DEBUG_FS/PSTORE_RAM are all =y in the exact vmlinux (evidence/
#   ikconfig-gadget-excerpt.txt); f_acm registers at boot
#   (function/f_acm.c:854 DECLARE_USB_FUNCTION_INIT(acm,...); acm_bind symbol
#   verified in vmlinux). The only modules this acceptance still needs are the
#   controller-stage ones already planned elsewhere (redriver.ko, dwc3-msm.ko,
#   plus the SSPHY/EUD providers of phases D0/D1). usb_f_diag.ko is NOT needed.
# Alternatives (documented, not chosen): FFS via CONFIG_USB_CONFIGFS_F_FS=y
#   reuses the existing ffswriter-style ep0 userspace protocol but adds
#   descriptor/ep0 handshake code to the init; ACM needs none of that.
