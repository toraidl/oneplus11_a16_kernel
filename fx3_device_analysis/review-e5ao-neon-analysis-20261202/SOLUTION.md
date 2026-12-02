# E5ao Solution & Offline Build / Gate Instructions (Question 3)

## 1. Architecture & Exact Component Matrix

E5ao builds one **temporary, RAM-only** boot image (`E5ao-cold-takeover.img`) from the exact E5al baseline, replacing **only four initramfs members** (`msm_drm.ko`, `dispcc-sm8250.ko`, `lib/modules/5.15/modules.options`, and `/fx3-drm-test`) while leaving the kernel, DTB, other modules, init script, Android/GPU payload, and boot cmdline byte-identical.

| Component | Status vs E5al | Baseline SHA-256 / Source | Role in E5ao |
|---|---|---|---|
| `Image-r47m` | **Unchanged** | `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56` | Core 5.15.197 `#8` kernel (exports `of_node_name_eq`, CRC `0x34f46cda`). |
| `dtb-e5s-display.dtb` | **Unchanged** | `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66` | Unmodified Kona/ID07 display DT; `SDE_INTF_TE` offsets resolved in `msm_drm.ko` without DT edits. |
| `cmdline.txt` | **Unchanged** | `7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827` | Unchanged kernel command line. |
| `mdss-pll.ko` | **Unchanged** | `031e057dc42fcbf0e0779b61f291f4a4433c0a7506aa4d309cca21c33277bcd6` | External 7nm DSI PLL provider (`vco_7nm_unprepare` clears handoff when all CCF holders release). |
| `msm_drm.ko` | **Rebuilt (`0001`)** | From [E5t display-drivers](../review-e5t-dsi-build-20261202/src/display-drivers) (`cda298ee...`) + [0001 patch](PATCHES/0001-msm-drm-quiesce-firmware-command-route.patch) | Opt-in (`fx3_cold_takeover=1`) bind-time CTL1/INTF1 quiesce, `DSI_PHY_VERSION_4_1` support, Kona `0x6e800`/`0x6e900` `INTF_TEAR` fallback, `SDE_ERROR` guard on missing tearcheck ops, cold DSI enable/kickoff guard, `FX3SEL E5AO` markers. |
| `dispcc-sm8250.ko` | **Rebuilt (`0002`)** | From [Stage A clocks](../review-r47msg-display-stagea-20261202/src/clocks) (`85991c6c...`) + [0002 patch](PATCHES/0002-dispcc-kona-release-dsi0-handoff-votes.patch) | Sets `CLK_DONT_HOLD_STATE` on all **7** DSI0 boot-held clocks (`byte0_clk_src`, `esc0_clk_src`, `pclk0_clk_src`, `byte0_clk`, `byte0_intf_clk`, `esc0_clk`, `pclk0_clk`). |
| `lib/modules/5.15/modules.options` | **Appended** | `52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83` + [modules.options.append](PATCHES/modules.options.append) | Adds `options msm_drm fx3_cold_takeover=1`. |
| `fx3-drm-test` | **Rebuilt** | Static arm64 build from [fx3-drm-test.c](PATCHES/fx3-drm-test.c) | Preserves private-ns debugfs `enable=0`/`panic=0` guard, verifies cold-bind state, commits single Frame A via legacy `SETCRTC`, logs passive `prepare`/`enable` counts for all **9** clocks at `before_a`, `idle`, `after_esd_window`, drops master at `12 s`. |

---

## 2. Offline Build & Packaging Script (DO NOT RUN HERE — For Reviewed Build Phase)

Run in a fresh staging directory (`review-e5ao-build-20261202`) without modifying upstream snapshots (`review-e5t-dsi-build-20261202`, `review-r47msg-display-stagea-20261202`, or `review-e5ao-neon-analysis-20261202`):

```bash
#!/usr/bin/env bash
set -euo pipefail

F=/home/bruce/kernel_build/fx3_device_analysis
P=$F/review-e5ao-neon-analysis-20261202/PATCHES
R=$F/review-e5ao-build-20261202
A=$F/review-e5al-legacy-setcrtc-20261202
E=$F/review-e5t-dsi-build-20261202
C=$F/review-r47msg-display-stagea-20261202
B=$F/review-r47-qseecom-module-20261201
K=$F/review-r47m-qseecomd-20261202
U=$F/review-e5af-drm-vblank-20261202
PACK=$F/phase2-ufs-e4-20261130/tools/pack_boot.py
CMD=$F/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
CC=/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang

base=$A/work/initramfs-e5al.cpio.gz
ramdisk=$R/work/initramfs-e5ao.cpio.gz
image=$R/E5ao-cold-takeover.img

# Gate 1: Verify exact immutable baseline inputs
sha256sum -c <<'EOF_HASH'
5c98f545f1775d0a38285d65eb8398a7ffe57eb06bd8c97955f8be478c042657  /home/bruce/kernel_build/fx3_device_analysis/review-e5al-legacy-setcrtc-20261202/E5al-legacy-setcrtc.img
b38a73039b3260a98f777acf984c798aefbeeed70ffc21f6911cd4c5958daf9b  /home/bruce/kernel_build/fx3_device_analysis/review-e5al-legacy-setcrtc-20261202/work/initramfs-e5al.cpio.gz
cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c  /home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/msm_drm.ko
85991c6c4a54a289b7c6a2aa45549724bcc24246f1185636588748fb1627f83b  /home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stagea-20261202/dispcc-sm8250.ko
031e057dc42fcbf0e0779b61f291f4a4433c0a7506aa4d309cca21c33277bcd6  /home/bruce/kernel_build/fx3_device_analysis/review-r47msg-display-stageb-20261202/mdss-pll.ko
e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56  /home/bruce/kernel_build/fx3_device_analysis/review-r47m-qseecomd-20261202/Image-r47m
8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66  /home/bruce/kernel_build/fx3_device_analysis/review-e5t-dsi-build-20261202/dtb-e5s-display.dtb
7c6b20a43286f381bbb3f7cea218df958cb7999fddf484b065887ea69ce57827  /home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt
39f2523ea6bc136aab05ae2f2640ce2509f7e0400ad3ba0efa4878f4ed816de3  /home/bruce/kernel_build/fx3_device_analysis/review-r47m-qseecomd-20261202/r47m-sg.img
EOF_HASH

# Stage clean build copies and apply patches with zero fuzz
mkdir -p "$R/work/tmp" "$R/src"
cp -a "$E/src/display-drivers" "$R/src/display-drivers"
cp -a "$C/src/clocks" "$R/src/clocks"
cp -a --reflink=auto "$E/work/vendor-out" "$R/work/vendor-out"
cp "$E/build-drm.sh" "$R/build-drm.sh"

patch --fuzz=0 -p1 -d "$R/src/display-drivers" < "$P/0001-msm-drm-quiesce-firmware-command-route.patch" > "$R/work/patch-0001.log"
patch --fuzz=0 -p1 -d "$R/src" < "$P/0002-dispcc-kona-release-dsi0-handoff-votes.patch" > "$R/work/patch-0002.log"

# Gate 2: Compile modules & static userspace helper
export TMPDIR="$R/work/tmp" PYTHONDONTWRITEBYTECODE=1
cmp -s "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp -s "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"
VENDOR_KBUILD=1 bash "$R/build-drm.sh" drm > "$R/work/build-drm.log" 2>&1
VENDOR_KBUILD=1 bash "$R/build-drm.sh" clocks > "$R/work/build-clocks.log" 2>&1
cmp -s "$E/work/vendor-out/.config" "$R/work/vendor-out/.config"
cmp -s "$E/work/vendor-out/Module.symvers" "$R/work/vendor-out/Module.symvers"

"$CC" -static -O2 -Wall -Wextra -Werror -I"$U" \
  "$P/fx3-drm-test.c" -o "$R/work/fx3-drm-test"

# Build updated modules.options + initramfs replacement spec
python3 - "$R" "$P" "$B" "$base" <<'PY'
import gzip, hashlib, json, runpy, sys
from pathlib import Path

r, p, b, base = map(Path, sys.argv[1:])
entries = runpy.run_path(str(b / "tools/edit-initramfs.py"))["entries"]
files = {name: data for name, _, data, _ in entries(gzip.decompress(base.read_bytes()))}
key = b"lib/modules/5.15/modules.options"
assert hashlib.sha256(files[key]).hexdigest() == "52228acca6224fe396a15799815234d8f22511bd639038afb9b51b4818af5f83"
opts = r / "work/modules.options"
opts.write_bytes(files[key] + (p / "modules.options.append").read_bytes())
(r / "work/initramfs-spec.json").write_text(json.dumps({
    "replace": {
        key.decode(): str(opts),
        "lib/modules/5.15/msm_drm.ko": str(r / "src/display-drivers/msm/msm_drm.ko"),
        "lib/modules/5.15/dispcc-sm8250.ko": str(r / "src/clocks/dispcc-sm8250.ko"),
        "fx3-drm-test": str(r / "work/fx3-drm-test"),
    },
    "add_template": "fx3-early-adb",
}, indent=2) + "\n")
PY

python3 "$B/tools/edit-initramfs.py" "$base" "$ramdisk" "$R/work/initramfs-spec.json" > "$R/work/initramfs-edit.log"
python3 "$PACK" "$image" "$K/Image-r47m" "$ramdisk" "$E/dtb-e5s-display.dtb" "$(cat "$CMD")" > "$R/work/pack.log"
```

---

## 3. Six-Gate Offline Verification Checklist (After Build, Before Flash/Boot)

All six gates must pass in `$R/work` before generating `SHA256SUMS` or unlocking a test run:

1. **Gate 1 — Input Hashes & Zero-Fuzz Patch Apply:**
   - Every baseline hash matches `sha256sum -c` above, and `patch --fuzz=0 -p1` exits `0` cleanly on both `0001` (all 16 files in `display-drivers`) and `0002` (`clocks/dispcc-sm8250.c`).
2. **Gate 2 — Compiler Warnings / Build Hygiene:**
   - `build-drm.log` and `build-clocks.log` show `MODPOST` with zero undefined symbols (`of_node_name_eq` resolves against `$B/kernel/Module.symvers`).
   - `$CC -static -O2 -Wall -Wextra -Werror` builds `fx3-drm-test` with zero warnings.
3. **Gate 3 — Module ABI, `vermagic`, Parameters & Symbols:**
   - Run `modinfo` and ELF section/symbol verification on rebuilt `msm_drm.ko` and `dispcc-sm8250.ko`:
     - Exact `vermagic` matches `5.15.197-...` ABI flags of `r47/vmlinux` (`.gnu.linkonce.this_module` size = `960` bytes on both).
     - `modinfo msm_drm.ko` lists `parm: fx3_cold_takeover:Quiesce the inherited Find X3 command route before KMS (bool)`.
     - All `__versions` CRCs match `$B/kernel/vmlinux` or shipped peer modules (`clk-qcom.ko`, `qcom-scm.ko`, `qseecom.ko`, `mdss-pll.ko`); `of_node_name_eq` matches `0x34f46cda`.
     - Verify `dispcc-sm8250.ko` disassembly/rodata confirms `CLK_DONT_HOLD_STATE` (`BIT(30)` / `0x40000000`) in `.flags` for all 7 DSI0 clocks (`byte0_clk_src`, `esc0_clk_src`, `pclk0_clk_src`, `byte0_clk`, `byte0_intf_clk`, `esc0_clk`, `pclk0_clk`).
4. **Gate 4 — Exact Initramfs Member Diff vs E5al:**
   - Parse packed ramdisk from `$image` and compare every `newc` record against `initramfs-e5al.cpio.gz`:
     - Total record count is identical; **only** `lib/modules/5.15/modules.options`, `lib/modules/5.15/msm_drm.ko`, `lib/modules/5.15/dispcc-sm8250.ko`, and `fx3-drm-test` differ. All other members (including `mdss-pll.ko`, `init`, `modules.load`, `clk-qcom.ko`, `arm_smmu.ko`) are byte-identical.
     - `modules.options` ends with `options msm_drm fx3_cold_takeover=1`.
     - `strings` on packed `fx3-drm-test` confirms `FX3SEL E5AO`, `dri/0/debug/enable`, `dri/0/debug/panic`, and all 9 clock names (`disp_cc_mdss_{byte0,esc0,pclk0}_clk_src`, `disp_cc_mdss_{byte0,byte0_intf,esc0,pclk0}_clk`, `dsi0_phy_pll_out_dsiclk`, `dsi0pll_vco_clk`).
5. **Gate 5 — Boot Payload Readback Verification:**
   ```bash
   python3 "$E/scripts/verify-boot.py" "$image" "$K/Image-r47m" "$ramdisk" \
     "$E/dtb-e5s-display.dtb" "$CMD" "$K/r47m-sg.img" > "$R/work/payload-readback.txt"
   ```
   Verify byte-for-byte kernel/ramdisk/dtb/cmdline match, Android boot header v2 (`page=4096`), zero padding.
6. **Gate 6 — Final Offline Kernel/Module ABI Gate:**
   ```bash
   python3 "$B/tools/offline-gate.py" "$B/kernel/vmlinux" "$B/kernel/modules.builtin" \
     "$image" > "$R/work/offline-gate.txt"
   rg -qx 'RESULT PASS' "$R/work/offline-gate.txt"
   sha256sum "$image" "$R/work/initramfs-e5ao.cpio.gz" \
     "$R/src/display-drivers/msm/msm_drm.ko" "$R/src/clocks/dispcc-sm8250.ko" \
     "$R/work/fx3-drm-test" > "$R/SHA256SUMS"
   ```
