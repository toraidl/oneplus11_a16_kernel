#!/usr/bin/env python3
"""Pack the Stage-1 camera-neon1 candidate on the pinned touch-neon4 base.

Offline only: no device access, no fastboot, no git operations.
"""

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from camera_neon1_common import (
    BASE_DTB_SHA,
    BASE_IMG,
    BASE_IMG_SHA,
    BASE_RAMDISK_SHA,
    CAMCC_SHA,
    CAMCC_SIZE,
    CAMCC_SRC,
    CAMDT,
    CAMDT_SHA,
    CAMERA_EFFECTIVE_SHA,
    CAMERA_RAW_SHA,
    CAMERA_SHA,
    CAMERA_SIZE,
    CAMERA_SRC,
    DTTOOLS,
    FOOTER_SHA,
    IMPL,
    KERNEL_SHA,
    MAX_IMAGE_BYTES,
    MODULE_STAGE_DIR,
    OUT_IMG,
    PAGE,
    STOCK_DTBO,
    STOCK_DTBO_SHA,
    STOCK_EFFECTIVE_SHA,
    TOUCH,
    WORK,
    cpio_entries,
    cpio_record,
    extract_boot_sections,
    gzip_deterministic,
    member_map,
    packed_image,
    pad_page,
    require,
    sha256_bytes,
    sha256_file,
    split_bootconfig_footer,
    stage1_verify,
)

WATCHDOG_BLOCK = r'''# ---- post-boot hygiene: disarm 900s observation watchdog ----
# Preserves the 900 s early-boot auto-reboot safety net if boot hangs before
# sys.boot_completed=1. Once healthy boot completes, create the watchdog cancel
# file. The stock camera provider remains under stock init control.
( while true; do
    if [ "$(getprop sys.boot_completed 2>/dev/null)" = "1" ]; then
      : > /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_rc=$?
      chmod 0644 /dev/fx3-e5bq-watchdog.cancel 2>/dev/null
      wd_exists=0
      [ -f /dev/fx3-e5bq-watchdog.cancel ] && wd_exists=1
      echo "$(stamp) watchdog_cancel path=/dev/fx3-e5bq-watchdog.cancel rc=$wd_rc exists=$wd_exists uptime=$(cut -d' ' -f1 /proc/uptime)" >> "$D/boot.txt"
      sync
      break
    fi
    sleep 2
  done ) &
'''

CAMERA_FUNCTIONS = r'''# ---- bounded Stage-1 camera module attempt ----------------------------
# Camera ELFs live in a versioned subdirectory so the existing top-level
# /data/local/tmp/fx3mods/*.ko loader above never picks them up implicitly.
CAMDIR=/data/local/tmp/fx3mods/camera-stage1-20261205
CAMCC_KO="$CAMDIR/camcc-sm8250.ko"
CAMERA_KO="$CAMDIR/camera.ko"
CAMCC_SIZE=509584
CAMCC_SHA256=11151a1849c561a0ed4fa1469b950999e0f617dcb004af4faff1da34d410b93f
CAMERA_SIZE=46413152
CAMERA_SHA256=c7fe85a0fdaf22d04e6ff7cd69673e1be8ede5355a038ab6ee59ddd869988c25
CAMERA_TIME_BOUND=150
CAMCC_INSMOD_BOUND=25
CAMERA_INSMOD_BOUND=45

camlog() {
  line="$(stamp) camera_stage1 uptime=$(cut -d' ' -f1 /proc/uptime 2>/dev/null) $*"
  echo "$line" >> "$D/modload.log"
  echo "$line" >> "$D/boot.txt"
}

now_s() {
  n=$(cat /proc/uptime 2>/dev/null)
  n=${n%% *}
  n=${n%.*}
  echo "${n:-0}"
}

module_loaded() {
  want=$1
  found=1
  if [ -r /proc/modules ]; then
    while read -r name rest; do
      if [ "$name" = "$want" ]; then
        found=0
        break
      fi
    done < /proc/modules
  fi
  return $found
}

of_compatible_bound() {
  want=$1
  for c in /sys/bus/platform/devices/*/of_node/compatible; do
    [ -r "$c" ] || continue
    compat=$(tr '\000' ' ' < "$c" 2>/dev/null)
    case " $compat " in
      *" $want "*)
        dev=${c%/of_node/compatible}
        if [ -e "$dev/driver" ]; then
          echo "${dev##*/}"
          return 0
        fi
        ;;
    esac
  done
  return 1
}

of_node_tail_bound() {
  tail=$1
  for dev in /sys/bus/platform/devices/*; do
    [ -e "$dev/of_node" ] || continue
    link=$(readlink "$dev/of_node" 2>/dev/null)
    case "$link" in
      *"$tail")
        if [ -e "$dev/driver" ]; then
          echo "${dev##*/}"
          return 0
        fi
        ;;
    esac
  done
  return 1
}

camera_deferred_state() {
  f=/sys/kernel/debug/devices_deferred
  if [ ! -r "$f" ]; then
    echo "unreadable"
    return 2
  fi
  hits=$(grep -E 'camcc|cam[-_]|gdsc|gcc|apps-smmu|mmss_noc|gem_noc|config_noc|mc_virt|pinctrl|rpmh' "$f" 2>/dev/null | tr '\n' ';')
  if [ -n "$hits" ]; then
    echo "$hits"
    return 1
  fi
  echo "none"
  return 0
}

camera_supplier_state() {
  missing=""
  for mod in clk_qcom qcom_scm qcom_iommu_util mem_buf_dev qcom_rpmh clk_rpmh gdsc_regulator rpmh_regulator arm_smmu gcc_sm8250 icc_bcm_voter icc_rpmh qnoc_qos qnoc_kona pinctrl_kona; do
    module_loaded "$mod" || missing="$missing $mod"
  done
  unbound=""
  of_compatible_bound "qcom,gcc-sm8250" >/dev/null 2>&1 || unbound="$unbound gcc-sm8250"
  of_compatible_bound "qcom,sm8250-rpmh-clk" >/dev/null 2>&1 || unbound="$unbound rpmh-clk"
  of_compatible_bound "qcom,rpmh-vrm-regulator" >/dev/null 2>&1 || unbound="$unbound rpmh-vrm-regulator"
  of_compatible_bound "qcom,rpmh-arc-regulator" >/dev/null 2>&1 || unbound="$unbound rpmh-arc-regulator"
  of_node_tail_bound "/soc/qcom,gdsc@ad0c144" >/dev/null 2>&1 || unbound="$unbound gdsc-titan"
  of_node_tail_bound "/soc/qcom,gdsc@ad0a004" >/dev/null 2>&1 || unbound="$unbound gdsc-ife0"
  of_node_tail_bound "/soc/qcom,gdsc@ad0b004" >/dev/null 2>&1 || unbound="$unbound gdsc-ife1"
  of_node_tail_bound "/soc/apps-smmu@15000000" >/dev/null 2>&1 || unbound="$unbound apps-smmu"
  of_compatible_bound "qcom,kona-pinctrl" >/dev/null 2>&1 || unbound="$unbound kona-pinctrl"
  for icc in qcom,kona-gem_noc qcom,kona-config_noc qcom,kona-mmss_noc qcom,kona-mc_virt; do
    of_compatible_bound "$icc" >/dev/null 2>&1 || unbound="$unbound $icc"
  done
  echo "missing_modules=${missing:-none} unbound=${unbound:-none}"
  [ -z "$missing" ] && [ -z "$unbound" ]
}

verify_camera_file() {
  path=$1
  want_size=$2
  want_sha=$3
  tag=$4
  if [ ! -f "$path" ]; then
    camlog "$tag verify result=missing path=$path"
    return 1
  fi
  size=$(stat -c %s "$path" 2>/dev/null)
  if [ "$size" != "$want_size" ]; then
    camlog "$tag verify result=bad_size size=${size:-unknown} expected=$want_size path=$path"
    return 1
  fi
  sumout=$(sha256sum "$path" 2>/dev/null)
  sum=${sumout%% *}
  if [ "$sum" != "$want_sha" ]; then
    camlog "$tag verify result=bad_sha256 sha256=${sum:-unknown} expected=$want_sha path=$path"
    return 1
  fi
  camlog "$tag verify result=ok size=$size sha256=$sum"
  return 0
}

insmod_bounded() {
  ko=$1
  tag=$2
  limit=$3
  start=$(now_s)
  camlog "$tag insmod_begin path=$ko bound=${limit}s"
  if command -v timeout >/dev/null 2>&1; then
    timeout "$limit" /system/bin/insmod "$ko" >> "$D/modload.log" 2>&1
    rc=$?
  else
    tmp="$D/.camera-insmod-$tag.$$"
    rm -f "$tmp.rc" "$tmp.log"
    ( /system/bin/insmod "$ko" >"$tmp.log" 2>&1; echo $? >"$tmp.rc" ) &
    pid=$!
    rc=124
    while :; do
      if [ -f "$tmp.rc" ]; then
        rc=$(cat "$tmp.rc" 2>/dev/null)
        break
      fi
      if ! kill -0 "$pid" 2>/dev/null; then
        if [ -f "$tmp.rc" ]; then
          rc=$(cat "$tmp.rc" 2>/dev/null)
        else
          rc=125
        fi
        break
      fi
      elapsed=$(( $(now_s) - start ))
      if [ "$elapsed" -ge "$limit" ]; then
        kill "$pid" 2>/dev/null
        sleep 1
        kill -9 "$pid" 2>/dev/null
        rc=124
        break
      fi
      sleep 1
    done
    [ -f "$tmp.log" ] && cat "$tmp.log" >> "$D/modload.log" 2>/dev/null
    rm -f "$tmp.rc" "$tmp.log"
  fi
  case "$rc" in
    ''|*[!0-9]*) rc=125 ;;
  esac
  end=$(now_s)
  camlog "$tag insmod_end rc=$rc elapsed=$((end - start))s"
  return "$rc"
}

log_camera_bindings() {
  for compat in qcom,cam-req-mgr qcom,cam-sync qcom,cam-isp qcom,cam-jpeg qcom,cam-fd qcom,cci qcom,msm-cam-smmu qcom,cam-cpas qcom,cam-cpas-cdm1_2 qcom,csiphy-v1.2.1 qcom,csid480 qcom,vfe480 qcom,csid-lite480 qcom,vfe-lite480 qcom,cam_jpeg_enc qcom,cam_jpeg_dma qcom,fd600; do
    dev=$(of_compatible_bound "$compat")
    camlog "binding compatible=$compat device=${dev:-unbound}"
  done
}

camera_stage1_attempt() {
  start=$(now_s)
  deadline=$((start + CAMERA_TIME_BOUND))
  bootid=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
  camlog "begin boot=$bootid stage_dir=$CAMDIR time_bound=${CAMERA_TIME_BOUND}s"
  dfline=$(df -k /data 2>/dev/null | tail -n 1)
  camlog "data_df ${dfline:-unavailable}"

  ready=0
  state=""
  state_rc=1
  deferred=""
  deferred_rc=2
  while [ "$(now_s)" -lt "$deadline" ]; do
    state=$(camera_supplier_state)
    state_rc=$?
    deferred=$(camera_deferred_state)
    deferred_rc=$?
    if [ "$state_rc" -eq 0 ] && [ "$deferred_rc" -ne 1 ]; then
      ready=1
      break
    fi
    sleep 2
  done
  camlog "supplier_wait ready=$ready state_rc=$state_rc state=\"$state\" deferred_rc=$deferred_rc deferred=\"$deferred\" elapsed=$(( $(now_s) - start ))s"
  if [ "$ready" != "1" ]; then
    camlog "end result=skip reason=supplier_timeout elapsed=$(( $(now_s) - start ))s"
    return 0
  fi

  files_ok=1
  verify_camera_file "$CAMCC_KO" "$CAMCC_SIZE" "$CAMCC_SHA256" camcc || files_ok=0
  verify_camera_file "$CAMERA_KO" "$CAMERA_SIZE" "$CAMERA_SHA256" camera || files_ok=0
  if [ "$files_ok" != "1" ]; then
    camlog "end result=skip reason=module_file_verification elapsed=$(( $(now_s) - start ))s"
    return 0
  fi

  duplicate=""
  module_loaded camcc_sm8250 && duplicate="$duplicate camcc_sm8250"
  module_loaded camera && duplicate="$duplicate camera"
  if [ -n "$duplicate" ]; then
    camlog "end result=skip reason=unexpected_duplicate modules=\"$duplicate\" elapsed=$(( $(now_s) - start ))s"
    return 0
  fi

  remaining=$((deadline - $(now_s)))
  if [ "$remaining" -le 0 ]; then
    camlog "end result=skip reason=deadline_before_camcc elapsed=$(( $(now_s) - start ))s"
    return 0
  fi
  limit=$remaining
  [ "$limit" -gt "$CAMCC_INSMOD_BOUND" ] && limit=$CAMCC_INSMOD_BOUND
  insmod_bounded "$CAMCC_KO" camcc "$limit"
  camcc_rc=$?
  if [ "$camcc_rc" -ne 0 ]; then
    camlog "end result=error reason=camcc_insmod rc=$camcc_rc elapsed=$(( $(now_s) - start ))s"
    return 0
  fi

  bind_deadline=$(( $(now_s) + 20 ))
  [ "$bind_deadline" -gt "$deadline" ] && bind_deadline=$deadline
  camcc_dev=""
  while [ "$(now_s)" -le "$bind_deadline" ]; do
    camcc_dev=$(of_compatible_bound "qcom,camcc-kona-v2")
    [ -n "$camcc_dev" ] && break
    sleep 1
  done
  if [ -z "$camcc_dev" ]; then
    camlog "end result=skip_camera reason=camcc_bind_timeout compatible=qcom,camcc-kona-v2 elapsed=$(( $(now_s) - start ))s"
    return 0
  fi
  camlog "camcc_bind device=$camcc_dev compatible=qcom,camcc-kona-v2 elapsed=$(( $(now_s) - start ))s"

  remaining=$((deadline - $(now_s)))
  if [ "$remaining" -le 0 ]; then
    camlog "end result=skip reason=deadline_before_camera elapsed=$(( $(now_s) - start ))s"
    return 0
  fi
  limit=$remaining
  [ "$limit" -gt "$CAMERA_INSMOD_BOUND" ] && limit=$CAMERA_INSMOD_BOUND
  insmod_bounded "$CAMERA_KO" camera "$limit"
  camera_rc=$?
  if [ "$camera_rc" -ne 0 ]; then
    camlog "end result=error reason=camera_insmod rc=$camera_rc elapsed=$(( $(now_s) - start ))s"
    return 0
  fi

  camera_loaded=no
  module_loaded camera && camera_loaded=yes
  camlog "camera_module_loaded loaded=$camera_loaded rc=$camera_rc"
  settle=5
  remaining=$((deadline - $(now_s)))
  [ "$settle" -gt "$remaining" ] && settle=$remaining
  [ "$settle" -gt 0 ] && sleep "$settle"
  log_camera_bindings
  camlog "end result=inserted camera_rc=0 elapsed=$(( $(now_s) - start ))s deadline_remaining=$((deadline - $(now_s)))s"
  return 0
}
'''

CAMERA_LAUNCH = r'''# Start the bounded camera attempt only after the capture loops above are running.
( camera_stage1_attempt ) &
'''


def run_checked(cmd, stderr_name):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (WORK / stderr_name).write_text(proc.stderr + proc.stdout)
    require(proc.returncode == 0, f"command failed ({proc.returncode}): {' '.join(map(str, cmd))}\n{proc.stderr}")


def build_dt_evidence(base_sections):
    WORK.mkdir(parents=True, exist_ok=True)
    raw = WORK / "touch-neon4-raw.dtb"
    stock_eff = WORK / "stock-effective.dtb"
    cam_raw = WORK / "camera-raw.dtb"
    cam_eff = WORK / "camera-effective.dtb"
    raw.write_bytes(base_sections["dtb"])
    require(sha256_bytes(raw.read_bytes()) == BASE_DTB_SHA, "extracted touch-neon4 DTB SHA mismatch")
    require(sha256_file(STOCK_DTBO) == STOCK_DTBO_SHA, "stock DTBO SHA mismatch")
    require(sha256_file(CAMDT) == CAMDT_SHA, "camera Stage-1 DTBO SHA mismatch")
    overlay = str(DTTOOLS / "fdtoverlay")
    require(Path(overlay).is_file(), f"missing fdtoverlay at {overlay}")
    merges = [
        (raw, stock_eff, STOCK_DTBO, "merge-stock.stderr"),
        (raw, cam_raw, CAMDT, "merge-camera-raw.stderr"),
        (cam_raw, cam_eff, STOCK_DTBO, "merge-camera-effective.stderr"),
    ]
    for input_path, output_path, overlay_path, log_name in merges:
        run_checked([overlay, "-i", str(input_path), "-o", str(output_path), str(overlay_path)], log_name)

    hashes = {
        "touch_neon4_raw": sha256_file(raw),
        "stock_effective": sha256_file(stock_eff),
        "camera_raw": sha256_file(cam_raw),
        "camera_effective": sha256_file(cam_eff),
    }
    require(hashes["stock_effective"] == STOCK_EFFECTIVE_SHA, f"stock-effective SHA mismatch: {hashes['stock_effective']}")
    require(hashes["camera_raw"] == CAMERA_RAW_SHA, f"camera-raw SHA mismatch: {hashes['camera_raw']}")
    require(hashes["camera_effective"] == CAMERA_EFFECTIVE_SHA, f"camera-effective SHA mismatch: {hashes['camera_effective']}")
    require(cam_raw.stat().st_size == 576911, f"camera-raw size mismatch: {cam_raw.stat().st_size}")

    base_nodes, _ = stage1_verify.load_fdt(raw)
    camera_nodes, _ = stage1_verify.load_fdt(cam_raw)
    eff_nodes, _ = stage1_verify.load_fdt(stock_eff)
    camera_eff_nodes, _ = stage1_verify.load_fdt(cam_eff)
    raw_rows = stage1_verify.diff_nodes(base_nodes, camera_nodes)
    eff_rows = stage1_verify.diff_nodes(eff_nodes, camera_eff_nodes)
    raw_keys = {(kind, path, prop) for kind, path, prop, _, _ in raw_rows}
    eff_keys = {(kind, path, prop) for kind, path, prop, _, _ in eff_rows}
    require(len(raw_rows) == 31, f"raw DT diff row count {len(raw_rows)} != 31")
    require(raw_keys == stage1_verify.EXPECTED_DIFF, "raw DT diff keys differ from Stage-1 allowlist")
    require(eff_keys == stage1_verify.EXPECTED_DIFF, "stock-effective DT diff keys differ from Stage-1 allowlist")
    require(raw_rows == eff_rows, "raw and stock-effective semantic DT diff rows differ")
    raw_errors = stage1_verify.validate_stage1_tree(camera_nodes)
    eff_errors = stage1_verify.validate_stage1_tree(camera_eff_nodes)
    require(not raw_errors, "camera-raw DT validation errors: " + "; ".join(raw_errors))
    require(not eff_errors, "camera-effective DT validation errors: " + "; ".join(eff_errors))

    board_roots = [
        "/soc/qcom,cam-res-mgr", "/soc/qcom,camera-flash0", "/soc/qcom,camera-flash1",
        "/soc/qcom,camera-flash2", "/soc/qcom,camera-flash3",
        "/soc/qcom,cci@ac4f000/qcom,cam-sensor0", "/soc/qcom,cci@ac4f000/qcom,cam-sensor1",
        "/soc/qcom,cci@ac4f000/qcom,eeprom0", "/soc/qcom,cci@ac4f000/qcom,eeprom1",
        "/soc/qcom,cci@ac4f000/qcom,ois0",
        "/soc/qcom,cci@ac4f000/qcom,actuator0", "/soc/qcom,cci@ac4f000/qcom,actuator1",
        "/soc/qcom,cci@ac50000/qcom,cam-sensor2", "/soc/qcom,cci@ac50000/qcom,cam-sensor3",
        "/soc/qcom,cci@ac50000/qcom,cam-sensor4",
        "/soc/qcom,cci@ac50000/qcom,eeprom2", "/soc/qcom,cci@ac50000/qcom,eeprom3",
        "/soc/qcom,cci@ac50000/qcom,eeprom4", "/soc/qcom,cci@ac50000/qcom,actuator2",
    ]
    unchanged = []
    for root in board_roots:
        require(root in eff_nodes and root in camera_eff_nodes, f"stock board node missing: {root}")
        before = stage1_verify.subtree_digest(eff_nodes, root)
        after = stage1_verify.subtree_digest(camera_eff_nodes, root)
        require(before == after, f"stock board subtree changed: {root}")
        unchanged.append((root, before))

    with (WORK / "dt-diff.tsv").open("w") as fh:
        fh.write("kind\tpath\tproperty\told_hex\tnew_hex\n")
        for row in raw_rows:
            fh.write("\t".join(row) + "\n")
    lines = [
        f"touch-neon4 raw DTB sha256 {hashes['touch_neon4_raw']} ({raw.stat().st_size} bytes)",
        f"stock DTBO entry0 sha256 {sha256_file(STOCK_DTBO)} ({STOCK_DTBO.stat().st_size} bytes)",
        f"Stage-1 camera DTBO sha256 {sha256_file(CAMDT)} ({CAMDT.stat().st_size} bytes)",
        f"baseline stock-effective DTB sha256 {hashes['stock_effective']} ({stock_eff.stat().st_size} bytes)",
        f"camera-raw DTB sha256 {hashes['camera_raw']} ({cam_raw.stat().st_size} bytes)",
        f"camera stock-effective DTB sha256 {hashes['camera_effective']} ({cam_eff.stat().st_size} bytes)",
        f"raw camera diff entries {len(raw_rows)}; camera-stock-effective diff entries {len(eff_rows)}; exact 31-row Stage-1 allowlist; raw/effective rows identical",
        "validate_stage1_tree raw errors=0 effective errors=0",
        "stock board peripheral subtrees byte/property identical after camera merge:",
    ]
    lines += [f"  {root} subtree-sha256 {digest}" for root, digest in unchanged]
    lines.append("RESULT PASS")
    (WORK / "dt-validation.txt").write_text("\n".join(lines) + "\n")
    return {"camera_raw": cam_raw, "camera_effective": cam_eff, "hashes": hashes, "diff_rows": raw_rows}


def transform_persist_script(entries):
    members = member_map(entries)
    require(b"fx3-persist.sh" in members, "fx3-persist.sh missing from touch-neon4 ramdisk")
    embedded = members[b"fx3-persist.sh"][1]
    source_path = TOUCH / "work/fx3-persist.sh.new"
    source = source_path.read_bytes()
    require(source == embedded, "T/work/fx3-persist.sh.new does not match the pinned image's embedded fx3-persist.sh")
    text = source.decode("utf-8")
    require(text.count("/system/bin/stop vendor.camera-provider-2-4") == 2, "expected exactly two provider-stop calls in touch-neon4 source")
    require("camera_stage1_attempt" not in text, "source already contains a camera attempt")

    start = text.index("# ---- post-boot hygiene:")
    end_marker = "  done ) &\n"
    end = text.index(end_marker, start) + len(end_marker)
    text = text[:start] + WATCHDOG_BLOCK + text[end:]

    anchor = 'echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d\' \' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"\n'
    require(anchor in text, "post-loader start anchor missing")
    text = text.replace(anchor, CAMERA_FUNCTIONS + "\n" + anchor, 1)

    final_loop = "while true; do sleep 30; sync; done\n"
    require(text.endswith(final_loop), "fx3-persist final sync loop not found at EOF")
    text = text[:-len(final_loop)] + CAMERA_LAUNCH + "\n" + final_loop

    require("/system/bin/stop vendor.camera-provider-2-4" not in text, "provider-stop call survived transformation")
    require("stop_camera_provider" not in text, "provider-stop log/retry logic survived transformation")
    require("/data/local/tmp/fx3mods/camera-stage1-20261205" in text, "versioned camera directory missing")
    require("fx3-e5bq-watchdog.cancel" in text, "watchdog cancel path missing")
    data = text.encode("utf-8")
    out = WORK / "fx3-persist.sh.camera-neon1"
    out.write_bytes(data)
    patch = subprocess.run(["diff", "-u", str(source_path), str(out)], capture_output=True, text=True)
    (IMPL / "fx3-persist.sh.camera-neon1.patch").write_text(patch.stdout)
    subprocess.run(["sh", "-n", str(out)], check=True)
    return data


def stage_modules():
    MODULE_STAGE_DIR.mkdir(parents=True, exist_ok=True)
    for src in (CAMCC_SRC, CAMERA_SRC):
        require(src.is_file(), f"missing module input {src}")
        shutil.copyfile(src, MODULE_STAGE_DIR / src.name)
    require((MODULE_STAGE_DIR / "camcc-sm8250.ko").stat().st_size == CAMCC_SIZE, "staged CAMCC size mismatch")
    require((MODULE_STAGE_DIR / "camera.ko").stat().st_size == CAMERA_SIZE, "staged camera size mismatch")
    require(sha256_file(MODULE_STAGE_DIR / "camcc-sm8250.ko") == CAMCC_SHA, "staged CAMCC SHA mismatch")
    require(sha256_file(MODULE_STAGE_DIR / "camera.ko") == CAMERA_SHA, "staged camera SHA mismatch")
    (MODULE_STAGE_DIR / "SHA256SUMS").write_text(
        f"{CAMCC_SHA}  camcc-sm8250.ko\n{CAMERA_SHA}  camera.ko\n"
    )
    instructions = f"""# Coordinator staging instructions for camera-stage1-20261205

Do not place these two ELFs in the top-level `/data/local/tmp/fx3mods/*.ko` glob.
The loader pinned in the candidate expects exactly:

- `/data/local/tmp/fx3mods/camera-stage1-20261205/camcc-sm8250.ko` — {CAMCC_SIZE} bytes, sha256 `{CAMCC_SHA}`
- `/data/local/tmp/fx3mods/camera-stage1-20261205/camera.ko` — {CAMERA_SIZE} bytes, sha256 `{CAMERA_SHA}`

Precheck `/data` space: the final pair is 46,922,736 bytes; temporary-plus-final staging needs about 94 MiB before log headroom.

Example publish flow (coordinator executes; this implementation did not):

```sh
adb -s 7f95dee9 shell 'df -k /data; mkdir -p /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp'
adb -s 7f95dee9 push camera-stage1-20261205/camcc-sm8250.ko /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp/
adb -s 7f95dee9 push camera-stage1-20261205/camera.ko /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp/
adb -s 7f95dee9 shell 'cd /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp && stat -c "%s %n" camcc-sm8250.ko camera.ko && sha256sum camcc-sm8250.ko camera.ko'
# Stop if any size/hash differs or if the final target already exists with different bytes.
adb -s 7f95dee9 shell 'test ! -e /data/local/tmp/fx3mods/camera-stage1-20261205 && mv /data/local/tmp/fx3mods/.camera-stage1-20261205.tmp /data/local/tmp/fx3mods/camera-stage1-20261205'
```

If the final target already exists, verify both exact sizes/hashes there and use it only when both match; otherwise stop and preserve the mismatch evidence rather than overwriting it.
"""
    (MODULE_STAGE_DIR / "LOADER-INSTRUCTIONS.md").write_text(instructions)


def main():
    IMPL.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    base_bytes = BASE_IMG.read_bytes()
    base_sha = sha256_bytes(base_bytes)
    require(base_sha == BASE_IMG_SHA, f"base image SHA mismatch: {base_sha}")
    require(len(base_bytes) == 98693120, f"base image length mismatch: {len(base_bytes)}")
    base = extract_boot_sections(base_bytes)
    require(sha256_bytes(base["kernel"]) == KERNEL_SHA, "base kernel Image SHA mismatch")
    require(sha256_bytes(base["dtb"]) == BASE_DTB_SHA, "base raw DTB SHA mismatch")
    require(sha256_bytes(base["ramdisk"]) == BASE_RAMDISK_SHA, "base ramdisk SHA mismatch")
    base_archive, base_footer, base_config = split_bootconfig_footer(base["ramdisk"])
    require(sha256_bytes(base_footer) == FOOTER_SHA, "base bootconfig/footer SHA mismatch")
    base_entries = cpio_entries(__import__("gzip").decompress(base_archive))

    dt = build_dt_evidence(base)
    new_persist = transform_persist_script(base_entries)

    packed_records = []
    for name, fields, data, record in base_entries:
        if name == b"fx3-persist.sh":
            record = cpio_record(fields, name, new_persist)
        packed_records.append(record)
    new_cpio_raw = b"".join(packed_records)
    parsed = cpio_entries(new_cpio_raw)
    require(len(parsed) == len(base_entries), "CPIO member count changed while packing")
    require([x[0] for x in parsed] == [x[0] for x in base_entries], "CPIO member order changed while packing")

    compressed = gzip_deterministic(new_cpio_raw)
    compressed += bytes(-len(compressed) % 4)
    new_ramdisk = compressed + base_footer
    (WORK / "camera-neon1.cpio.gz").write_bytes(compressed)
    (WORK / "camera-neon1-initrd-with-bootconfig").write_bytes(new_ramdisk)

    header = bytearray(base_bytes[:PAGE])
    struct.pack_into("<I", header, 16, len(new_ramdisk))
    dtb = dt["camera_raw"].read_bytes()
    struct.pack_into("<I", header, 1648, len(dtb))
    new_sections = {
        "kernel": base["kernel"],
        "ramdisk": new_ramdisk,
        "second": base["second"],
        "recovery_dtbo": base["recovery_dtbo"],
        "dtb": dtb,
    }
    image = packed_image(header, new_sections)
    require(len(image) <= MAX_IMAGE_BYTES, f"image length {len(image)} exceeds cap {MAX_IMAGE_BYTES}")
    tmp = OUT_IMG.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    tmp.replace(OUT_IMG)
    out_sha = sha256_bytes(image)
    OUT_IMG.with_suffix(".img.sha256").write_text(f"{out_sha}  {OUT_IMG.name}\n")

    stage_modules()
    manifest = {
        "output_image": str(OUT_IMG),
        "output_sha256": out_sha,
        "output_size": len(image),
        "base_image": str(BASE_IMG),
        "base_sha256": base_sha,
        "kernel_sha256": KERNEL_SHA,
        "dtb_sha256": sha256_bytes(dtb),
        "dtb_size": len(dtb),
        "ramdisk_size": len(new_ramdisk),
        "footer_sha256": sha256_bytes(base_footer),
        "camera_dtbo_sha256": sha256_file(CAMDT),
        "stock_dtbo_sha256": sha256_file(STOCK_DTBO),
        "camera_effective_sha256": sha256_file(dt["camera_effective"]),
        "module_stage_dir": str(MODULE_STAGE_DIR),
        "modules": {
            "camcc-sm8250.ko": {"size": CAMCC_SIZE, "sha256": CAMCC_SHA},
            "camera.ko": {"size": CAMERA_SIZE, "sha256": CAMERA_SHA},
        },
        "dt_diff_rows": len(dt["diff_rows"]),
        "note": "pack complete; run validate-camera-neon1.py for independent readback and ABI gate",
    }
    (IMPL / "pack-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    print("PACK CAMERA-NEON1 COMPLETE")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"PACK CAMERA-NEON1 FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
