#!/bin/bash
# watch for ACM enumeration during test
for i in $(seq 1 90); do
  if ls /dev/ttyACM* >/dev/null 2>&1 || lsusb 2>/dev/null | grep -qi 1209; then
    echo "ACM-APPEARED at $((i*2))s"; lsusb | grep -i 1209; exit 0
  fi
  sleep 2
done
echo "no-acm-in-180s"
