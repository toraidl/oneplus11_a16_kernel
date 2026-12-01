import hashlib, struct, subprocess, sys
def blob(vml, a, b):
    syms = {}
    for l in subprocess.run(['/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm', vml], capture_output=True, text=True).stdout.splitlines():
        f = l.split()
        if len(f) == 3 and f[2] in (a, b):
            syms[f[2]] = int(f[0], 16)
    d = open(vml, 'rb').read()
    phoff, = struct.unpack_from('<Q', d, 0x20); phentsize, phnum = struct.unpack_from('<HH', d, 0x36)
    for i in range(phnum):
        p_type, p_flags, p_off, p_vaddr, p_paddr, p_filesz = struct.unpack_from('<IIQQQQ', d, phoff + i * phentsize)
        if p_type == 1 and p_vaddr <= syms[a] < p_vaddr + p_filesz:
            o = p_off + syms[a] - p_vaddr
            return hashlib.sha256(d[o:o + syms[b] - syms[a]]).hexdigest(), syms[b] - syms[a]
for v in sys.argv[1:]:
    print(v, 'vdso', blob(v, 'vdso_start', 'vdso_end'), 'vdso32', blob(v, 'vdso32_start', 'vdso32_end'))
