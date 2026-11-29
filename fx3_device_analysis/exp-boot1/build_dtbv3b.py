#!/usr/bin/env python3
# Build dtb-v3: restructure rsc@18200000 into 5.15 nested format.
# - add qcom,drv-count = <0x3> to rsc node
# - create drv@2 child with qcom,drv-id/tcs-offset/channel@0
# - move qcom,rpmhclk inside drv@2 as clock-controller
# - move all rpmh-regulator-* children inside drv@2
# - add bcm_voter child inside drv@2
# - fix path-based alias strings
import subprocess,sys
DTC='/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/kernel-build-tools/linux-x86/bin/dtc'

def node_block(lines,start):
    # lines[start] is the "name {" line; return end index (inclusive of closing brace line)
    indent=len(lines[start])-len(lines[start].lstrip())
    depth=0
    for i in range(start,len(lines)):
        depth+=lines[i].count('{')-lines[i].count('}')
        if depth==0 and '{' in lines[start]:
            return i
    raise ValueError('unclosed')

src='out/dtb-v2-check.dts'
text=open(src).read()
lines=text.splitlines(True)

# locate rsc node
rsc_start=None
for i,l in enumerate(lines):
    ls=l.strip()
    if ls.startswith('rsc@18200000 {'):
        rsc_start=i;break
if rsc_start is None: print('rsc not found');sys.exit(1)
rsc_end=node_block(lines,rsc_start)
print('rsc lines',rsc_start,rsc_end)

# find direct children blocks inside rsc at one indent deeper
rsc_indent=len(lines[rsc_start])-len(lines[rsc_start].lstrip())
children=[]  # (name, start, end)
i=rsc_start+1
while i<rsc_end:
    l=lines[i]
    indent=len(l)-len(l.lstrip())
    if indent==rsc_indent+1 and l.strip().endswith('{'):
        end=node_block(lines,i)
        children.append((l.strip().split(' ')[0],i,end))
        i=end+1
    else:
        i+=1
print('children:',[c[0] for c in children])

# blocks to move into drv@2
move_names=['qcom,rpmhclk']+[c[0] for c in children if c[0].startswith('rpmh-regulator-')]
print('moving:',move_names)
moved={}
for name,s,e in children:
    if name in move_names:
        moved[name]=lines[s:e+1]

# build new rsc node text
out_lines=[]
i=rsc_start+1
skip=False
# copy rsc header line
out_lines.append(lines[rsc_start])
# copy direct properties and non-moved children of rsc
i=rsc_start+1
childmap={s:(n,e) for n,s,e in children}
while i<rsc_end:
    if i in childmap:
        n,e=childmap[i][0],childmap[i][1]
        if n in move_names:
            i=e+1;continue
        # copy whole child block
        out_lines.extend(lines[i:e+1])
        i=e+1
    else:
        out_lines.append(lines[i])
        i+=1
# insert qcom,drv-count after the compatible line region - simplest: right after 'compatible' line in rsc props
for idx,l in enumerate(out_lines):
    if 'compatible = "qcom,rpmh-rsc"' in l:
        ind=l[:len(l)-len(l.lstrip())]
        out_lines.insert(idx+1,ind+'qcom,drv-count = <0x3>;\n')
        break
# now build drv@2 node
ind1='\t'*(rsc_indent+1)
ind2='\t'*(rsc_indent+2)
drv=[]
drv.append(ind1+'drv@2 {\n')
drv.append(ind2+'qcom,drv-id = <0x2>;\n')
drv.append(ind2+'qcom,tcs-offset = <0xd00>;\n')
drv.append(ind2+'channel@0 {\n')
drv.append(ind2+'\tqcom,tcs-config = <0x2 0x2>, <0x0 0x3>, <0x1 0x3>, <0x3 0x0>, <0x4 0x0>;\n')
drv.append(ind2+'};\n')
# clock-controller from qcom,rpmhclk block, reindent +1 level, rename node
clk=moved['qcom,rpmhclk']
hdr=clk[0].strip()
newclk=[ind2+'clock-controller {\n']
for l in clk[1:-1]:
    newclk.append('\t'+l if l.strip() else l)
newclk.append(ind2+'};\n')
drv.extend(newclk)
# bcm_voter
drv.append(ind2+'bcm_voter {\n')
drv.append(ind2+'\tcompatible = "qcom,bcm-voter";\n')
drv.append(ind2+'};\n')
# regulator aggregators reindented +1
for name in move_names:
    if name=='qcom,rpmhclk':continue
    blk=moved[name]
    for l in blk:
        drv.append('\t'+l if l.strip() else l)
drv.append(ind1+'};\n')
# out_lines has rsc header + content up to (not incl) rsc closing brace line.
# append drv block then rsc closing brace line itself.
newrsc=out_lines+drv+[lines[rsc_end]]
# splice into full text
newlines=lines[:rsc_start]+newrsc+lines[rsc_end+1:]
text2=''.join(newlines)
# fix path-based references
text2=text2.replace('/soc/rsc@18200000/qcom,rpmhclk','/soc/rsc@18200000/drv@2/clock-controller')
import re
n_fix=text2.count('/soc/rsc@18200000/rpmh-regulator-')
text2=text2.replace('/soc/rsc@18200000/rpmh-regulator-','/soc/rsc@18200000/drv@2/rpmh-regulator-')
print('regulator path fixes:',n_fix)
open('out/dtb-v3b.dts','w').write(text2)
rc=subprocess.run([DTC,'-I','dts','-O','dtb','-o','out/dtb-v3b.dtb','out/dtb-v3b.dts'],capture_output=True,text=True)
print('dtc rc',rc.returncode,rc.stderr[:300])
