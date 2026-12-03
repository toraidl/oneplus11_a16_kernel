# E5BS run 1: stage 1 NULL deref in kgsl_alloc_secure_pages

Image `f23cf6d58f64a28344b7d0837e5bb7395a03f3f736df53aa817f97cd59e91d7a`
(E5BO base, compiled `fx3_kgsl_stop_stage=2`, `fx3_kgsl_wdt_sec=0`,
`/data` override removed). Booted once from stock #155; ADB appeared at
6.65 s and was gone by the ~18 s check. The phone returned to stock
#155 after reset. No partition was written.

## reserve5 caught the exact fault

`/dev/block/by-name/oplusreserve5` was dumped read-only and parsed with
`phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py` (448
valid current blocks). The tail is:

```
FX3SEL E5BO t_ms=8059 kgsl_params_readonly stop_stage=2 ... last_stage=0 done_stage=0 override=removed
FX3_KGSL: first_boot ENTER attempt=1 stop_stage=2 wdt_sec=0
FX3_KGSL: stage 1 ENTER rb_ucode_gmu_init
Unable to handle kernel NULL pointer dereference at virtual address 0000000000000008
ESR = 0x96000005, EC = 0x25 DABT (current EL)
Internal error: Oops: 0000000096000005 [#1] PREEMPT SMP
CPU: 6 PID: 1091 Comm: surfaceflinger Tainted: G W OE 5.15.197-o-g5f6c469e916c-dirty #8
pc : kgsl_alloc_secure_pages+0x268/0x3e0 [msm_kgsl]
lr : kgsl_alloc_secure_pages+0x24c/0x3e0 [msm_kgsl]
```

This is a NULL pointer dereference at virtual address `0x8`, not a
zap/PAS SMC wedge and not a GMU/NOC hang. The crash happens inside
stage 1 (`rb_ucode_gmu_init`), before the stop_stage=2 check and before
any zap stage.

## Likely cause

E5BL/E5BO/E5BS use the E5e provider-stub patch, which undefines
`CONFIG_QCOM_MEM_BUF*`, `CONFIG_MSM_PERFORMANCE*`, `CONFIG_QCOM_DCVS*`
and `CONFIG_QCOM_VA_MINIDUMP*`. The packed `msm_kgsl.ko` has 18 removed
imports including `mem_buf_dma_buf_copy_vmperm`,
`mem_buf_dma_buf_exclusive_owner`, `msm_minidump_*`, `qcom_dcvs_*` and
`qcom_va_md_*`. The `mem_buf_dev` module is present in the 71-module
set. `kgsl_alloc_secure_pages` is the secure-buffer allocation path;
with the mem_buf/secure provider stubbed to NULL, the dereference at
offset 0x8 is consistent. The stock 4.19 path keeps these providers.

## Next

- Codex Sol 6.2: inspect `kgsl_alloc_secure_pages` at the exact
  pc/lr, the provider-stub patch and the 4.19 source; restore the
  required `mem_buf`/`secure_buffer`/`qcom_scm` providers (or fix the
  stub) instead of stubbing them.
- Build the next GPU image from E5BS with only `msm_kgsl.ko` changed;
  keep the stage probe and compiled stop stage. Gate the provider
  imports/CRCs and load order.
- Then rerun `stop_stage=2`; if stage 1 completes, step 3/4/5 and only
  then revisit zap/PAS alignment.
- reserve5 is the persistent evidence path; pstore is not used.

## Preserved

`reserve5-stop2/oplusreserve5.img` (64 MiB) and
`reserve5-stop2/parsed/reserve5-log.txt`,
`reserve5-records.jsonl`, `reserve5-parse-report.json`. The phone is
stock #155; the E5BS image/package is in
`review-e5bs-kgsl-stop2-20261203/`.
