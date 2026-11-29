#!/bin/bash
# pull reserve5 (sdf17) head and parse FX3RDR01 payload
SER=7f95dee9
mkdir -p reserve5-readback
adb -s $SER shell 'su -c "dd if=/dev/sdf17 bs=4096 count=64 2>/dev/null"' 2>/dev/null | tr -d '\r' > reserve5-readback/sdf17-head.bin
ls -la reserve5-readback/sdf17-head.bin | awk '{print $5}'
python3 - <<'PYEOF'
d=open('/home/bruce/kernel_build/fx3_device_analysis/reserve5-readback/sdf17-head.bin','rb').read()
if d[:8]==b'FX3RDR01':
    print('MAGIC FOUND - reader wrote successfully')
    pos=12
    import re
    while pos<len(d)-8:
        m=re.match(rb'FILE (\S+) (\d+)\n',d[pos:pos+200])
        if not m: break
        name=m.group(1).decode();ln=int(m.group(2));hdr=m.end()
        print('file:',name,'len',ln)
        pos=pos+hdr+ln
        if pos>len(d): print('TRUNCATED - need more than 256KB');break
        if d[pos:pos+3]==b'END': print('payload complete');break
else:
    print('no magic, first 32 bytes:',d[:32].hex())
PYEOF
