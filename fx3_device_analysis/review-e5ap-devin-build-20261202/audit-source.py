#!/usr/bin/env python3
"""Gate 8: static audit of the patched source that was actually compiled.

Quotes the relevant lines (file:line) and asserts the required ordering.
usage: audit-source.py BUILD_DIR
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
msm = root / "src/display-drivers/msm"
fails = []


def lines(rel):
    return (msm / rel).read_text().splitlines()


def find(rel, pattern, start=0, end=None):
    text = lines(rel)
    for i in range(start, end if end is not None else len(text)):
        if re.search(pattern, text[i]):
            return i
    fails.append(f"{rel}: pattern not found: {pattern}")
    return None


def quote(rel, first, last, title):
    text = lines(rel)
    print(f"--- {title}: {rel}:{first + 1}-{last + 1}")
    for i in range(first, last + 1):
        print(f"{rel}:{i + 1}: {text[i]}")


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


def body(rel, signature):
    """Return (start, end) line indexes of a top-level C function."""
    text = lines(rel)
    s = find(rel, signature)
    e = next(i for i in range(s, len(text)) if text[i] in ("}", "};"))
    return s, e


# 1. INTF autorefresh mandatory, PP autorefresh optional.
rel = "sde/sde_rm.c"
s, e = body(rel, r"^int sde_rm_quiesce_boot_cmd\(")
quote(rel, s, e, "sde_rm_quiesce_boot_cmd")
fn = "\n".join(lines(rel)[s:e + 1])
i_req = find(rel, r"if \(!intf \|\| !intf->ops\.setup_autorefresh\)", s, e)
i_call = find(rel, r"rc = intf->ops\.setup_autorefresh\(intf, &disabled\);", s, e)
p_opt = find(rel, r"if \(!pp\[i\]->ops\.setup_autorefresh\)", s, e)
check(i_req is not None and i_call is not None and i_req < i_call,
      "INTF_1 setup_autorefresh is required and is the call that disables autorefresh")
check(p_opt is not None and lines(rel)[p_opt + 1].strip() == "continue;",
      "PP setup_autorefresh is optional (missing op -> continue, not -EOPNOTSUPP)")
check(not re.search(r"!pp\[i\]\s*\|\|\s*!pp\[i\]->ops\.setup_autorefresh", fn),
      "the E5ao 'if (!pp[i] || !pp[i]->ops.setup_autorefresh) return -EOPNOTSUPP' gate is absent")
check(fn.index("intf->ops.setup_autorefresh(intf") < fn.index("sde_hw_ctl_quiesce_boot_cmd(ctl, route)"),
      "INTF autorefresh is disabled before the CTL quiesce")

# 2. PHY version range accepts v4.1.
rel = "dsi/dsi_display.c"
s, e = body(rel, r"^int dsi_display_fx3_drop_boot_link\(")
quote(rel, s, s + 13, "dsi_display_fx3_drop_boot_link gate")
fn = "\n".join(lines(rel)[s:e + 1])
check("phy->hw.version < DSI_PHY_VERSION_4_0" in fn and "phy->hw.version > DSI_PHY_VERSION_4_3_2" in fn,
      "PHY gate is the range DSI_PHY_VERSION_4_0..DSI_PHY_VERSION_4_3_2")
check("!= DSI_PHY_VERSION_4_0" not in fn, "the v4.0-only equality gate is absent")
rel_h = "dsi/dsi_phy_hw.h"
es, ee = body(rel_h, r"^enum dsi_phy_version \{")
ee = find(rel_h, r"^};", es)
quote(rel_h, es, ee, "enum dsi_phy_version")
enum = [re.match(r"\s*(DSI_PHY_VERSION_\w+)", l).group(1) for l in lines(rel_h)[es + 1:ee]
        if re.match(r"\s*DSI_PHY_VERSION_\w+", l)]
check(enum.index("DSI_PHY_VERSION_4_0") < enum.index("DSI_PHY_VERSION_4_1") <= enum.index("DSI_PHY_VERSION_4_3_2"),
      "DSI_PHY_VERSION_4_1 lies inside [4_0, 4_3_2] (sequential enum, no explicit values)")
check(all("=" not in l for l in lines(rel_h)[es + 1:ee] if "DSI_PHY_VERSION_" in l),
      "enum dsi_phy_version has no explicit initialisers")
check("dsi_phy_hw_v4_0_is_pll_on(&phy->hw)" in fn and "rc = -EBUSY" in fn,
      "pll_on is read after link-clock OFF and a set PLL enable bit fails with -EBUSY")

# 3. Kona INTF_TEAR fallback precedes the existing te_irq_offset registration block.
rel = "sde/sde_hw_catalog.c"
s, e = body(rel, r"^static int sde_intf_parse_dt\(")
fb = find(rel, r"else if \(IS_KONA_TARGET\(sde_cfg->hw_rev\) &&", s, e)
o1 = find(rel, r"intf->te_irq_offset = 0x6e800;", s, e)
o2 = find(rel, r"intf->te_irq_offset = 0x6e900;", s, e)
blk = find(rel, r"^\t\tif \(intf->te_irq_offset\) \{", s, e)
irq = find(rel, r"SDE_INTR_HWBLK_INTF_TEAR", blk or s, e)
te = find(rel, r"set_bit\(SDE_INTF_TE, &intf->features\);", blk or s, e)
quote(rel, fb - 4, te + 1, "Kona INTF_TEAR fallback and registration")
check(None not in (fb, o1, o2, blk, irq, te) and fb < o1 < o2 < blk < irq < te,
      "fallback sets te_irq_offset (0x6e800 INTF_1 / 0x6e900 INTF_2) before the existing "
      "if (intf->te_irq_offset) block that registers SDE_INTR_HWBLK_INTF_TEAR and sets SDE_INTF_TE")
check("intf->id == INTF_1" in lines(rel)[o1 - 1] and "intf->id == INTF_2" in lines(rel)[o2 - 1],
      "0x6e800 is bound to INTF_1 and 0x6e900 to INTF_2")
ver = find(rel, r"rc = sde_hw_ver_parse_dt\(dev, np, sde_cfg\);")
par = find(rel, r"rc = sde_intf_parse_dt\(np, sde_cfg\);")
quote(rel, ver, ver, "hw_rev source"); quote(rel, par, par, "intf parse call")
check(ver is not None and par is not None and ver < par, "hw_rev is parsed before sde_intf_parse_dt (IS_KONA_TARGET is meaningful)")
kona = find("sde/sde_hw_catalog.h", r"#define IS_KONA_TARGET\(rev\)")
quote("sde/sde_hw_catalog.h", kona, kona, "IS_KONA_TARGET")
rel = "sde/sde_hw_intf.c"
cap = find(rel, r"if \(cap & BIT\(SDE_INTF_TE\)\) \{")
ar = find(rel, r"ops->setup_autorefresh = sde_hw_intf_setup_autorefresh_config;", cap or 0)
quote(rel, cap, ar, "INTF ops gated by SDE_INTF_TE")
check(cap is not None and ar is not None and ar - cap < 10,
      "SDE_INTF_TE installs intf setup_tearcheck/enable_tearcheck/setup_autorefresh")
rel = "sde/sde_encoder_phys_cmd.c"
m = find(rel, r'SDE_ERROR\("FX3SEL E5AO missing tearcheck ops')
quote(rel, m - 3, m + 2, "loud missing-tearcheck error")

# 4. 0003: global reglog cleared before the reglog is freed.
rel = "sde_dbg.c"
s, e = body(rel, r"^void sde_dbg_destroy\(void\)")
quote(rel, s, e, "sde_dbg_destroy")
clr = find(rel, r"^\tsde_dbg_base_reglog = NULL;", s, e)
dst = find(rel, r"^\tsde_reglog_destroy\(sde_dbg_base\.reglog\);", s, e)
check(clr is not None and dst is not None and clr < dst, "sde_dbg_base_reglog = NULL precedes sde_reglog_destroy()")
rel = "sde_dbg_evtlog.c"
s, e = body(rel, r"^void sde_reglog_destroy\(")
quote(rel, s, e, "sde_reglog_destroy (the vfree)")
s, e = body(rel, r"^void sde_reglog_log\(")
quote(rel, s, s + 8, "sde_reglog_log reader")
check(find(rel, r"if \(!reglog \|\| !reglog->enable\)", s, e) is not None,
      "SDE_REG_LOG reader returns early on a NULL global")
rel = "msm_drv.c"
d = find(rel, r"^\tsde_dbg_destroy\(\);")
c = find(rel, r"^\tdrm_mode_config_cleanup\(ddev\);")
quote(rel, d, c, "msm_drm_uninit order (E5ao Oops path)")
check(d is not None and c is not None and d < c, "uninit destroys sde_dbg before drm_mode_config_cleanup (why 0003 is needed)")

# 5. Opt-in, TE route, and cold guards.
rel = "sde/sde_kms.c"
s, e = body(rel, r"^static int sde_kms_cont_splash_config\(")
g = find(rel, r"if \(fx3_cold_takeover && !state && !sde_in_trusted_vm\(sde_kms\)\)", s, e)
quote(rel, g, g + 6, "cold takeover is opt-in and aborts cont-splash on error")
k = find(rel, r'SDE_ERROR\("FX3SEL E5AO kickoff_blocked')
quote(rel, k - 4, k + 2, "kickoff guard")

print()
if fails:
    print("SOURCE AUDIT FAIL")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("SOURCE AUDIT PASS")
