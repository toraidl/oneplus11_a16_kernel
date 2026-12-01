# Stage A2 build record

The build uses a private copy of the prepared Stage A r38 Kbuild tree and the
pinned r38 `Module.symvers` from `review-r47-qseecom-module-20261201/kernel`.
Both r38 `.config` and `Module.symvers` compare byte for byte against the
pinned originals. The kernel Image SHA-256 is
`e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56`.
The compiler is Android Clang/LLD 14.0.7, `clang-r450784e`, for arm64 with
`LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-`, ThinLTO, Clang CFI
and cross-DSO CFI.

Run from this directory. `prepare` snapshots the inputs into the delivery
directory. The existing prepared and source copies can also be reused.

```bash
./build.sh prepare > logs/prepare.log 2>&1
./build.sh modules > logs/modules.log 2>&1
./verify.sh > verification.txt
sha256sum -c SHA256SUMS
```

[build.sh](build.sh) contains the exact commands. [logs/modules.log](logs/modules.log)
records the expanded `make`, Clang, genksyms, modpost, ThinLTO and link
commands with `V=1`. Kbuild's individual `.ko` target stopped at
`No rule to make target '.../*.lto.o'` after successful C compilation.
The regular external `modules` target runs the ThinLTO prelink and
finishes both modules with zero warnings. The two single-target logs are
retained under `logs/`.

The two donor C files and their seven private headers are byte-identical to
the checked donor source. The local Kbuild enables the vendor feature
branches for MSM Performance, QCOM PMU, WALT and both minidump modules for
these compilation units. It does not alter the r38 kernel config. General
kernel headers come from r38, including `linux/kobject.h`, which is
byte-identical in the donor and r38 sources. The additional symvers inputs
are the previously archived peer-only and rebuilt SCM tables. The ELF
verification independently resolves imports from provider binaries.

The pinned Image's Linux release is `5.15.197-o-g5f6c469e916c-dirty`.
An initial build with the copied r38 release emitted that same prefix.
The delivered modules use the Stage A and SG metadata contract,
`5.15.197-g8b939bbf6d30-dirty`. [build.sh](build.sh) supplies this
`KERNELRELEASE` to Kbuild's generated `utsrelease.h` target in the private
tree before compiling. This affects the release string, with symbol versions
generated normally by genksyms and modpost from source and the pinned tables.
No ELF metadata or version bytes were patched.
