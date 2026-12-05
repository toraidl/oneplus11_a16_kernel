# Camera-neon1 runtime evidence (2026-12-05 14:14 CST boot)

The Stage-1 loader did not stop after data_df: it waited for suppliers and
then skipped the camera load. From modload.log:

    06:14:57Z camera_stage1 uptime=21.18 begin ... time_bound=150s
    06:14:57Z camera_stage1 uptime=21.76 data_df ... 33,203,452 free
    06:18:06Z camera_stage1 uptime=210.87 supplier_wait ready=0 state_rc=0
      state="missing_modules=none unbound=none" deferred_rc=1
      deferred="soc:regulator-dbb1	platform: supplier
      c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 not ready;" elapsed=190s
    06:18:06Z camera_stage1 uptime=210.95 end result=skip
      reason=supplier_timeout elapsed=190s
    06:28:26Z camera_stage1 uptime=830.77 begin ... (second attempt, same boot_id)

So the camera modules were never insmod'd; no /dev/video*, /dev/media* or
/dev/v4l-subdev* appeared. The blocker is the deferred PM8009 pinctrl device
c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 (plus soc:regulator-dbb1); the
loader's camera_deferred_state() regex matches "pinctrl" and treats any
pinctrl deferral as fatal.

Files here:
- modload.log, boot.txt (committed text)
- kmsg-tail8m.txt (8 MB camera-boot kernel log tail) and logcat.txt/.1
  (camera-boot userspace) are kept locally next to this README and are
  hash-pinned below.
732dd9c9d0d8666bd303bcfd51868d3baeb290deaa1d3e37a29d289864b62c23  kmsg-tail8m.txt
59ae85e6b6f3c58737dd264a321a0f36b6ee8f7285e58b00d3b863f65949045f  logcat.txt
51235cd6c01f2409e33d7ea3d4d952914006c56a588da6a15a9a1bd1b2ed2373  logcat.txt.1
