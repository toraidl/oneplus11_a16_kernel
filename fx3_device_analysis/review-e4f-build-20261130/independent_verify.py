#!/usr/bin/env python3
"""Independent read-only artifact verification for E4f review.
Writes JSON only inside the review directory."""
import gzip, hashlib, json, struct, sys
from pathlib import Path

BASE = Path('/home/bruce/kernel_build/fx3_device_analysis')
E4F = BASE/'phase2-ufs-e4f-reserve5-20261130'
E4 = BASE/'phase2-ufs-e4-20261130'
OUT = BASE/'review-e4f-build-20261130'/'artifact-verify.json'

def sha(b): return hashlib.sha256(b).hexdigest()
def sha_file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def align(n,a): return (n+a-1)//a*a

def parse_boot(img):
    hdr=img[:1660]
    if len(hdr)<1660: raise ValueError('short boot header')
    vals={
        'magic': hdr[:8].decode('ascii','replace'),
        'kernel_size': struct.unpack_from('<I',hdr,8)[0],
        'kernel_addr': hex(struct.unpack_from('<I',hdr,12)[0]),
        'ramdisk_size': struct.unpack_from('<I',hdr,16)[0],
        'ramdisk_addr': hex(struct.unpack_from('<I',hdr,20)[0]),
        'second_size': struct.unpack_from('<I',hdr,24)[0],
        'second_addr': hex(struct.unpack_from('<I',hdr,28)[0]),
        'tags_addr': hex(struct.unpack_from('<I',hdr,32)[0]),
        'page_size': struct.unpack_from('<I',hdr,36)[0],
        'header_version': struct.unpack_from('<I',hdr,40)[0],
        'os_version_raw': hex(struct.unpack_from('<I',hdr,44)[0]),
        'name': hdr[48:64].split(b'\0',1)[0].decode('ascii','replace'),
        'cmdline_first': hdr[64:576],
        'id_hex': hdr[576:608].hex(),
        'extra_cmdline': hdr[608:1632],
        'recovery_dtbo_size': struct.unpack_from('<I',hdr,1632)[0],
        'recovery_dtbo_offset': struct.unpack_from('<Q',hdr,1636)[0],
        'header_size': struct.unpack_from('<I',hdr,1644)[0],
        'dtb_size': struct.unpack_from('<I',hdr,1648)[0],
        'dtb_addr': hex(struct.unpack_from('<Q',hdr,1652)[0]),
    }
    return vals

def sections(img, h):
    page=h['page_size']; off=page
    out={}
    for name,sizekey in [('kernel','kernel_size'),('ramdisk','ramdisk_size'),('second','second_size')]:
        n=h[sizekey]; out[name]=(off,off+n,img[off:off+n]); off += align(n,page)
    n=h['recovery_dtbo_size']; out['recovery_dtbo']=(off,off+n,img[off:off+n]); off += align(n,page)
    n=h['dtb_size']; out['dtb']=(off,off+n,img[off:off+n]); off += align(n,page)
    out['end']=(off,off,b'')
    return out

def read_newc(blob):
    entries=[]; off=0
    while True:
        if off+110>len(blob): raise ValueError(f'truncated header at {off}')
        hdr=blob[off:off+110]
        if hdr[:6] != b'070701': raise ValueError(f'bad magic at {off}: {hdr[:6]!r}')
        vals=[int(hdr[6+i*8:14+i*8],16) for i in range(13)]
        namesize,filesize=vals[11],vals[6]
        ns=off+110; ne=ns+namesize
        if namesize<1 or ne>len(blob): raise ValueError(f'bad namesize at {off}')
        raw=blob[ns:ne]
        if raw[-1:] != b'\0': raise ValueError(f'unterminated name at {off}')
        name=raw[:-1].decode('utf-8','surrogateescape')
        ds=align(ne,4); de=ds+filesize
        if de>len(blob): raise ValueError(f'truncated data {name}')
        data=blob[ds:de]
        entries.append({'name':name,'fields':vals,'data':data,'header_offset':off,'data_offset':ds,'data_end':de})
        off=align(de,4)
        if name=='TRAILER!!!':
            trailing=blob[off:]
            return entries, off, trailing

def entry_public(e):
    keys=['ino','mode','uid','gid','nlink','mtime','filesize','devmajor','devminor','rdevmajor','rdevminor','namesize','check']
    return {
        'name': e['name'],
        'sha256': sha(e['data']),
        'size': len(e['data']),
        'mode_octal': oct(e['fields'][1]),
        'fields': dict(zip(keys,e['fields'])),
        'header_offset': e['header_offset'],
    }

def nonzero_ranges(data, max_ranges=200):
    ranges=[]; start=None
    for i,b in enumerate(data):
        if b:
            if start is None: start=i
            end=i+1
        elif start is not None:
            ranges.append((start,end))
            start=None
            if len(ranges)>=max_ranges: break
    if start is not None and len(ranges)<max_ranges: ranges.append((start,end))
    return ranges

def ascii_runs(data, minlen=8, limit=100):
    out=[]; start=None
    for i,b in enumerate(data + b'\0'):
        ok=32 <= b < 127 or b in (9,10,13)
        if ok:
            if start is None: start=i
        else:
            if start is not None and i-start>=minlen:
                out.append({'offset':start,'length':i-start,'text':data[start:i].decode('ascii','replace')[:500]})
                if len(out)>=limit: break
            start=None
    return out

result={'inputs':{},'boot':{},'cpio':{},'preimage':{}}
image_p=E4F/'candidate/phase2-ufs-e4f.img'
img=image_p.read_bytes()
result['inputs']['image']={'path':str(image_p),'size':len(img),'sha256':sha_file(image_p)}
h=parse_boot(img)
result['boot']['header']={k:(v.hex() if isinstance(v,bytes) else v) for k,v in h.items() if k not in ('cmdline_first','extra_cmdline')}
result['boot']['cmdline_first_hex']=h['cmdline_first'].hex()
result['boot']['extra_cmdline_hex']=h['extra_cmdline'].hex()
cmd_logical=(h['cmdline_first'].split(b'\0',1)[0] + h['extra_cmdline'].split(b'\0',1)[0])
result['boot']['cmdline_len_logical_no_nul']=len(cmd_logical)
result['boot']['cmdline_sha256_logical_no_nul']=sha(cmd_logical)
result['boot']['cmdline_matches_input_file_bytes']=cmd_logical == (E4/'candidate/cmdline.txt').read_bytes()
sec=sections(img,h)
for n in ('kernel','ramdisk','second','recovery_dtbo','dtb'):
    a,b,data=sec[n]
    result['boot'][n]={'offset':a,'end':b,'size':len(data),'sha256':sha(data)}
# trailing padding/end
result['boot']['computed_payload_end']=sec['end'][0]
result['boot']['image_size_matches_end']=len(img)==sec['end'][0]
result['boot']['padding_after_header_nonzero']=any(img[1660:h['page_size']])
# compare components to pinned inputs
for n,path in [('kernel',E4/'candidate/kernel.Image'),('dtb',E4/'candidate/dtb-v3e-clockfix.dtb')]:
    data=sec[n][2]
    inp=path.read_bytes()
    result['boot'][n]['matches_e4_input']=data==inp
    result['boot'][n]['input_sha256']=sha(inp)
# gzip and cpio
ram=sec['ramdisk'][2]
result['boot']['ramdisk_gzip_magic']=ram[:2].hex()
try:
    cpio_blob=gzip.decompress(ram)
    result['boot']['ramdisk_gzip_decompress_ok']=True
except Exception as e:
    cpio_blob=b''
    result['boot']['ramdisk_gzip_decompress_ok']=False
    result['boot']['ramdisk_gzip_error']=str(e)
result['boot']['ramdisk_gzip_mtime']=struct.unpack_from('<I',ram,4)[0] if len(ram)>=10 else None
result['boot']['ramdisk_gzip_os_byte']=ram[9] if len(ram)>=10 else None
result['boot']['ramdisk_cpio_size']=len(cpio_blob)
result['boot']['ramdisk_cpio_sha256']=sha(cpio_blob)
file_cpio=(E4F/'candidate/initramfs-stock-e4f.cpio').read_bytes()
file_gz=(E4F/'candidate/initramfs-stock-e4f.cpio.gz').read_bytes()
result['cpio']['embedded_cpio_equals_candidate_file']=cpio_blob==file_cpio
result['cpio']['embedded_gzip_equals_candidate_file']=ram==file_gz
result['cpio']['candidate_cpio']={'size':len(file_cpio),'sha256':sha(file_cpio)}
result['cpio']['candidate_gzip']={'size':len(file_gz),'sha256':sha(file_gz)}
entries,end,trailing=read_newc(cpio_blob)
orig_entries,orig_end,orig_trailing=read_newc((E4/'candidate/initramfs-stock-e4.cpio').read_bytes())
result['cpio']['entry_count_including_trailer']=len(entries)
result['cpio']['end_offset']=end
result['cpio']['trailing_len']=len(trailing)
result['cpio']['trailing_nonzero']=any(trailing)
result['cpio']['orig_entry_count_including_trailer']=len(orig_entries)
by={}
for e in entries:
    by.setdefault(e['name'],[]).append(e)
orig_by={}
for e in orig_entries:
    orig_by.setdefault(e['name'],[]).append(e)
for target in ('init','init.stock','fstab.qcom','oplus.fstab'):
    arr=by.get(target,[])
    result['cpio'][target]={'count':len(arr),'entries':[entry_public(x) for x in arr]}
# compare exact list transformation
transform=[]
for e in orig_entries:
    if e['name']=='TRAILER!!!': continue
    transform.append(('init.stock' if e['name']=='init' else e['name'], sha(e['data']), e['fields'][1], e['fields'][0]))
newlist=[]
for e in entries:
    if e['name'] in ('TRAILER!!!','init'): continue
    newlist.append((e['name'],sha(e['data']),e['fields'][1],e['fields'][0]))
result['cpio']['stock_transformed_list_equals_new_without_wrapper']=transform==newlist
# content compare categories
avb_names=sorted(n for n in by if 'avb' in n.lower() and n!='TRAILER!!!')
modules=sorted(n for n in by if n.endswith('.ko'))
result['cpio']['avb_names']=avb_names
result['cpio']['avb_count']=len(avb_names)
result['cpio']['module_count']=len(modules)
result['cpio']['module_names']=modules
comp=[]
for n in avb_names+modules+['fstab.qcom','oplus.fstab']:
    old=orig_by.get(n,[]); new=by.get(n,[])
    comp.append({'name':n,'old_count':len(old),'new_count':len(new),'payload_equal':len(old)==len(new)==1 and old[0]['data']==new[0]['data'],'old_sha256':sha(old[0]['data']) if len(old)==1 else None,'new_sha256':sha(new[0]['data']) if len(new)==1 else None,'metadata_equal':len(old)==len(new)==1 and old[0]['fields']==new[0]['fields']})
result['cpio']['selected_comparisons']=comp
result['cpio']['all_selected_payloads_equal']=all(x['payload_equal'] for x in comp)
# wrapper file comparison
wrapper=(E4F/'candidate/init').read_bytes()
result['cpio']['wrapper_file']={'path':str(E4F/'candidate/init'),'size':len(wrapper),'sha256':sha(wrapper)}
result['cpio']['wrapper_payload_matches_file']=len(by.get('init',[]))==1 and by['init'][0]['data']==wrapper
result['cpio']['init_stock_expected_sha256']='8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285'
result['cpio']['init_stock_sha256_matches_expected']=len(by.get('init.stock',[]))==1 and sha(by['init.stock'][0]['data'])==result['cpio']['init_stock_expected_sha256']
# preimage scan
pre_p=E4F/'preimage/oplusreserve5-pre.img'
pre=pre_p.read_bytes()
result['preimage']={'path':str(pre_p),'size':len(pre),'sha256':sha_file(pre_p)}
for label,a,b in [('before_tail',0,62*1024*1024),('tail',62*1024*1024,64*1024*1024),('first_63MiB',0,63*1024*1024),('last_1MiB',63*1024*1024,64*1024*1024)]:
    seg=pre[a:b]
    result['preimage'][label]={
        'offset':a,'length':len(seg),'sha256':sha(seg),'nonzero_count':sum(x!=0 for x in seg),
        'nonzero_ranges':nonzero_ranges(seg,80),
        'ascii_runs':ascii_runs(seg,8,50) if label in ('tail','last_1MiB') else []
    }
OUT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps({'out':str(OUT),'image_sha256':result['inputs']['image']['sha256'],'image_size':len(img),'boot':{k:result['boot'][k] for k in ('kernel','ramdisk','dtb')},'cpio':{k:result['cpio'][k] for k in ('avb_count','module_count','all_selected_payloads_equal','stock_transformed_list_equals_new_without_wrapper','wrapper_payload_matches_file','init_stock_sha256_matches_expected')},'preimage_sha256':result['preimage']['sha256'],'preimage_tail_nonzero':result['preimage']['tail']['nonzero_count']},indent=2,sort_keys=True))
