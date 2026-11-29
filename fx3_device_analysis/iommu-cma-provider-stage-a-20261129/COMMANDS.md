# Offline reproduction commands

No device command was run. The following host-only commands reproduce the offline evidence/package:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/audit_init_table.py
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/validate_dt.py
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/build_candidate.py
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-20261129/builder/audit_load_order.py
```

`builder/reviewed_run.py --help` is permitted for inspection only. Do not run `prepare` or `--boot`; the strict ABI gate currently fails, so no execution command is authorized.
