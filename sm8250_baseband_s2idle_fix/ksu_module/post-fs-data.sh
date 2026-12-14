#!/system/bin/sh
MODDIR=${0%/*}
LOG=/data/local/tmp/fx3_mhi_pci.log
{
echo "=== $(date '+%F %T') post-fs-data up=$(cut -d' ' -f1 /proc/uptime)"
if grep -q '^mhi_pci_generic ' /proc/modules; then
    echo "legacy mhi_pci_generic already loaded (boot without module_blacklist?) - skipping r7"
elif grep -q '^fx3_mhi_pci ' /proc/modules; then
    echo "fx3_mhi_pci already loaded"
else
    insmod "$MODDIR/fx3_mhi_pci.ko" && echo "insmod fx3_mhi_pci ok" || echo "insmod fx3_mhi_pci FAILED rc=$?"
fi
/vendor/bin/modprobe -a -d /vendor/lib/modules/5.15 fx3_rmnet_ctl fx3_mhi_net rmnet
echo "modprobe mhi clients rc=$?"
grep -E '^(fx3_mhi_pci|mhi_pci_generic|fx3_rmnet_ctl|fx3_mhi_net|rmnet|mhi_dev_uci) ' /proc/modules
} >> "$LOG" 2>&1
