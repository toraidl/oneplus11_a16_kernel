#!/bin/bash
# scan ramoops DDR region for FX3_PMSG marker using fx3pmem on stock device
# usage: scan-ddr.sh
SER=7f95dee9
adb -s $SER shell 'su -c "insmod /data/local/tmp/fx3pmem.ko 2>/dev/null; echo ok"' >/dev/null 2>&1
# ramoops 0xB0000000 + 0x400000. scan in 4096 chunks, on-device loop for speed
adb -s $SER shell 'su -c "
found=none
addr=0xb0000000
end=0xb0400000
while [ \$((addr)) -lt \$((end)) ]; do
  hx=\$(printf 0x%x \$addr)
  echo R \$hx 4096 > /proc/fx3pmem
  data=\$(cat /proc/fx3pmem)
  case \$data in
    *4658335f504d5347*) echo FOUND-at-\$hx; echo \"\$data\" | head -c 400; echo; found=yes; break;;
  esac
  addr=\$((addr+4096))
done
echo scan-done-\$found
"' 2>&1 | tr -d '\r' | head -10
