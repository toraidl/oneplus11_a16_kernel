# QEMU-virt execution gate prerequisites

This directory runs the final E4f wrapper as PID 1 in the real E4 kernel on
QEMU `virt`. It is offline and never touches the phone.

## 1. Host tools

The checked-in scripts need:

- `qemu-system-aarch64` (tested with 10.2.1, Ubuntu 26.04 package)
- the Android clang at
  `oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang`
- `python3`, `gzip`, `cpio`, GNU `timeout`

The tested host did not install QEMU. It downloaded and unpacked the packages
under `/tmp/opencode/qemu-user-dl` and set `LD_LIBRARY_PATH` to the extracted
`usr/lib/x86_64-linux-gnu` and `lib/x86_64-linux-gnu` directories. The exact
QEMU version and hashes of the kernel/image/wrapper used are in
`vm/logs/environment.txt`.

Example (paths are host-specific):

```sh
cd /tmp/opencode/qemu-user-dl
apt-get download qemu-system-arm qemu-system-common qemu-system-data \
  libpmem1 libfdt1 librdmacm1t64 libslirp0 libaio1t64 libndctl6 libdaxctl1
mkdir -p sysroot
for d in *.deb; do dpkg-deb -x "$d" sysroot; done
export LD_LIBRARY_PATH=$PWD/sysroot/usr/lib/x86_64-linux-gnu:$PWD/sysroot/lib/x86_64-linux-gnu
```

## 2. Build the wrapper/old control

From the workspace root:

```sh
bash fx3_device_analysis/host-exec-gate-20261201/build_gate.sh
```

This extracts `/init` from the pinned final boot image, rebuilds the old
`long syncpipe[2]` control from git history, compiles the freestanding fixtures,
and creates the scenario initramfs files.

## 3. Run

```sh
QEMU_SYSTEM_AARCH64=/path/to/qemu-system-aarch64 \
E4_KERNEL=/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/kernel.Image \
GATE_TIMEOUT_SECONDS=15 \
bash fx3_device_analysis/host-exec-gate-20261201/vm/run_vm_gate.sh
```

The script writes serial logs and exit codes under `vm/logs/` and runs
`verify_vm_logs.py`. A clean run ends with 13 PASS and `verify_rc=0`.

## 4. What this does not cover

No UFS, no built-in modules, no real stock init, no block device and no
`pwrite`/`fsync`. Those remain H2 or device work.
