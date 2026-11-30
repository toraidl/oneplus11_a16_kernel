#!/usr/bin/env python3
"""Generate the FX3 read-only logging patch for arm-smmu.c.

Input is the S2 breadcrumb+skip-init arm-smmu.c snapshot.  The transformation
only inserts read-only register sampling and dev_info() logging; it does not
implement handoff pinning or alter SMR/S2CR/CB write sequences.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130')
BASE = ROOT / 'source/baseline/arm-smmu.c'
PATCHED = ROOT / 'source/patched/arm-smmu.c'
PATCH = ROOT / 'patch/arm-smmu-readonly-log.patch'
GENJSON = ROOT / 'evidence/patch-generation.json'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def require(text: str, needle: str, name: str) -> int:
    pos = text.find(needle)
    if pos < 0:
        raise RuntimeError(f'missing required anchor: {name}')
    return pos


def replace_once(text: str, old: str, new: str, name: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f'{name}: expected 1 occurrence, found {count}')
    return text.replace(old, new, 1)


def replace_region(text: str, start_marker: str, end_marker: str, replacement: str, name: str) -> str:
    start = require(text, start_marker, name + ' start')
    end = text.find(end_marker, start + len(start_marker))
    if end < 0:
        raise RuntimeError(f'missing required anchor: {name} end')
    return text[:start] + replacement + text[end:]


HELPER = r'''
#define FX3SMU_LOG_BUDGET_BYTES	32768
#define FX3SMU_LOG_BUF_SIZE	192
static atomic_t fx3smu_log_budget = ATOMIC_INIT(FX3SMU_LOG_BUDGET_BYTES);
static atomic_t fx3smu_log_truncated = ATOMIC_INIT(0);

/*
 * Emit one compact diagnostic line under a module-global FX3-payload budget.
 * This helper is logging-only: it performs no SMMU register access itself.
 * dev_name fields in the formats below are bounded; the device prefix added
 * by dev_info() itself is kernel metadata and is not charged to this budget.
 */
static void fx3smu_log(struct arm_smmu_device *smmu, const char *tag,
		       const char *fmt, ...)
{
	char buf[FX3SMU_LOG_BUF_SIZE];
	va_list args;
	int len, cost;

	va_start(args, fmt);
	len = vscnprintf(buf, sizeof(buf), fmt, args);
	va_end(args);

	cost = len + strlen(tag) + 3;
	if (atomic_sub_return(cost, &fx3smu_log_budget) < 0) {
		if (!atomic_xchg(&fx3smu_log_truncated, 1))
			dev_info(smmu->dev, "%s: log truncated at 32KiB budget\n", tag);
		return;
	}

	dev_info(smmu->dev, "%s: %s\n", tag, buf);
}

static u32 fx3smu_decode_valid(struct arm_smmu_device *smmu, u32 smr, u32 s2cr)
{
	if (smmu->features & ARM_SMMU_FEAT_EXIDS)
		return FIELD_GET(ARM_SMMU_S2CR_EXIDVALID, s2cr);

	return FIELD_GET(ARM_SMMU_SMR_VALID, smr);
}

static u32 fx3smu_decode_mask(struct arm_smmu_device *smmu, u32 smr)
{
	/* In non-EXIDS mode VALID shares bit 31 with the architectural mask field. */
	if (!(smmu->features & ARM_SMMU_FEAT_EXIDS))
		smr &= ~ARM_SMMU_SMR_VALID;

	return FIELD_GET(ARM_SMMU_SMR_MASK, smr);
}

/* Read-only snapshot of live stream mapping and context-bank state. */
static void fx3smu_dump_mapping_state(struct arm_smmu_device *smmu)
{
	u32 i, valid_count = 0, trans_count = 0;
	bool exids = smmu->features & ARM_SMMU_FEAT_EXIDS;

	fx3smu_log(smmu, "FX3SMR",
		   "dump_begin groups=%u cbs=%u EXIDS=%u skip_init=%u sCR0=0x%08x",
		   smmu->num_mapping_groups, smmu->num_context_banks, exids,
		   !!(smmu->options & ARM_SMMU_OPT_SKIP_INIT),
		   arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_sCR0));

	for (i = 0; i < smmu->num_mapping_groups; i++) {
		u32 smr = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_SMR(i));
		u32 s2cr = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(i));
		u32 valid = fx3smu_decode_valid(smmu, smr, s2cr);
		u32 type = FIELD_GET(ARM_SMMU_S2CR_TYPE, s2cr);

		valid_count += valid;
		trans_count += valid && type == S2CR_TYPE_TRANS;
		fx3smu_log(smmu, "FX3SMR",
			   "idx=%u SMR=0x%08x S2CR=0x%08x VALID=%u EXIDS=%u EXIDVALID=%u ID=0x%04x MASK=0x%04x TYPE=%u CBNDX=0x%02x SHCFG=0x%x PRIVCFG=0x%x",
			   i, smr, s2cr, valid, exids,
			   FIELD_GET(ARM_SMMU_S2CR_EXIDVALID, s2cr),
			   FIELD_GET(ARM_SMMU_SMR_ID, smr),
			   fx3smu_decode_mask(smmu, smr), type,
			   FIELD_GET(ARM_SMMU_S2CR_CBNDX, s2cr),
			   FIELD_GET(ARM_SMMU_S2CR_SHCFG, s2cr),
			   FIELD_GET(ARM_SMMU_S2CR_PRIVCFG, s2cr));
	}

	for (i = 0; i < smmu->num_context_banks; i++) {
		u32 sctlr = arm_smmu_cb_read(smmu, i, ARM_SMMU_CB_SCTLR);
		u32 cbar = arm_smmu_gr1_read(smmu, ARM_SMMU_GR1_CBAR(i));

		fx3smu_log(smmu, "FX3SMR",
			   "cb=%u SCTLR=0x%08x CBAR=0x%08x CBAR_TYPE=%u VMID=0x%02x BPSHCFG=0x%x IRPTNDX=0x%02x M=%u CFRE=%u CFIE=%u",
			   i, sctlr, cbar,
			   FIELD_GET(ARM_SMMU_CBAR_TYPE, cbar),
			   FIELD_GET(ARM_SMMU_CBAR_VMID, cbar),
			   FIELD_GET(ARM_SMMU_CBAR_S1_BPSHCFG, cbar),
			   FIELD_GET(ARM_SMMU_CBAR_IRPTNDX, cbar),
			   FIELD_GET(ARM_SMMU_SCTLR_M, sctlr),
			   FIELD_GET(ARM_SMMU_SCTLR_CFRE, sctlr),
			   FIELD_GET(ARM_SMMU_SCTLR_CFIE, sctlr));
	}

	fx3smu_log(smmu, "FX3SMR",
		   "dump_end groups=%u cbs=%u valid=%u trans_valid=%u budget_remaining=%d",
		   smmu->num_mapping_groups, smmu->num_context_banks,
		   valid_count, trans_count, atomic_read(&fx3smu_log_budget));
}
'''

NEW_TEST = r'''static void arm_smmu_test_smr_masks(struct arm_smmu_device *smmu)
{
	u32 smr, write_val, before, after;
	int i;

	if (!smmu->smrs) {
		fx3smu_log(smmu, "FX3SMRTEST", "event=skip reason=no_smrs");
		return;
	}

	fx3smu_log(smmu, "FX3SMRTEST", "event=enter groups=%u",
		   smmu->num_mapping_groups);

	/* For slave side secure targets, as we can't write to the
	 * global space, set the sme mask values to default.
	 */
	if (arm_smmu_is_static_cb(smmu)) {
		smmu->streamid_mask = SID_MASK;
		smmu->smr_mask_mask = SMR_MASK_MASK;
		fx3smu_log(smmu, "FX3SMRTEST", "event=skip reason=static_cb");
		return;
	}
	/*
	 * If we've had to accommodate firmware memory regions, we may
	 * have live SMRs by now; tread carefully...
	 *
	 * Somewhat perversely, not having a free SMR for this test implies we
	 * can get away without it anyway, as we'll only be able to 'allocate'
	 * these SMRs for the ID/mask values we're already trusting to be OK.
	 */
	for (i = 0; i < smmu->num_mapping_groups; i++)
		if (!smmu->smrs[i].valid)
			goto smr_ok;
	fx3smu_log(smmu, "FX3SMRTEST", "event=skip reason=no_free_sme");
	return;
smr_ok:
	before = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_SMR(i));
	fx3smu_log(smmu, "FX3SMRTEST",
		   "event=select idx=%d SMR_BEFORE=0x%08x", i, before);

	/*
	 * SMR.ID bits may not be preserved if the corresponding MASK
	 * bits are set, so check each one separately. We can reject
	 * masters later if they try to claim IDs outside these masks.
	 */
	write_val = FIELD_PREP(ARM_SMMU_SMR_ID, smmu->streamid_mask);
	arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_SMR(i), write_val);
	smr = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_SMR(i));
	smmu->streamid_mask = FIELD_GET(ARM_SMMU_SMR_ID, smr);
	after = smr;
	fx3smu_log(smmu, "FX3SMRTEST",
		   "event=id_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x streamid_mask=0x%04x",
		   i, write_val, after, (unsigned int)smmu->streamid_mask);

	write_val = FIELD_PREP(ARM_SMMU_SMR_MASK, smmu->streamid_mask);
	arm_smmu_gr0_write(smmu, ARM_SMMU_GR0_SMR(i), write_val);
	smr = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_SMR(i));
	smmu->smr_mask_mask = FIELD_GET(ARM_SMMU_SMR_MASK, smr);
	after = smr;
	fx3smu_log(smmu, "FX3SMRTEST",
		   "event=mask_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x smr_mask_mask=0x%04x",
		   i, write_val, after, (unsigned int)smmu->smr_mask_mask);
	fx3smu_log(smmu, "FX3SMRTEST",
		   "event=done idx=%d streamid_mask=0x%04x smr_mask_mask=0x%04x",
		   i, (unsigned int)smmu->streamid_mask,
		   (unsigned int)smmu->smr_mask_mask);
}
'''

NEW_ADD_MASTER = r'''static int arm_smmu_domain_add_master(struct arm_smmu_domain *smmu_domain,
				      struct arm_smmu_master_cfg *cfg,
				      struct iommu_fwspec *fwspec)
{
	struct arm_smmu_device *smmu = smmu_domain->smmu;
	struct arm_smmu_s2cr *s2cr = smmu->s2crs;
	const char *dname = smmu_domain->dev ? dev_name(smmu_domain->dev) : "unknown";
	u8 cbndx = smmu_domain->cfg.cbndx;
	enum arm_smmu_s2cr_type type;
	int i, idx;

	if (smmu_domain->stage == ARM_SMMU_DOMAIN_BYPASS)
		type = S2CR_TYPE_BYPASS;
	else
		type = S2CR_TYPE_TRANS;

	mutex_lock(&smmu->stream_map_mutex);
	for_each_cfg_sme(cfg, fwspec, i, idx) {
		u16 sid = FIELD_GET(ARM_SMMU_SMR_ID, fwspec->ids[i]);
		u32 s2cr_before = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(idx));
		u32 s2cr_after;

		if (type == s2cr[idx].type && cbndx == s2cr[idx].cbndx) {
			s2cr_after = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(idx));
			fx3smu_log(smmu, "FX3SME",
				   "ev=attach_reuse dev=%.48s SID=0x%04x IDX=%d CBNDX=%u S2CR_PRE=0x%08x S2CR_POST=0x%08x TYPE=%u",
				   dname, (unsigned int)sid, idx, cbndx,
				   s2cr_before, s2cr_after, type);
			continue;
		}

		s2cr[idx].type = type;
		s2cr[idx].privcfg = S2CR_PRIVCFG_DEFAULT;
		s2cr[idx].cbndx = cbndx;
		arm_smmu_write_s2cr(smmu, idx);
		s2cr_after = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(idx));
		fx3smu_log(smmu, "FX3SME",
			   "ev=attach_write dev=%.48s SID=0x%04x IDX=%d CBNDX=%u S2CR_PRE=0x%08x S2CR_POST=0x%08x TYPE=%u",
			   dname, (unsigned int)sid, idx, cbndx,
			   s2cr_before, s2cr_after, type);
	}
	mutex_unlock(&smmu->stream_map_mutex);

	return 0;
}
'''


def main() -> int:
    baseline = BASE.read_text()
    text = baseline

    old = '''static void arm_smmu_destroy_domain_context(struct iommu_domain *domain);

static int arm_smmu_setup_default_domain'''
    new = '''static void arm_smmu_destroy_domain_context(struct iommu_domain *domain);
static void fx3smu_log(struct arm_smmu_device *smmu, const char *tag,
		       const char *fmt, ...);

static int arm_smmu_setup_default_domain'''
    text = replace_once(text, old, new, 'fx3smu_log forward declaration')

    marker = "\n/*\n * The width of SMR's mask field depends on sCR0_EXIDENABLE, so this function\n"
    if text.count(marker) != 1:
        raise RuntimeError(f'helper insertion marker count={text.count(marker)}')
    text = text.replace(marker, '\n' + HELPER + marker, 1)

    text = replace_region(
        text,
        'static void arm_smmu_test_smr_masks(struct arm_smmu_device *smmu)\n{',
        '\n\nstatic int arm_smmu_find_sme',
        NEW_TEST,
        'arm_smmu_test_smr_masks',
    )

    old = '''\t\tret = arm_smmu_find_sme(smmu, sid, mask);
\t\tif (ret < 0)
\t\t\tgoto out_err;

\t\tidx = ret;
'''
    new = '''\t\tret = arm_smmu_find_sme(smmu, sid, mask);
\t\tfx3smu_log(smmu, "FX3SME",
\t\t\t   "ev=alloc_match dev=%.48s SID=0x%04x MASK=0x%04x IDX=%d RET=%d CONFIG=%d",
\t\t\t   dev_name(dev), (unsigned int)sid, (unsigned int)mask,
\t\t\t   ret, ret, config_smrs);
\t\tif (ret < 0)
\t\t\tgoto out_err;

\t\tidx = ret;
'''
    text = replace_once(text, old, new, 'alloc match logging')

    old = '''\t/* It worked! Now, poke the actual hardware */
\tfor_each_cfg_sme(cfg, fwspec, i, idx)
\t\tarm_smmu_write_sme(smmu, idx);
'''
    new = '''\t/* It worked! Now, poke the actual hardware */
\tfor_each_cfg_sme(cfg, fwspec, i, idx) {
\t\tu16 sid = FIELD_GET(ARM_SMMU_SMR_ID, fwspec->ids[i]);
\t\tu16 mask = FIELD_GET(ARM_SMMU_SMR_MASK, fwspec->ids[i]);
\t\tu32 s2cr_before = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(idx));
\t\tu32 s2cr_after;

\t\tarm_smmu_write_sme(smmu, idx);
\t\ts2cr_after = arm_smmu_gr0_read(smmu, ARM_SMMU_GR0_S2CR(idx));
\t\tfx3smu_log(smmu, "FX3SME",
\t\t\t   "ev=alloc_write dev=%.48s SID=0x%04x MASK=0x%04x IDX=%d CBNDX=%d S2CR_PRE=0x%08x S2CR_POST=0x%08x",
\t\t\t   dev_name(dev), (unsigned int)sid, (unsigned int)mask,
\t\t\t   idx, -1, s2cr_before, s2cr_after);
\t}
'''
    text = replace_once(text, old, new, 'alloc write readback logging')

    text = replace_region(
        text,
        'static int arm_smmu_domain_add_master(struct arm_smmu_domain *smmu_domain,\n',
        '\n\nstatic int arm_smmu_setup_default_domain',
        NEW_ADD_MASTER,
        'arm_smmu_domain_add_master',
    )

    old = '''\tcfg->cbndx = ret;
\tif (smmu->version < ARM_SMMU_V2) {
'''
    new = '''\tcfg->cbndx = ret;
\tfx3smu_log(smmu, "FX3SME",
\t\t   "ev=cb_alloc dev=%.48s CBNDX=%u STAGE=%d CBAR=%d START=%d",
\t\t   dev_name(dev), cfg->cbndx, smmu_domain->stage, cfg->cbar, start);
\tif (smmu->version < ARM_SMMU_V2) {
'''
    text = replace_once(text, old, new, 'cb allocation logging')

    old = '''\tdev_info(dev,
\t\t\t"SMMU-PROBE-BREADCRUMB step=reset_call_after ret=0\\n");
\tdev_info(dev,
\t\t\t"SMMU-PROBE-BREADCRUMB step=smr_mask_test_before ret=0\\n");
'''
    new = '''\tdev_info(dev,
\t\t\t"SMMU-PROBE-BREADCRUMB step=reset_call_after ret=0\\n");
\tfx3smu_dump_mapping_state(smmu);
\tdev_info(dev,
\t\t\t"SMMU-PROBE-BREADCRUMB step=smr_mask_test_before ret=0\\n");
'''
    text = replace_once(text, old, new, 'post-reset dump insertion')

    PATCHED.write_text(text)

    diff = ''.join(difflib.unified_diff(
        baseline.splitlines(keepends=True),
        text.splitlines(keepends=True),
        fromfile='a/drivers/iommu/arm/arm-smmu/arm-smmu.c',
        tofile='b/drivers/iommu/arm/arm-smmu/arm-smmu.c',
    ))
    PATCH.write_text(diff)

    write_patterns = [
        r'arm_smmu_gr0_write\s*\(',
        r'arm_smmu_gr1_write\s*\(',
        r'arm_smmu_cb_write\s*\(',
        r'arm_smmu_cb_writeq\s*\(',
        r'arm_smmu_write_sme\s*\(',
        r'arm_smmu_write_s2cr\s*\(',
        r'arm_smmu_write_smr\s*\(',
        r'arm_smmu_writel\s*\(',
        r'arm_smmu_writeq\s*\(',
        r'bitmap_set\s*\(\s*smmu->context_map',
    ]
    write_counts = {}
    for pat in write_patterns:
        write_counts[pat] = {
            'baseline': len(re.findall(pat, baseline)),
            'patched': len(re.findall(pat, text)),
            'unchanged': len(re.findall(pat, baseline)) == len(re.findall(pat, text)),
        }

    added = [ln[1:] for ln in diff.splitlines() if ln.startswith('+') and not ln.startswith('+++')]
    removed = [ln[1:] for ln in diff.splitlines() if ln.startswith('-') and not ln.startswith('---')]
    checks = {
        'patch_nonempty': bool(diff),
        'has_fx3smr_prefix': 'FX3SMR' in text,
        'has_fx3sme_prefix': 'FX3SME' in text,
        'has_fx3smrtest_prefix': 'FX3SMRTEST' in text,
        'dump_between_reset_and_test': text.find('fx3smu_dump_mapping_state(smmu);') < text.find('arm_smmu_test_smr_masks(smmu);', text.find('arm_smmu_device_probe')),
        'no_new_write_call_counts': all(v['unchanged'] for v in write_counts.values()),
        'no_context_map_mutation_added': not any('bitmap_set' in ln and 'context_map' in ln for ln in added),
        'no_smrs_context_import_added': not any(('smmu->smrs[' in ln or 'smmu->s2crs[' in ln) and '=' in ln for ln in added),
        'write_call_counts': write_counts,
        'added_lines': len(added),
        'removed_lines': len(removed),
    }
    checks['pass'] = all(v for k, v in checks.items() if k != 'write_call_counts' and k not in ('added_lines', 'removed_lines'))

    result = {
        'baseline': str(BASE),
        'baseline_sha256': sha256(BASE),
        'patched': str(PATCHED),
        'patched_sha256': sha256(PATCHED),
        'patch': str(PATCH),
        'patch_sha256': sha256(PATCH),
        'patch_bytes': PATCH.stat().st_size,
        'checks': checks,
    }
    GENJSON.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'pass': checks['pass'], 'patch': str(PATCH), 'patch_sha256': result['patch_sha256'], 'added_lines': len(added), 'removed_lines': len(removed)}, indent=2))
    return 0 if checks['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
