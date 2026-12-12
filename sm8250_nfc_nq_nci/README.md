# SM8250 Linux 5.15 NFC Driver (`nxp-nci.ko`)

Out-of-tree SM8250-universal kernel module for NXP SN100T / SN100x NFC controllers on Linux 5.15 GKI (`vermagic=5.15.197-o-*`).

## Why This Is Needed

On SM8250 devices (OnePlus 8T `kebab` / `19805`, OPPO Find X3 `OP4E5D`, etc.), the vendor DTBO defines the NFC I2C node at `i2c@984000` (`3-0028`) with:
- `compatible = "qcom,nq-nci"`
- `qcom,nq-irq`, `qcom,nq-ven`, `qcom,nq-firm`, `qcom,nq-clkreq`
- `pinctrl-names = "nfc_active", "nfc_suspend"`

Upstream Linux 5.15 lacks the Qualcomm/NXP `nq-nci` / `sn-nci` character device driver (`/dev/nq-nci`), leaving `3-0028` unbound and `vendor.nxp.hardware.nfc@1.2-service` unable to register `android.hardware.nfc@1.2::INfc/default`.

## SM8250 Adaptations

1. **Dual DT Compatibility**: Matches both `"qcom,nq-nci"` (SM8250 DTBO) and `"qcom,sn-nci"` (newer QTI DTBO).
2. **GPIO Property Fallback**: Falls back to `qcom,nq-irq`, `qcom,nq-ven`, `qcom,nq-firm`, and `qcom,nq-clkreq` when `qcom,sn-*` properties are absent.
3. **Pinctrl Selection**: Optionally selects `"nfc_active"` pinctrl state during probe when present in DT.
4. **GKI Out-of-Tree Build**: Provides lightweight `include/linux/ipc_logging.h` inline stubs so the module builds cleanly against Linux 5.15 GKI without Qualcomm-private `ipc_logging` symbols.

## Build

```bash
PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH \
make -C /home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out \
  M=/home/bruce/kernel_build/sm8250_nfc_nq_nci \
  ARCH=arm64 CC=clang LLVM=1 LLVM_IAS=1 -j$(nproc) modules
```

Output: `nxp-nci.ko` (creates `/dev/nq-nci`).
