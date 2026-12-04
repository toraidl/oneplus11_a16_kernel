# Sol Populate-Hang Forensics (codex — NO-GO on re-running v2.5 as packed)

**NO-GO for another POPULATE attempt on v2.5 `e393ff16…dd337` as packed.** Run 5 proves ADSP START, all nine APR probes, UNINIT guard, remote-UP transmit admission worked. Last recoverable event: heartbeat at **102.894 s** (~0.36 s after POPULATE trigger). Latch acceptance, CORE readiness, populate entry/return, child probes, shell-loss cause ALL UNRESOLVED. Determinism unknown. The source-confirmed failure is **evidence retention**: main logger hit fixed capacity (`DISK_FROZEN_FULL` in `/init`) before POPULATE; writer freezes main stream at capacity.

## Reserve5e reconstruction (validated)

- 64 MiB raw = SHA `dd152b00…`; gzip round-trips. Eight legacy 2 MiB slots at `0x401000`: stock 4.19 #155, bootcounts 1822–1829, physical/logged/mod-8 agree; five slots byte-identical to reserve5d. Stock `kona-asoc-snd … populate_snd_card_dailinks` hits ~6.7 s are in these slots — excluded.
- `FX3E4LG1` v1 at `0x03e00000`, boot magic binds `02f2b0ab…`. 510 blocks pass position/commit/CRC; records 1–12,943 contiguous, zero loss at final commit; watermark 12,944 = that commit only. `/init` has `DISK_FROZEN_FULL`; writer freezes main stream at capacity. `FX3MKR01` page `0x03fff000`: one replaceable record (marker 650), length + zero-padding validate, heartbeat caller/timing agree; no independent boot UUID/CRC.

Decisive records (printk seq order; final line from marker page):

```text
12,1526,3721711,-,caller=T125;FX3SEL E5D9V22 t_ms=3704 helper_start pid=125 ... boot_id=02f2b0ab-...
12,13747,29026080,-,caller=T125;FX3SEL E5D9V22 t_ms=29008 start_trigger_consumed path=/data/local/tmp/fx3_adsp_start content=start\x5cn\x0a
12,13846,29177765,-,caller=T3204;FX3SEL E5D9V22 t_ms=29160 rproc_start rc=0 state=running
6,13871,29178863,-,caller=T197;FX3E5BV glink_announce_done lcid=1 rcid=3
6,13872,29178941,-,caller=T197;FX3E5BV glink_rpmsg_open channel=IPCRTR lcid=1 rcid=3 rc=0
6,13984,29180373,-,caller=T148;FX3E5C9 pdr_listener_result ... state=2147483647 origin=remote
6,13988,29180390,-,caller=T152;FX3E5D9 pdr_uninit_ignored service=avs/audio state=0x7fffffff
6,14061,29189458,-,caller=T197;q6-apr-client-compat aprsvc:apr-service:4:3: q6_apr_probe svc_id=3 domain_id=4
6,14090,29193190,-,caller=T197;q6-apr-client-compat aprsvc:apr-service:4:d: q6_apr_probe svc_id=13 domain_id=4
6,14116,29193741,-,caller=T197;FX3E5BV glink_rpmsg_open channel=apr_audio_svc lcid=3 rcid=6 rc=0
6,14164,29209984,-,caller=T184;FX3E5D9 audio_pd_up ... state=536870911 gen=0 origin=indication
6,14165,29209991,-,caller=T184;FX3E5D9 apr_allow reason=remote-up hold=0 gen=0
6,14168,29210001,-,caller=T1013;FX3E5D9 audio_pd_up_sender_mismatch gen=0
6,18061,50736422,-,caller=T554;FX3E5BQ dev_open comm=sscrpcd pid=554 tgid=554 minor=1
6,33969,102894253,-,caller=T121;FX3SEL hb n=201 c=1 dt=102404 ph=c:exit sb=erofs it=0 pr=408 st=192 ... nD=0 t1stk=__switch_to<do_epoll_wait<...
```

All nine APR IDs present in committed stream. S2: nine devices; driver links saved; APR channel registration after probes. UNINIT guard fired BEFORE APR probe + genuine UP. Second UP produced sender mismatch AFTER `apr_allow` fired. Run 2 logged CORE `0x1290c` + reply `0x1290d`; closed-gate timeout marker persisted to 133.569 s. Run 5: no captured CORE readiness result for populate request. Prefix: 1,469 `sscrpcd` session-limit warnings, then much-later heartbeat.

**Attribution corrections (coordinator records):** run 5 = ALLOW_RUN-12; ALLOW_RUN-11 + invalidated seal + stock `0a9ce294…` = run 4; `b6776021…` = run 1 stock. Post-recovery stock `1a154fcb…` completed, both triggers absent. POPULATE disappearance = helper consumption (unlinks BEFORE sysfs write). Shell loss <13 s = host observation; saved `error: closed` has no device timestamp; reserve has no terminal fault. 67,979-line logcat = run 2.

## Ranked prescription

1. **DeepSeek MAX, capture retention first.** In ramdisk `/init`, reserve bounded CRC-/boot-ID-bound checkpoint records inside custom tail surviving main-log saturation + heartbeat writes. Replay recorded `sscrpcd` flood offline; require recovery of synthetic post-102 s gate/probe/fault sequence after main-log fill + interrupted write. Independent heartbeat + host USB/shell liveness. Ramdisk repack, new hash.
2. **DeepSeek MAX, instrument `q6_dlkm.ko` for same package.** Persist setter acceptance, worker latch consumption BEFORE first `q6core_is_adsp_ready()`, CORE send/wait/reply, `of_platform_populate()` entry + IMMEDIATE return, `q6core_probe()` AVS + nested-populate entry/return. Today's gate-open print follows a readiness call; populate-return follows another readiness call — either can be missing after its operation ran. Record actual `of_platform_populate()` result before later query; driver bind/probe separately for child success. Strict MODPOST, ABI/CRC, canonical CFI IDs, packed-member readback. Diagnostic build = `/init` + targeted module; Image + DTB reused. (Refs: populate worker `q6-apr-compat.c:403`... wait `:344`; CORE readiness `q6core.c:1136`; nested `q6core.c:2053`.)
3. **Spark XHigh, ownership after captured stop.** Stall before CORE reply → CORE locking + APR dispatch. Cross nested population → follow specific driver/node (Bolero/macros/SoundWire/WCD938x/Kona card). Probe returns + heartbeat through shell loss → adbd/USB. Functional module/DT change only after boundary captured.

**Conditional GO** after offline capture validation + STOP disposition + fresh hash authorization. Stock identity + both triggers absent (`7f95dee9`). W0 T+5–7, sealed W1 T+20–25, recheck offline/both-closed, atomic rename single `start\n` T+28–30 (before 44 s cutoff). Populate CLOSED through S1/S2. Require same-boot liveness, both RPMSG channels, nine driver links, remote UP/allow, working persistent checkpoint channel. T+102–103: atomic rename one `populate\n`, capture request → setter → readiness → populate → child results. Independent shell/USB observations. Gate fails → populate stays closed. Liveness drops → preserve first failure, stock recovery, hash reserves + pstore/reboot-reason. Card/PCM + SoundTrigger follow successful probe + bind evidence.
