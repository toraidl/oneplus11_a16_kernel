# Commands — offline build completed; device commands not executed

## Offline rebuild/audit commands already run in this private candidate directory

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/build_candidate.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/audit_module_abi.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/check_peer_closure.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/reviewed_run.py --help
```

## Exact future wrapper commands left unexecuted for root review

Read-only pre capture only (still device-facing; **not run**):

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/reviewed_run.py scm-readiness-s0
```

Single hash-pinned reviewed temporary boot arm (device-facing; **not run**):

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-20261129/builder/reviewed_run.py scm-readiness-s0 --boot
```

The wrapper pins image SHA256 `9367663933073c221b59e282222c32f3d3b793c30b8b5665e378e7223648f249` and tag `usbfix-scm-readiness-s0-reviewed-20261129`. It reuses the existing strict runner and pre/post reserve5 + `/proc/boot_dmesg` same-boot evidence, stock identity/battery/STOP/no-prior-run guards. It was not executed with either command in this task.
