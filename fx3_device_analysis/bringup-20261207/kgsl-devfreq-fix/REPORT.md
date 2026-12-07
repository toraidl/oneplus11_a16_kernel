# `msm_kgsl.ko` Audit, Patch-Stack Fix & Behavioral Verification Report (`kgsl-devfreq-fix`)

## 1. Root Causes Fixed Across Revisions

1. **Revision 1 (`5bc79b4c...`) — UNSAFE**: Built against GKI-only `e5d9-v8-kernel-out/.config`, dropping 35 imports (`kgsl_iommu.o`, `cmd-db`, `socinfo`, `mdt_loader`, `secure_buffer`, `mem_buf_dev`, `qcom_clk_set_flags`). Fixed in `build-kgsl.sh` by passing `CONFIG_ARM_SMMU=m` and defining the 7 out-of-tree provider `CONFIG_*_MODULE=1` macros in the isolated build copy `fx3_e5b_kgsl.h`.
2. **Revision 2 (`c4d915f3...`) — BLOCKED**: `git -C "$GPU" apply` ran inside a subdirectory of parent git repo `/home/bruce/kernel_build`, causing `git apply` to resolve paths against the parent toplevel and **silently skip** patches with exit code `0` — leaving `kgsl_pwrscale.c` unmodified (`kgsl_devfreq_target` disassembly hash identical to shipping `e6ace16f...`).
3. **Revision 3 (`9a76ee40...`) — FIXED & BEHAVIORALLY VERIFIED**:
   - `0006`–`0012` run against an isolated `git init -q "$GPU"` toplevel (removed before Kbuild) with a hard `grep -q` marker assertion after every single patch.
   - `0013` applies via `patch --batch -p1 --fuzz=0 -d "$GPU"` with hard assertion `grep -q 'gpu_freq >= rec_freq' "$GPU/kgsl_pwrscale.c"`.

## 2. Patch Stack Assertion Audit (`0006`–`0013`)

| Patch | Target File(s) | Hard Assertion String | Hit |
|---|---|---|---|
| `0006-kgsl-e5d0-stop0.patch` | `adreno_a6xx_gmu.c` | `E5D0 staged probe: 0=run all` | PASS (also in `strings out/msm_kgsl.ko`) |
| `0007-kgsl-e5d6-apriv-removal.patch` | `adreno-gpulist.h` | `ADRENO_LM \| ADRENO_L3_VOTE,` | PASS |
| `0008-kgsl-e5d8-preempt-removal.patch` | `adreno-gpulist.h` | `ADRENO_IFPC \| ADRENO_ACD \|` | PASS |
| `0009-kgsl-e5d9-apriv-restore.patch` | `adreno-gpulist.h` | `ADRENO_LM \| ADRENO_APRIV \| ADRENO_L3_VOTE,` | PASS |
| `0010-kgsl-e5d9-protected-bracket.patch` | `adreno_a6xx_ringbuffer.c` | `E5D9: on Kona A650v2` | PASS |
| `0011-kgsl-e5d9-telemetry.patch` | `adreno_a6xx_gmu.c`, `kgsl_iommu.c` | `fx3_e5d9_stage8_logged`, `fx3_e5d9_afirst_logged` | PASS (both `E5D9_STAGE8` & `AFIRST gfx3d_user` in `strings out/msm_kgsl.ko`) |
| `0012-kgsl-pedm00-gpu-command-aggregate-list.patch` | `Kbuild`, `kgsl.c` | `PEDM00_KGSL_GPU_COMMAND_AGGREGATE_LIST_COMPAT=1`, `PEDM00 stock Adreno userspace advertises` | PASS |
| `0013-kgsl-devfreq-target-ceil-match.patch` | `kgsl_pwrscale.c` | `gpu_freq >= rec_freq` | PASS (`kgsl_pwrscale.c` line **271**) |

## 3. Behavioral Disassembly Proof (`kgsl_devfreq_target`)

- **0013 已落在源码第 271 行** (`work/graphics-kernel/kgsl_pwrscale.c:271`):
  ```c
  267: if (rec_freq != cur_freq) {
  268:     int best = 0;
  269:
  270:     for (i = 0; i < pwr->num_pwrlevels; i++) {
  271:         if (pwr->pwrlevels[i].gpu_freq >= rec_freq)
  272:             best = i;
  273:         else
  274:             break;
  275:     }
  ```
- **二进制反汇编哈希已变化** (`llvm-objdump -d --disassemble-symbols=kgsl_devfreq_target ... | tail -n +7 | sha256sum`):
  - 出货模块 (`/tmp/opencode/msm_kgsl.ko`): `e6ace16f331b8c7e9f68bfef41d1294e943be2ad8f91e7ed626023e14d34a2d9`
  - 新产物 (`out/msm_kgsl.ko`): **`01b33c31117475b08267c8321539403184710a76e0c1c66dc1dd8838fe4e04da`**
- **`>=` 比较分支反汇编片段**（Clang 展开了 descending `pwrlevels[]` 循环，`cmp x23, x11` + `b.hi`/`b.ls` 实现 `gpu_freq >= rec_freq` 即 `rec_freq <= gpu_freq` 才继续向下推进 `best`，否则跳出调用 `kgsl_pwrctrl_pwrlevel_change`）：
  ```asm
  22f64: ldr  w11, [x21, #1408]    ; pwrlevels[0].gpu_freq
  22f68: mov  w1, wzr              ; best = 0
  22f6c: cmp  x23, x11             ; rec_freq vs pwrlevels[0].gpu_freq
  22f70: b.hi 0x22f8c              ; rec_freq > pwrlevels[0] -> level=0
  22f74: cmp  w10, #1
  22f78: b.eq 0x22f8c
  22f7c: ldr  w11, [x21, #1436]    ; pwrlevels[1].gpu_freq
  22f80: cmp  x23, x11             ; rec_freq vs pwrlevels[1].gpu_freq
  22f84: b.ls 0x23004              ; rec_freq <= pwrlevels[1] -> check level 2+
  22f88: mov  w1, wzr              ; else best = 0
  22f8c: cmp  w1, w9               ; level != active_pwrlevel ?
  22f90: b.eq 0x22fb4
  22f94: mov  x0, x21
  22f98: bl   <kgsl_pwrctrl_pwrlevel_change>
  ...
  2300c: ldr  w11, [x21, #1464]    ; pwrlevels[2].gpu_freq
  23010: cmp  x23, x11
  23014: b.ls 0x23020              ; rec_freq <= pwrlevels[2] -> check level 3+
  23018: mov  w1, #1               ; else best = 1
  ```

## 4. Final ABI, Symbol Parity & Checksums

- **新 `out/msm_kgsl.ko` SHA256**: `9a76ee408701edc9147c17e84a2928dadcb598c30de592449470eff264d33603`
- **vermagic**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- **CFI / CRC / undefined**: `__cfi_check=present`; `undefined=474; versioned_imports=475; failures=0`
- **`modinfo -F depends`**: `qcom_iommu_util,qcom-scm,cmd-db,clk-qcom,socinfo,mdt_loader,secure_buffer,mem_buf_dev`（与出货模块 8/8 一致）
- **符号集仍与出货模块 0/0 对齐** (`LC_ALL=C comm` on `nm -u` vs `/tmp/opencode/msm_kgsl.ko`): `only_in_shipping: 0`, `only_in_new: 0`
