# S0 SCM-readiness-only init — design pseudocode (NOT applied, NOT built)

Purpose: one bounded candidate that answers:
1. does the generic /firmware/qcom_scm node bind the vendor qcom_scm driver?
2. is the unmodified vendor qcom_scm_shutdown (disable_sdi + halt_spmi)
   compatible with the current 5.15 kexec -> 4.19 reader -> stock restore chain?

Do NOT add eud.ko in this stage. Keep the accepted 29-module baseline, frozen
Image, cmdline and stock DTBO unchanged.

## Inputs

- base DTB: the accepted dtb-v3e.dtb plus ONLY:
    /firmware/qcom_scm { compatible = "qcom,scm"; };
  (no reg, no clocks, no resets, no qcom,dload-mode, no qcom,scm-v1.1)
- modules: the accepted 29 modules; eud.ko absent.
- init: the accepted init plus the gates/markers/watchdog below.
- Image: 0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d
- cmdline: unchanged; record /proc/cmdline at runtime.

## Constants / paths

- ANY_SCM_COMPAT = "qcom,scm"
- DONE_FLAG = "/scm_probe_done"          (ramfs root; created by PID 1)
- SYSRQ = "/proc/sysrq-trigger"
- SCM module path: "/modules/qcom-scm.ko" (already in the 29-module list)
- Do not hardcode "firmware:qcom_scm"; discover by compatible.

## Phase 1 — precheck (before any module load)

    # The accepted init currently mounts /proc AFTER qcom-scm.ko; move the
    # proc mount BEFORE it so the hang watchdog can write sysrq.
    mount("proc", "/proc", "proc", 0, 0)

    klog("FX3SCM: phase=precheck begin")
    klog("/proc/cmdline = " + readfile("/proc/cmdline"))
    dt_ok = 0
    for each child c of "/sys/firmware/devicetree/base/firmware":
        if readprop(c + "/compatible") contains "qcom,scm":
            dt_ok = 1
            klog("FX3SCM: dt_node path=/firmware/" + basename(c))
    if !dt_ok:
        klog("FX3SCM: SCM result=NO_DT_NODE")
        # continue baseline; no SCM bind, no shutdown side effect
    else:
        klog("FX3SCM: SCM result=DT_NODE_PRESENT")

Why: the bootloader/DTBO may drop the node. A missing node is a valid negative
result, not a reason to retry.

## Phase 2 — probe-hang watchdog (fork BEFORE qcom-scm load)

    pid = fork()
    if pid == 0:
        t = 0
        while t < 45:
            if exists(DONE_FLAG): _exit(0)
            sleep(1); t += 1
        # emergency reset; bypasses device_shutdown/device_lock
        log_console("FX3SCM: WATCHDOG probe timeout -> sysrq b")
        if write(SYSRQ, "b") < 0:
            log_console("FX3SCM: WATCHDOG sysrq write failed")
            # last resort only; may block on device_lock
            reboot(LINUX_REBOOT_CMD_RESTART)
        _exit(0)

Keep the existing 170 s reboot(RESTART) wdchild (init_kexecfull.c:484) as a
second fallback, but the 45 s path must use SysRq 'b', not reboot(), because a
hung probe holds device_lock. Note the existing wdchild is forked before
/proc is mounted; move the /proc mount before the qcom-scm load so both the
sysrq path and the cmdline read work.

## Phase 3 — load qcom-scm.ko in the existing slot

    klog("FX3SCM: phase=module_load_begin")
    rc = finit_module("/modules/qcom-scm.ko", "")
    klog("FX3SCM: phase=module_load_ret rc=" + rc)
    # rc=0 only means platform_driver_register returned; probe is synchronous
    # and its failure does not change rc.
    #
    # Keep the accepted init's /proc/sys/kernel/panic_on_oops=0 write AFTER
    # the SCM bind gate below (not immediately after the load): the qcom_scm
    # probe and any deferred-probe retry are then still covered by
    # panic_on_oops=1 (a probe oops panics/resets instead of killing init
    # silently). After the write, only PID1-fatal oops/explicit panic still
    # panic; the pdc child oops isolation remains as in the accepted init.

## Phase 4 — bind gate (dynamic name; max 12 s)

    bound = 0; scm_dev = ""
    for i in 0..11:
        for each d in "/sys/bus/platform/devices/*":
            comp = readprop(d + "/of_node/compatible")
            if comp contains "qcom,scm":
                if exists(d + "/driver"):
                    bound = 1; scm_dev = basename(d); break
        if bound: break
        sleep(1)

    if bound:
        drv = basename(readlink(scm_dev + "/driver"))
        klog("FX3SCM: bind_wait result=BOUND dev=" + scm_dev + " driver=" + drv)
        klog("FX3SCM: uevent=" + readfile(scm_dev + "/uevent"))
    else:
        klog("FX3SCM: bind_wait result=TIMEOUT")

    # release probe watchdog only after the bind wait has returned
    create(DONE_FLAG)

    # Only now clear panic_on_oops (accepted init did this immediately after
    # the load). Keeping it 1 through the bind gate covers a deferred probe
    # oops with a panic/reset instead of a silent init death.
    write("/proc/sys/kernel/panic_on_oops", "0")

## Phase 5 — probe kmsg evidence (substring match; do not require exact prefix)

    for line in kmsg_since_phase3:
        if line contains "convention:":
            klog("FX3SCM: probe_kmsg " + line)
        if line contains "Unknown current SCM calling convention":
            klog("FX3SCM: ERROR unknown_convention")
        if line contains "habmm_socket_open failed":
            klog("FX3SCM: ERROR habmm_open")   # should be impossible; HAB off
        if line contains "qcom_scm_io_readl failed with rc":
            klog("FX3SCM: ERROR scm_io_readl") # EUD not loaded; unexpected

    if bound and no "convention:" line:
        klog("FX3SCM: WARN convention_not_logged")

## Phase 6 — baseline gates (unchanged from accepted arm B)

    # SPMI 10/10, PDC, 3 core PMIC GPIO providers, RTC/alarmtimer, ADC5 IIO,
    # HS PHY 88e3000 BOUND, SMB5 BOUND, TLMM 173 offsets.
    # These prove the SCM node did not regress the accepted baseline.
    klog("FX3SCM: phase=baseline spmi=<n>/10 hsphy=<BOUND?> smb5=<BOUND?> ...")

## Phase 7 — pre-kexec evidence

    # Re-read the bind state as late as possible (after kexec_file_load).
    # A deferred probe may have bound after the Phase 4 timeout; the early
    # NOT_BOUND is not proof that qcom_scm_shutdown will be skipped.
    # (The scan itself is cheap; do it once before load and once after load.)
    # Record the exact effective cmdline (panic=/reboot=).
    # Existing dump+dump path:
    diag()
    load fx3kmsg.ko
    kexec_file_load(rkernel, rinitrd, reader_cmdline)
    klog("FX3SCM: phase=kexec_load rc=" + rc)
    scm_now = scan_for_driver("qcom,scm", "qcom_scm")
    klog("FX3SCM: phase=pre_kexec scm=" + (scm_now ? "BOUND" : "NOT_BOUND"))
    reboot(LINUX_REBOOT_CMD_KEXEC)

## Phase 8 — reader / restore gates (runner side, not init)

    PASS iff:
      - reader 22d9:2767 enumerates within the runner timeout;
      - 4 MiB DBGC capture valid (5.15.197 banner + diagnostic chain);
      - stock restores to 4.19.325-perf+ #155, boot_completed=1;
      - post stock dmesg has "spmi spmi-0: PMIC arbiter version v5" and SPMI 10/10;
      - STOP absent, no retry.

    If reader/FFS fails:
      - do not retry; write STOP;
      - record it as the first behavioral evidence that the vendor shutdown's
        halt may be incompatible with kexec continuation;
      - only then design the guarded-halt module (see report 4.4).

## Do NOT

- Do not add qcom,dload-mode or any guessed TCSR address.
- Do not add reg/clocks/resets to the SCM node.
- Do not load eud.ko, dwc3-msm, ssphy, generic phy, usbpd, qpnp-pdphy, redriver.
- Do not load msm-poweroff.ko (second shutdown/restart owner; probe calls
  disable_sdi, restart calls halt + deassert PS_HOLD).
- Do not write /sys/module/eud/parameters/enable.
- Do not raw-MMIO write 0x88e2000.
- Do not remove qcom,secure-eud-en.
- Do not use the 45 s watchdog to call reboot(RESTART); use SysRq 'b'.
- Do not move the qcom-scm finit_module call into a clone child; the
  watchdog child is separate and does not load the module.
