#!/system/bin/sh
# Snapshot the PREVIOUS boot's kernel log slot from opporeserve5 (PHOENIX2.0).
# Layout: header at 4 MiB (1 block), 8 slots x 2 MiB, slot = bootcount % 8.
# Runs at late boot from /data/adb/service.d, after oplus_kmsg_wb bumped bootcount.
D=/data/local/tmp/fx3_crash
PART=/dev/block/by-name/opporeserve5
KEEP=10
[ -b "$PART" ] || exit 0
case "$D" in /data/local/tmp/*) : ;; *) exit 1 ;; esac
mkdir -p "$D" 2>/dev/null
bc=$(dd if="$PART" bs=4096 skip=1024 count=1 2>/dev/null | od -An -tu8 -N8 | tr -d ' \n')
case "$bc" in ''|*[!0-9]*) exit 0 ;; esac
prev=$(( (bc - 1) % 8 ))
start=$(( 1025 + prev * 512 ))
ts=$(date +%Y%m%d-%H%M%S)
out="$D/$ts"
mkdir -p "$out" || exit 0
dd if="$PART" bs=4096 skip="$start" count=512 of="$out/slot.bin" 2>/dev/null
[ -s "$out/slot.bin" ] || {
    case "$out" in "$D"/*) [ -d "$out" ] && rm -rf -- "$out" ;; esac
    exit 0
}
printf 'bootcount=%s previous_slot=%s captured=%s\n' "$bc" "$prev" "$ts" > "$out/meta.txt"
chmod 755 "$out" 2>/dev/null; chmod 644 "$out/slot.bin" "$out/meta.txt" 2>/dev/null
chmod 755 "$D" 2>/dev/null
sync
ls -1dt "$D"/*/ 2>/dev/null | tail -n +$((KEEP+1)) | while IFS= read -r d; do
    case "$d" in
        "$D"/*) [ -n "$d" ] && [ -d "$d" ] && rm -rf -- "$d" ;;
        *) : ;;
    esac
done
