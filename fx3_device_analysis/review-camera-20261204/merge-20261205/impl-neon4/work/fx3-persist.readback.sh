#!/system/bin/sh
# FX3 persistent capture, ramdisk edition.
# Started by the /init sampler once /data is mounted. Runs as root (PID 1's
# child), so it needs no KernelSU: the same mechanism that writes the reserve
# diagnostics also keeps a readable log on /data across USB loss and reboots.
D=/data/local/tmp/fx3log
PATH=/system/bin:/system/xbin:/vendor/bin:$PATH

mkdir -p "$D" 2>/dev/null || exit 0

# single instance per boot
if [ -f "$D/pid" ]; then
  p=$(cat "$D/pid" 2>/dev/null)
  [ -n "$p" ] && [ -d "/proc/$p" ] && exit 0
fi
echo $$ > "$D/pid"

stamp() { date -u +%FT%TZ; }

# ---- late module loader -------------------------------------------------
# Non-boot-critical modules live on /data so the 96 MiB boot partition does
# not have to carry them. Best effort: a missing /data, a missing directory or
# a failing insmod must never stop the boot or the capture.

# ---- force-bind the QUP wrappers ---------------------------------------
# The built-in geni_se_qup driver only matches "qcom,geni-se-qup", while this
# board's DT uses "qcom,qupv3-geni-se". Writing to /sys/.../bind bypasses the
# of_match check, so the wrapper probes and its SE children become usable.
BOUND=0
for d in /sys/bus/platform/devices/*qupv3*_geni_se /sys/bus/platform/devices/*qupv3*_geni_se@*; do
  [ -e "$d" ] || continue
  n=$(basename "$d")
  [ -e "$d/driver" ] && continue
  echo "$n" > /sys/bus/platform/drivers/geni_se_qup/bind 2>>"$D/qupbind.log"
  echo "$(stamp) bind $n rc=$?" >> "$D/qupbind.log"
  BOUND=$((BOUND+1))
done
echo "$(stamp) qup bind attempts=$BOUND" >> "$D/qupbind.log"

MODDIR=/data/local/tmp/fx3mods
if [ -d "$MODDIR" ]; then
  echo "=== $(stamp) module load begin" >> "$D/modload.log"
  OVRDIR=/lib/modules/5.15/fx3_override
  for m in $(ls "$MODDIR"/*.ko 2>/dev/null | sort); do
    bn=$(basename "$m")
    src="$m"
    tag=""
    if [ -f "$OVRDIR/$bn" ]; then
      src="$OVRDIR/$bn"
      tag=" (ramdisk-override)"
    fi
    /system/bin/insmod "$src" >> "$D/modload.log" 2>&1
    echo "$(stamp) insmod $bn$tag rc=$?" >> "$D/modload.log"
  done
  echo "=== $(stamp) module load end" >> "$D/modload.log"
else
  echo "$(stamp) no $MODDIR, skipping late modules" >> "$D/modload.log"
fi


# ---- bounded Stage-1 camera module attempt ----------------------------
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
SUPPLIER_WAIT_BOUND=35
CAMCC_INSMOD_BOUND=20
CAMCC_BIND_BOUND=15
CAMERA_INSMOD_BOUND=35
GRAPH_SETTLE_BOUND=20
CAMERA_CLAIM=/dev/fx3-camera-attempt

# Stage-1 camera deferred-consumer filter.  Rows are split at the first tab
# and only the consumer device name is matched.  Supplier text is preserved in
# the log but cannot make an unrelated consumer a camera blocker; in particular
# PM8009/regulator-dbb1 rows are diagnostic only.  The list contains the exact
# camera hardware, clock, RPMh, GDSC, SMMU, ICC and Kona-TLMM device identities.
CAMERA_DEFERRED_RE='(^|[:.])(100000\.qcom,gcc|15000000\.apps-smmu|f000000\.pinctrl|88e7000\.refgen-regulator|9100000\.interconnect|1500000\.interconnect|1740000\.interconnect|2\.interconnect|interconnect@9100000|interconnect@1500000|interconnect@1740000|interconnect@2|ad00000\.qcom,camcc|ad0c144\.qcom,gdsc|ad0a004\.qcom,gdsc|ad0b004\.qcom,gdsc|ac40000\.qcom,cam-cpas|ac4d000\.qcom,cpas-cdm0|ac4f000\.qcom,cci|ac50000\.qcom,cci|ac6a000\.qcom,csiphy|ac6c000\.qcom,csiphy|ac6e000\.qcom,csiphy|ac70000\.qcom,csiphy|ac72000\.qcom,csiphy|ac74000\.qcom,csiphy|acb5200\.qcom,csid0|acb4000\.qcom,ife0|acc4200\.qcom,csid1|acc3000\.qcom,ife1|acd9200\.qcom,csid-lite0|acd9000\.qcom,ife-lite0|acdb400\.qcom,csid-lite1|acdb200\.qcom,ife-lite1|ac53000\.qcom,jpegenc|ac57000\.qcom,jpegdma|ac5f000\.qcom,fd|qcom,cam-req-mgr|qcom,cam-sync|qcom,cam-isp|qcom,cam-jpeg|qcom,cam-fd|qcom,cam-cdm-intf|qcom,cam_smmu|clock-controller|qcom,rpmhclk|rpmh-regulator-(mxlvl|mmcxlvl|ldoa9))$'

camlog() {
  line="$(stamp) camera_stage2 boot=${CAMERA_BOOTID:-unknown} attempt=${CAMERA_ATTEMPT:-none} uptime=$(cut -d' ' -f1 /proc/uptime 2>/dev/null) $*"
  echo "$line" >> "$D/modload.log"
  echo "$line" >> "$D/boot.txt"
}

now_cs() {
  _up=0
  _rest=""
  read -r _up _rest < /proc/uptime 2>/dev/null || { echo 0; return; }
  _sec=${_up%.*}
  _cs=${_up#*.}
  case "$_sec" in ''|*[!0-9]*) _sec=0 ;; esac
  case "$_cs" in ''|*[!0-9]*) _cs=0 ;; esac
  # dash treats zero-padded integers as octal; /proc/uptime prints centiseconds
  # as two digits, so 08/09 must be canonicalized before arithmetic.
  case "$_cs" in 0?) _cs=${_cs#0} ;; esac
  [ -n "$_cs" ] || _cs=0
  echo $((_sec * 100 + _cs))
}

elapsed_ms_since() {
  echo $(( ($(now_cs) - $1) * 10 ))
}

remaining_ms_to() {
  rem=$(( ($1 - $(now_cs)) * 10 ))
  [ "$rem" -lt 0 ] && rem=0
  echo "$rem"
}

proc_state() {
  [ -r "/proc/$1/status" ] || return 1
  while read -r key rest; do
    if [ "$key" = "State:" ]; then
      echo "${rest%% *}"
      return 0
    fi
  done < "/proc/$1/status" 2>/dev/null
  return 1
}

capture_proc_snapshot() {
  pid=$1
  tag=$2
  [ -n "$pid" ] && [ -d "/proc/$pid" ] || return 0
  state=$(proc_state "$pid")
  wchan=$(cat "/proc/$pid/wchan" 2>/dev/null)
  camlog "proc_snapshot tag=$tag pid=$pid state=${state:-unknown} wchan=${wchan:-unknown}"
  if [ -r "/proc/$pid/stack" ]; then
    stack=$(cat "/proc/$pid/stack" 2>/dev/null | tr '\n' ';')
    camlog "proc_stack tag=$tag pid=$pid stack=${stack:-unavailable}"
  fi
}

camera_terminal() {
  [ -f "$CAMERA_CLAIM/terminal" ] && return 0
  camlog "end $*"
  echo "$*" > "$CAMERA_CLAIM/terminal" 2>/dev/null
}

read_modules_once() {
  MODULES_SNAPSHOT=$(cat /proc/modules 2>/dev/null)
}

module_live() {
  want=$1
  found=1
  while read -r name rest; do
    if [ "$name" = "$want" ]; then
      case "$rest" in
        *" Live "*) found=0 ;;
      esac
      break
    fi
  done <<EOF_MODULES
$MODULES_SNAPSHOT
EOF_MODULES
  return $found
}

build_platform_snapshot() {
  PLATFORM_SNAPSHOT=""
  for dev in /sys/bus/platform/devices/*; do
    [ -e "$dev/of_node" ] || continue
    oflink=$(readlink "$dev/of_node" 2>/dev/null)
    drvlink=""
    [ -e "$dev/driver" ] && drvlink=$(readlink "$dev/driver" 2>/dev/null)
    PLATFORM_SNAPSHOT="$PLATFORM_SNAPSHOT${dev##*/}|$oflink|$drvlink
"
  done
}

platform_of_bound() {
  tail=$1
  found=""
  while IFS='|' read -r pname oflink drvlink; do
    [ -n "$pname" ] || continue
    case "$oflink" in
      *"$tail")
        if [ -n "$drvlink" ]; then
          found=$pname
          break
        fi
        ;;
    esac
  done <<EOF_PLATFORM
$PLATFORM_SNAPSHOT
EOF_PLATFORM
  [ -n "$found" ] || return 1
  echo "$found"
  return 0
}

need_platform() {
  tail=$1
  label=$2
  alt=$3
  if [ -n "$alt" ]; then
    platform_of_bound "$tail" >/dev/null 2>&1 || platform_of_bound "$alt" >/dev/null 2>&1 || UNBOUND_SUPPLIERS="$UNBOUND_SUPPLIERS $label"
  else
    platform_of_bound "$tail" >/dev/null 2>&1 || UNBOUND_SUPPLIERS="$UNBOUND_SUPPLIERS $label"
  fi
}

camera_supplier_state() {
  missing=""
  for mod in clk_qcom qcom_scm qcom_iommu_util mem_buf_dev qcom_rpmh clk_rpmh gdsc_regulator rpmh_regulator arm_smmu gcc_sm8250 icc_bcm_voter icc_rpmh qnoc_qos qnoc_kona pinctrl_kona; do
    module_live "$mod" || missing="$missing $mod"
  done
  UNBOUND_SUPPLIERS=""
  need_platform "/soc/qcom,gcc@100000" gcc-sm8250
  need_platform "/soc/rsc@18200000/drv@2/clock-controller" rpmh-clk "/soc/rsc@18200000/qcom,rpmhclk"
  need_platform "/soc/rsc@18200000/drv@2/rpmh-regulator-mxlvl" rpmh-regulator-mxlvl "/soc/rsc@18200000/rpmh-regulator-mxlvl"
  need_platform "/soc/rsc@18200000/drv@2/rpmh-regulator-mmcxlvl" rpmh-regulator-mmcxlvl "/soc/rsc@18200000/rpmh-regulator-mmcxlvl"
  need_platform "/soc/rsc@18200000/drv@2/rpmh-regulator-ldoa9" rpmh-regulator-ldoa9 "/soc/rsc@18200000/rpmh-regulator-ldoa9"
  need_platform "/soc/refgen-regulator@88e7000" refgen-regulator
  need_platform "/soc/qcom,gdsc@ad0c144" gdsc-titan
  need_platform "/soc/qcom,gdsc@ad0a004" gdsc-ife0
  need_platform "/soc/qcom,gdsc@ad0b004" gdsc-ife1
  need_platform "/soc/apps-smmu@15000000" apps-smmu
  need_platform "/soc/pinctrl@f000000" kona-pinctrl
  need_platform "/soc/interconnect@9100000" icc-gem_noc
  need_platform "/soc/interconnect@1500000" icc-config_noc
  need_platform "/soc/interconnect@1740000" icc-mmss_noc
  need_platform "/soc/interconnect@2" icc-mc_virt
  echo "missing_modules=${missing:-none} unbound=${UNBOUND_SUPPLIERS:-none}"
  [ -z "$missing" ] && [ -z "$UNBOUND_SUPPLIERS" ]
}

camera_deferred_state() {
  f=/sys/kernel/debug/devices_deferred
  if [ ! -r "$f" ]; then
    echo "read=unavailable blockers=none unrelated=none"
    return 2
  fi
  blockers=""
  unrelated=""
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    consumer=$(printf '%s\n' "$line" | cut -f1)
    reason=$(printf '%s\n' "$line" | cut -f2-)
    clean=$(printf '%s %s' "$consumer" "$reason" | tr '\t' ' ')
    if printf '%s\n' "$consumer" | grep -Eq "$CAMERA_DEFERRED_RE"; then
      blockers="$blockers$consumer<$reason>;"
    else
      unrelated="$unrelated$consumer<ignored:not-camera-stage1-dependency;$reason>;"
    fi
  done < "$f"
  echo "read=ok blockers=${blockers:-none} unrelated=${unrelated:-none}"
  [ -z "$blockers" ]
}

dt_prop_has() {
  file=$1
  want=$2
  [ -r "$file" ] || return 1
  vals=$(tr '\000' ' ' < "$file" 2>/dev/null)
  case " $vals " in
    *" $want "*) return 0 ;;
  esac
  return 1
}

camera_dt_check() {
  base=/sys/firmware/devicetree/base/soc
  sync=no
  camcc=no
  smmu=no
  cpas_icc=missing
  dt_prop_has "$base/qcom,cam-sync/compatible" "qcom,cam-sync" && sync=yes
  dt_prop_has "$base/qcom,camcc@ad00000/compatible" "qcom,camcc-kona-v2" && camcc=yes
  dt_prop_has "$base/qcom,cam_smmu/compatible" "qcom,msm-cam-smmu" && smmu=yes
  [ -r "$base/qcom,cam-cpas@ac40000/interconnects" ] && cpas_icc=present
  rc=0
  [ "$sync" = yes ] && [ "$camcc" = yes ] && [ "$smmu" = yes ] && [ "$cpas_icc" = present ] || rc=1
  camlog "dt_check rc=$rc sync=$sync camcc_clocks=$camcc cpas_icc=$cpas_icc smmu=$smmu"
  return $rc
}

verify_camera_file() {
  path=$1
  want_size=$2
  want_sha=$3
  tag=$4
  camlog "verify_begin tag=$tag path=$path"
  if [ ! -f "$path" ]; then
    camlog "verify_end tag=$tag rc=1 size=missing sha256=missing"
    return 1
  fi
  size=$(stat -c %s "$path" 2>/dev/null)
  if [ "$size" != "$want_size" ]; then
    camlog "verify_end tag=$tag rc=1 size=${size:-unknown} sha256=bad_size expected=$want_size"
    return 1
  fi
  sumout=$(sha256sum "$path" 2>/dev/null)
  sum=${sumout%% *}
  if [ "$sum" != "$want_sha" ]; then
    camlog "verify_end tag=$tag rc=1 size=$size sha256=${sum:-unknown} expected=$want_sha"
    return 1
  fi
  camlog "verify_end tag=$tag rc=0 size=$size sha256=$sum"
  return 0
}

insmod_bounded() {
  ko=$1
  tag=$2
  limit=$3
  startcs=$(now_cs)
  maxcs=$((limit * 100))
  tmp="$CAMERA_CLAIM/insmod-$tag"
  rm -f "$tmp.rc" "$tmp.child" "$tmp.wrapper"
  camlog "insmod_begin tag=$tag pid=pending bound_ms=$((limit * 1000))"
  ( /system/bin/insmod "$ko" >> "$D/modload.log" 2>&1 &
    echo $! > "$tmp.child"
    wait $!
    echo $? > "$tmp.rc" ) &
  wpid=$!
  echo "$wpid" > "$tmp.wrapper"
  echo "$wpid" > "$CAMERA_CLAIM/wrapper.pid"
  rc=124
  while :; do
    if [ -f "$tmp.rc" ]; then
      rc=$(cat "$tmp.rc" 2>/dev/null)
      break
    fi
    state=$(proc_state "$wpid")
    if [ -z "$state" ] || [ "$state" = "Z" ]; then
      if [ -f "$tmp.rc" ]; then rc=$(cat "$tmp.rc" 2>/dev/null); else rc=125; fi
      break
    fi
    elapsedcs=$(( $(now_cs) - startcs ))
    if [ "$elapsedcs" -ge "$maxcs" ]; then
      child=$(cat "$tmp.child" 2>/dev/null)
      capture_proc_snapshot "$child" "${tag}_insmod_timeout_child"
      capture_proc_snapshot "$wpid" "${tag}_insmod_timeout_wrapper"
      [ -n "$child" ] && kill "$child" 2>/dev/null
      sleep 1
      [ -n "$child" ] && kill -9 "$child" 2>/dev/null
      kill "$wpid" 2>/dev/null
      sleep 1
      kill -9 "$wpid" 2>/dev/null
      rc=124
      break
    fi
    sleep 1
  done
  wait "$wpid" 2>/dev/null
  child=$(cat "$tmp.child" 2>/dev/null)
  childstate=exited
  [ -n "$child" ] && [ -d "/proc/$child" ] && childstate=$(proc_state "$child")
  case "$rc" in
    ''|*[!0-9]*) rc=125 ;;
  esac
  rm -f "$tmp.rc" "$tmp.child" "$tmp.wrapper"
  camlog "insmod_end tag=$tag rc=$rc elapsed_ms=$(( ($(now_cs) - startcs) * 10 )) process_state=${childstate:-unknown}"
  return "$rc"
}

graph_state() {
  crm=missing
  syncdev=missing
  models=""
  videos=""
  subdevs=""
  for f in /sys/class/video4linux/*/name; do
    [ -r "$f" ] || continue
    n=$(cat "$f" 2>/dev/null)
    videos="$videos$n;"
    [ "$n" = "cam-req-mgr" ] && crm=present
    [ "$n" = "cam_sync" ] && syncdev=present
  done
  for f in /sys/class/media/*/model; do
    [ -r "$f" ] || continue
    n=$(cat "$f" 2>/dev/null)
    models="$models$n;"
  done
  for d in /dev/v4l-subdev*; do
    [ -e "$d" ] || continue
    subdevs="$subdevs${d##*/};"
  done
  echo "crm=$crm sync=$syncdev media=${models:-none} subdevs=${subdevs:-none} video=${videos:-none}"
}

log_camera_bindings() {
  build_platform_snapshot
  for spec in \
    "/soc/qcom,cam-req-mgr|cam-req-mgr" \
    "/soc/qcom,cam-sync|cam-sync" \
    "/soc/qcom,cam-isp|cam-isp" \
    "/soc/qcom,cam-jpeg|cam-jpeg" \
    "/soc/qcom,cam-fd|cam-fd" \
    "/soc/qcom,cci@ac4f000|cci0" \
    "/soc/qcom,cci@ac50000|cci1" \
    "/soc/qcom,cam_smmu|cam-smmu" \
    "/soc/qcom,cam-cpas@ac40000|cam-cpas" \
    "/soc/qcom,cpas-cdm0@ac4d000|cpas-cdm0"; do
    tail=${spec%%|*}
    label=${spec##*|}
    dev=$(platform_of_bound "$tail")
    camlog "binding component=$label device=${dev:-unbound}"
  done
}

camera_stage1_worker() {
  startcs=$(now_cs)
  deadlinecs=$CAMERA_DEADLINE_CS
  dfline=$(df -k /data 2>/dev/null | tail -n 1)
  camlog "data_df ${dfline:-unavailable}"
  camera_dt_check || {
    camera_terminal "result=skip reason=dt_check elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  }

  supplier_deadline=$((startcs + SUPPLIER_WAIT_BOUND * 100))
  [ "$supplier_deadline" -gt "$deadlinecs" ] && supplier_deadline=$deadlinecs
  poll=0
  ready=0
  state=""
  state_rc=1
  deferred="read=unavailable blockers=none unrelated=none"
  deferred_rc=2
  deferred_saved=0
  while [ "$(now_cs)" -lt "$supplier_deadline" ]; do
    poll=$((poll + 1))
    remaining=$(remaining_ms_to "$deadlinecs")
    camlog "probe_begin part=modules poll=$poll remaining_ms=$remaining"
    ps=$(now_cs)
    read_modules_once
    modrc=$?
    camlog "probe_end part=modules rc=$modrc elapsed_ms=$(( ($(now_cs) - ps) * 10 )) missing=pending unbound=pending"
    camlog "probe_begin part=platform poll=$poll remaining_ms=$(remaining_ms_to "$deadlinecs")"
    ps=$(now_cs)
    build_platform_snapshot
    platrc=$?
    camlog "probe_end part=platform rc=$platrc elapsed_ms=$(( ($(now_cs) - ps) * 10 )) missing=pending unbound=pending"
    state=$(camera_supplier_state)
    state_rc=$?
    camlog "probe_end part=supplier_eval rc=$state_rc elapsed_ms=0 $state"
    camlog "probe_begin part=deferred poll=$poll remaining_ms=$(remaining_ms_to "$deadlinecs")"
    ps=$(now_cs)
    deferred=$(camera_deferred_state)
    deferred_rc=$?
    if [ "$deferred_saved" = 0 ] && [ -r /sys/kernel/debug/devices_deferred ]; then
      cp /sys/kernel/debug/devices_deferred "$D/devices_deferred.$CAMERA_BOOTID.txt" 2>/dev/null
      deferred_saved=1
    fi
    camlog "probe_end part=deferred rc=$deferred_rc elapsed_ms=$(( ($(now_cs) - ps) * 10 )) missing=none unbound=none"
    camlog "deferred_summary $deferred"
    if [ "$state_rc" -eq 0 ] && [ "$deferred_rc" -ne 1 ]; then
      ready=1
      break
    fi
    remcs=$((supplier_deadline - $(now_cs)))
    [ "$remcs" -le 0 ] && break
    [ "$remcs" -gt 200 ] && sleep 2 || sleep 1
  done
  camlog "supplier_wait ready=$ready remaining_ms=$(remaining_ms_to "$deadlinecs") state_rc=$state_rc state=\"$state\" deferred_rc=$deferred_rc deferred=\"$deferred\""
  if [ "$ready" != "1" ]; then
    camera_terminal "result=skip reason=supplier_timeout elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi

  files_ok=1
  verify_camera_file "$CAMCC_KO" "$CAMCC_SIZE" "$CAMCC_SHA256" camcc || files_ok=0
  verify_camera_file "$CAMERA_KO" "$CAMERA_SIZE" "$CAMERA_SHA256" camera || files_ok=0
  if [ "$files_ok" != "1" ]; then
    camera_terminal "result=skip reason=module_file_verification elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi

  read_modules_once
  duplicate=""
  module_live camcc_sm8250 && duplicate="$duplicate camcc_sm8250"
  module_live camera && duplicate="$duplicate camera"
  if [ -n "$duplicate" ]; then
    camera_terminal "result=skip reason=unexpected_duplicate modules=\"$duplicate\" elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi

  remainingcs=$((deadlinecs - $(now_cs)))
  if [ "$remainingcs" -le 0 ]; then
    camera_terminal "result=skip reason=deadline_before_camcc elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi
  limit=$((remainingcs / 100))
  [ "$limit" -gt "$CAMCC_INSMOD_BOUND" ] && limit=$CAMCC_INSMOD_BOUND
  [ "$limit" -lt 1 ] && limit=1
  insmod_bounded "$CAMCC_KO" camcc "$limit"
  camcc_rc=$?
  if [ "$camcc_rc" -ne 0 ]; then
    camera_terminal "result=error reason=camcc_insmod rc=$camcc_rc elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi

  bind_end=$(( $(now_cs) + CAMCC_BIND_BOUND * 100 ))
  [ "$bind_end" -gt "$deadlinecs" ] && bind_end=$deadlinecs
  camcc_dev=""
  while [ "$(now_cs)" -le "$bind_end" ]; do
    build_platform_snapshot
    camcc_dev=$(platform_of_bound "/soc/qcom,camcc@ad00000")
    [ -n "$camcc_dev" ] && break
    sleep 1
  done
  if [ -z "$camcc_dev" ]; then
    camera_terminal "result=error reason=camcc_bind_timeout compatible=qcom,camcc-kona-v2 elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi
  camcc_drv=$(readlink "/sys/bus/platform/devices/$camcc_dev/driver" 2>/dev/null)
  camlog "camcc_bind device=$camcc_dev of_path=/soc/qcom,camcc@ad00000 driver=${camcc_drv##*/}"

  remainingcs=$((deadlinecs - $(now_cs)))
  if [ "$remainingcs" -le 0 ]; then
    camera_terminal "result=skip reason=deadline_before_camera elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi
  limit=$((remainingcs / 100))
  [ "$limit" -gt "$CAMERA_INSMOD_BOUND" ] && limit=$CAMERA_INSMOD_BOUND
  [ "$limit" -lt 1 ] && limit=1
  insmod_bounded "$CAMERA_KO" camera "$limit"
  camera_rc=$?
  if [ "$camera_rc" -ne 0 ]; then
    camera_terminal "result=error reason=camera_insmod rc=$camera_rc elapsed_ms=$(elapsed_ms_since "$startcs")"
    return 0
  fi

  read_modules_once
  camera_loaded=no
  module_live camera && camera_loaded=yes
  camlog "camera_module_loaded loaded=$camera_loaded rc=$camera_rc"
  graph_end=$(( $(now_cs) + GRAPH_SETTLE_BOUND * 100 ))
  [ "$graph_end" -gt "$deadlinecs" ] && graph_end=$deadlinecs
  graph_ready=0
  graph=""
  while [ "$(now_cs)" -le "$graph_end" ]; do
    graph=$(graph_state)
    case "$graph" in
      *crm=present*sync=present*) graph_ready=1; break ;;
    esac
    sleep 2
  done
  log_camera_bindings
  camlog "graph $graph missing=$( [ "$graph_ready" = 1 ] && echo none || echo crm_sync_media )"
  if [ "$graph_ready" = 1 ]; then
    camera_terminal "result=graph_ready reason=crm_sync_media_present elapsed_ms=$(elapsed_ms_since "$startcs")"
  else
    camera_terminal "result=error reason=graph_timeout elapsed_ms=$(elapsed_ms_since "$startcs")"
  fi
  return 0
}

camera_stage1_supervisor() {
  CAMERA_BOOTID=$1
  CAMERA_LOADER_SHA=$2
  CAMERA_LAUNCHER=$3
  CAMERA_ATTEMPT="camera-neon2-$$"
  CAMERA_DEADLINE_CS=$(( $(now_cs) + CAMERA_TIME_BOUND * 100 ))
  export CAMERA_DEADLINE_CS 2>/dev/null || true
  camera_stage1_worker &
  wpid=$!
  echo "$wpid" > "$CAMERA_CLAIM/worker.pid" 2>/dev/null
  camlog "begin boot=$CAMERA_BOOTID attempt=$CAMERA_ATTEMPT loader_sha256=$CAMERA_LOADER_SHA launcher=$CAMERA_LAUNCHER pid=$wpid deadline_uptime=$((CAMERA_DEADLINE_CS / 100))"
  timedout=0
  while :; do
    [ -f "$CAMERA_CLAIM/terminal" ] && break
    state=$(proc_state "$wpid")
    if [ -z "$state" ] || [ "$state" = "Z" ]; then
      break
    fi
    if [ "$(now_cs)" -ge "$CAMERA_DEADLINE_CS" ]; then
      timedout=1
      child=$(cat "$CAMERA_CLAIM/insmod-camcc.child" "$CAMERA_CLAIM/insmod-camera.child" 2>/dev/null | tail -n 1)
      capture_proc_snapshot "$wpid" worker_timeout
      [ -n "$child" ] && capture_proc_snapshot "$child" insmod_child_timeout
      [ -n "$child" ] && kill "$child" 2>/dev/null
      kill "$wpid" 2>/dev/null
      sleep 1
      [ -n "$child" ] && kill -9 "$child" 2>/dev/null
      kill -9 "$wpid" 2>/dev/null
      camera_terminal "result=error reason=worker_timeout elapsed_ms=$((CAMERA_TIME_BOUND * 1000))"
      break
    fi
    sleep 1
  done
  wait "$wpid" 2>/dev/null
  wrc=$?
  if [ ! -f "$CAMERA_CLAIM/terminal" ]; then
    camera_terminal "result=error reason=worker_exit rc=$wrc elapsed_ms=$(( ($(now_cs) - (CAMERA_DEADLINE_CS - CAMERA_TIME_BOUND * 100)) * 10 ))"
  fi
  camlog "supervisor_exit worker_rc=$wrc timeout=$timedout"
}

camera_stage1_launch() {
  CAMERA_BOOTID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
  CAMERA_ATTEMPT=none
  launcher_path=$0
  sumout=$(sha256sum "$launcher_path" 2>/dev/null)
  loader_sha=${sumout%% *}
  [ -n "$loader_sha" ] || loader_sha=unavailable
  if mkdir "$CAMERA_CLAIM" 2>/dev/null; then
    echo "$CAMERA_BOOTID" > "$CAMERA_CLAIM/boot_id" 2>/dev/null
    echo "$loader_sha" > "$CAMERA_CLAIM/loader_sha256" 2>/dev/null
    echo "$launcher_path" > "$CAMERA_CLAIM/launcher" 2>/dev/null
    camlog "launcher_claimed path=$launcher_path loader_sha256=$loader_sha"
    camera_stage1_supervisor "$CAMERA_BOOTID" "$loader_sha" "$launcher_path" &
  else
    if [ -d "$CAMERA_CLAIM" ]; then
      camlog "end result=skip reason=already_attempted elapsed_ms=0"
    else
      camlog "end result=skip reason=claim_failed elapsed_ms=0"
    fi
  fi
}

echo "=== start $(stamp) kernel=$(uname -r) uptime=$(cut -d' ' -f1 /proc/uptime) boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)" >> "$D/boot.txt"

# ---- post-boot hygiene: disarm 900s observation watchdog ----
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

# logcat owns its file so rotation is atomic; a shell pipe would lose the tail
( while true; do
    /system/bin/logcat -b all -v epoch -f "$D/logcat.txt" -r 4096 -n 6
    echo "$(stamp) logcat_exit_$?" >> "$D/boot.txt"
    sleep 2
  done ) &

# kernel log
( while true; do
    /system/bin/dmesg -w >> "$D/kmsg.txt" 2>/dev/null
    sleep 2
  done ) &

# keep kmsg bounded at 32 MiB
( while true; do
    sleep 30
    if [ -f "$D/kmsg.txt" ]; then
      s=$(stat -c %s "$D/kmsg.txt" 2>/dev/null || echo 0)
      [ "${s:-0}" -gt 33554432 ] && { tail -c 16777216 "$D/kmsg.txt" > "$D/kmsg.tmp"; mv "$D/kmsg.tmp" "$D/kmsg.txt"; }
    fi
    sync
  done ) &

# state snapshot every 5 s: the cross-check when a stream dies
( while true; do
    {
      echo "=== $(stamp) uptime=$(cut -d' ' -f1 /proc/uptime) done=$(getprop sys.boot_completed)"
      echo "cap=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null) st=$(cat /sys/class/power_supply/battery/status 2>/dev/null)"
      echo "wake=$(dumpsys power 2>/dev/null | grep -m1 mWakefulness=) bright=$(cat /sys/class/backlight/panel0-backlight/brightness 2>/dev/null)"
      echo "top=$(dumpsys activity activities 2>/dev/null | grep -m1 topResumedActivity)"
      echo "ss=$(pidof system_server) zygote=$(getprop init.svc.zygote) adbd=$(getprop init.svc.adbd)"
      echo "udc=$(cat /sys/class/udc/*/state 2>/dev/null) load=$(cut -d' ' -f1-3 /proc/loadavg)"
    } >> "$D/state.txt" 2>&1
    s=$(stat -c %s "$D/state.txt" 2>/dev/null || echo 0)
    [ "${s:-0}" -gt 8388608 ] && { tail -c 4194304 "$D/state.txt" > "$D/state.tmp"; mv "$D/state.tmp" "$D/state.txt"; }
    sleep 5
  done ) &

# Start the bounded camera attempt only after the capture loops above are running.
( camera_stage1_launch ) &

while true; do sleep 30; sync; done
