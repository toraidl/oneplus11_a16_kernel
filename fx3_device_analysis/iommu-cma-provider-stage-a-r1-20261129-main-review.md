# Main review — iommu-cma-provider-stage-a-r1-20261129 (2026-11-29)

Selected candidate: `candidate/usb-cascade-repair.img`, `cce40a7a1df7e7d6a50431fa8bc522aab329ce6a12a5ec3e6dd0409f29e516e1`.

The parallel `lead-review/` image `e84d0e55…` is not selected. Its modules carry vendor scmversion `g8b939bbf6d30`, and it has no tree-isolation snapshot. The two images' ABI records agree.

## Checked directly by root

Independent boot-v2/newc readback of the selected image against the old Stage-A image `c6500928…`:

- Kernel, DTB and cmdline are identical; the header differs only at offsets 16-17.
- The CPIO has 46 entries in the same order. Only `qcom_iommu_util.ko` (`764ae0f4…`) and `iommu-logger.ko` (`348806a8…`) changed.

The parsed `.ko` files of both rebuilt modules contain:

- vermagic `5.15.197-o-g5f6c469e916c-dirty` and scmversion `g5f6c469e916c-dirty`;
- `module_layout` `0x0222dd63`;
- `iommu_get_msi_cookie` `0x9267536b` and `iommu_put_dma_cookie` `0x94a28868`, matching frozen.

## Accepted from the delivery

- Full packaged audit: 34 modules, 1616 imports, 0 mismatch, 0 untracked.
- Controlled-tree snapshot: 99,185 entries, 0 changed.
- Both modules and the image reproduced twice, byte-identical.

## Wrapper

The wrapper differs from the reviewed SCM r1 wrapper only in its docstring, its ARMS pin (`iommu-cma-stagea-r1`, tag `usbfix-iommu-stagea-r1-reviewed-20261129`, image `cce40a7a…`) and its identity source string.

## Verdict

Exactly one execution-agent boot is authorized.

**Acceptance requires all of:**

- the `IOMMU-CMA-STAGEA-PREGATE` lines PASS;
- both module-load return codes;
- `soc:dma_dev` bound;
- the `IOMMU-STAGEA-BOUNDARY` expectations: `arm_smmu` absent, TBU/apps SMMU unbound, msm-dwc3/UDC absent;
- the baseline gates unchanged;
- a valid reader capture and recovery to stock.

**Does not count as success on its own:** module rc0, or a base-chain pass.
