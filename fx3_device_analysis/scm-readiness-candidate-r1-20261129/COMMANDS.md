# Commands — r1 offline commands and single authorized runtime command

## Offline build/audit commands run in this private r1 directory

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/build_candidate.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/host-fixture/generate_gate_fixture.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/audit_module_abi.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/check_peer_closure.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/readback_compare.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py --help
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/final_verify.py
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/generate_manifest.py
sha256sum -c SHA256SUMS.txt
```

`build_candidate.py` was run twice consecutively for reproduction; both passes produced the same hashes.

## Exactly one device-facing command authorized and executed

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Runner return code: 0. No retry, second boot, manual fastboot/flash, or manual recovery command was run. The wrapper itself performed pre-capture, one temporary boot, stock recovery, and post-capture.

## Not authorized by this delivery

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Both are device-facing and require fresh root authorization before any future invocation.
