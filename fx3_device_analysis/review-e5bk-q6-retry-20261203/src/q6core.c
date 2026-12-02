// SPDX-License-Identifier: GPL-2.0
// Copyright (c) 2011-2017, The Linux Foundation. All rights reserved.
// Copyright (c) 2018, Linaro Limited

#include <linux/bitmap.h>
#include <linux/completion.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/soc/qcom/apr.h>
#include <linux/workqueue.h>

#include "q6core.h"
#include "q6dsp-errno.h"

#define AVCS_GET_STATE		0x0001290c
#define AVCS_GET_STATE_RSP	0x0001290d
#define AVCS_GET_VERSIONS	0x00012905
#define AVCS_GET_VERSIONS_RSP	0x00012906
#define AVCS_GET_FWK_VERSION	0x0001292c
#define AVCS_GET_FWK_VERSION_RSP	0x0001292d
#define FX3_APR_REPLY_MS	250

struct q6core {
	struct apr_device *adev;
	struct completion reply;
	struct delayed_work diagnostic;
	unsigned long diagnostic_start;
	unsigned int diagnostic_attempt;
	spinlock_t rx_lock;
	u32 token;
	u32 request;
	int rc;
	u32 state;
	struct q6core_svc_api_info versions[APR_SVC_MAX];
	unsigned long listed[BITS_TO_LONGS(APR_SVC_MAX)];
	bool queried_versions;
};

/* Protect the single CORE endpoint and serialize callers' APR queries. */
static DEFINE_MUTEX(q6core_lock);
static struct q6core *g_core;

static int q6core_versions(struct q6core *core, const u32 *payload, size_t words,
			   bool framework)
{
	size_t header = framework ? 5 : 2;
	size_t stride = framework ? 3 : 2;
	size_t i;
	u32 count;

	if (words < header)
		return -EPROTO;
	count = payload[header - 1];
	if (count > (words - header) / stride)
		return -EPROTO;

	bitmap_zero(core->listed, APR_SVC_MAX);
	for (i = 0; i < count; i++) {
		const u32 *entry = payload + header + i * stride;
		u32 id = entry[0];

		if (id >= APR_SVC_MAX)
			continue;
		core->versions[id] = (struct q6core_svc_api_info) {
			.service_id = id,
			.api_version = entry[1],
			.api_branch_version = framework ? entry[2] : 0,
		};
		__set_bit(id, core->listed);
	}
	return 0;
}

static int q6core_callback(struct apr_device *adev, struct apr_resp_pkt *data)
{
	struct q6core *core = dev_get_drvdata(&adev->dev);
	const u32 *payload = data->payload;
	size_t words = data->payload_size / sizeof(*payload);
	unsigned long flags;
	int rc;

	if (!core)
		return -ENODEV;

	spin_lock_irqsave(&core->rx_lock, flags);
	if (!core->request || data->hdr.token != core->token)
		goto out;
	switch (data->hdr.opcode) {
	case APR_BASIC_RSP_RESULT:
		if (words < 2 || payload[0] != core->request)
			goto out;
		if (!payload[1])
			goto out; /* A successful acknowledgment can precede the reply. */
		rc = payload[1] == ADSP_EUNSUPPORTED ? -EOPNOTSUPP : -EIO;
		break;
	case AVCS_GET_STATE_RSP:
		if (core->request != AVCS_GET_STATE)
			goto out;
		rc = words ? 0 : -EPROTO;
		if (!rc)
			core->state = payload[0];
		break;
	case AVCS_GET_FWK_VERSION_RSP:
		if (core->request != AVCS_GET_FWK_VERSION)
			goto out;
		rc = q6core_versions(core, payload, words, true);
		break;
	case AVCS_GET_VERSIONS_RSP:
		if (core->request != AVCS_GET_VERSIONS)
			goto out;
		rc = q6core_versions(core, payload, words, false);
		break;
	default:
		goto out;
	}
	core->request = 0;
	core->rc = rc;
	complete(&core->reply);
out:
	spin_unlock_irqrestore(&core->rx_lock, flags);
	return 0;
}

static int q6core_query(struct q6core *core, u32 opcode)
{
	struct apr_pkt pkt = {
		.hdr = {
			.hdr_field = APR_SEQ_CMD_HDR_FIELD,
			.pkt_size = APR_HDR_SIZE,
			.opcode = opcode,
		},
	};
	unsigned long flags;
	int rc;

	spin_lock_irqsave(&core->rx_lock, flags);
	reinit_completion(&core->reply);
	core->request = opcode;
	core->rc = -ETIMEDOUT;
	pkt.hdr.token = ++core->token;
	spin_unlock_irqrestore(&core->rx_lock, flags);

	rc = apr_send_pkt(core->adev, &pkt);
	if (rc >= 0)
		wait_for_completion_timeout(&core->reply,
					    msecs_to_jiffies(FX3_APR_REPLY_MS));

	spin_lock_irqsave(&core->rx_lock, flags);
	core->request = 0;
	if (rc >= 0)
		rc = core->rc;
	spin_unlock_irqrestore(&core->rx_lock, flags);
	return rc;
}

/* The caller holds q6core_lock. */
static int q6core_read_service(struct q6core *core, int svc_id,
			       struct q6core_svc_api_info *ainfo, bool refresh)
{
	int rc;

	if (refresh || !core->queried_versions) {
		rc = q6core_query(core, AVCS_GET_FWK_VERSION);
		if (rc == -EOPNOTSUPP || rc == -ETIMEDOUT)
			rc = q6core_query(core, AVCS_GET_VERSIONS);
		if (rc)
			return rc;
		core->queried_versions = true;
	}
	if (!test_bit(svc_id, core->listed))
		return -ENODATA;
	*ainfo = core->versions[svc_id];
	return 0;
}

int q6core_get_svc_api_info(int svc_id, struct q6core_svc_api_info *ainfo)
{
	int rc = -ENODEV;

	if (!ainfo || svc_id < 0 || svc_id >= APR_SVC_MAX)
		return -EINVAL;

	mutex_lock(&q6core_lock);
	if (g_core)
		rc = q6core_read_service(g_core, svc_id, ainfo, false);
	mutex_unlock(&q6core_lock);
	return rc;
}
EXPORT_SYMBOL_GPL(q6core_get_svc_api_info);

static int q6core_get_state(u32 *state)
{
	int rc = -ENODEV;

	mutex_lock(&q6core_lock);
	if (g_core) {
		rc = q6core_query(g_core, AVCS_GET_STATE);
		if (!rc)
			*state = g_core->state;
	}
	mutex_unlock(&q6core_lock);
	return rc;
}

bool q6core_is_adsp_ready(void)
{
	u32 state;

	return !q6core_get_state(&state) && state;
}
EXPORT_SYMBOL_GPL(q6core_is_adsp_ready);

static void q6core_diagnostic(struct work_struct *work)
{
	static const unsigned int offsets_s[] = { 0, 35, 55, 80 };
	struct q6core *core = container_of(to_delayed_work(work), struct q6core,
					  diagnostic);
	struct q6core_svc_api_info lsm = {};
	struct device *dev = &core->adev->dev;
	unsigned int attempt = core->diagnostic_attempt;
	unsigned long next, now;
	int state_rc, lsm_rc;
	u32 state;

	mutex_lock(&q6core_lock);
	/* Leave one second for the state query and both version opcodes. */
	if (g_core != core ||
	    time_after_eq(jiffies, core->diagnostic_start + 89 * HZ))
		goto out;

	state_rc = q6core_query(core, AVCS_GET_STATE);
	state = state_rc ? 0 : core->state;
	dev_info(dev, "FX3E5BK q6core_retry attempt=%u t_ms=%u rc=%d state=%u\n",
		 attempt, jiffies_to_msecs(jiffies - core->diagnostic_start),
		 state_rc, state);
	if (!attempt)
		dev_info(dev, "FX3E5BH q6core_get_state rc=%d state=%u\n",
			 state_rc, state);

	lsm_rc = q6core_read_service(core, APR_SVC_LSM, &lsm, true);
	dev_info(dev, "FX3E5BK LSM_retry attempt=%u t_ms=%u rc=%d api=%#x branch=%#x\n",
		 attempt, jiffies_to_msecs(jiffies - core->diagnostic_start),
		 lsm_rc, lsm.api_version, lsm.api_branch_version);
	if (!attempt)
		dev_info(dev, "FX3E5BH LSM service version rc=%d api=%#x branch=%#x\n",
			 lsm_rc, lsm.api_version, lsm.api_branch_version);

	attempt++;
	if ((!state_rc && state && !lsm_rc) || attempt == ARRAY_SIZE(offsets_s))
		goto out;

	core->diagnostic_attempt = attempt;
	next = core->diagnostic_start + offsets_s[attempt] * HZ;
	now = jiffies;
	if (time_before(now, core->diagnostic_start + 89 * HZ)) {
		schedule_delayed_work(&core->diagnostic,
				      time_after(next, now) ? next - now : 0);
	}
out:
	mutex_unlock(&q6core_lock);
}

static int q6core_probe(struct apr_device *adev)
{
	struct q6core *core;
	int rc = 0;

	core = devm_kzalloc(&adev->dev, sizeof(*core), GFP_KERNEL);
	if (!core)
		return -ENOMEM;
	core->adev = adev;
	init_completion(&core->reply);
	spin_lock_init(&core->rx_lock);
	INIT_DELAYED_WORK(&core->diagnostic, q6core_diagnostic);

	mutex_lock(&q6core_lock);
	if (g_core)
		rc = -EBUSY;
	else {
		dev_set_drvdata(&adev->dev, core);
		g_core = core;
		core->diagnostic_start = jiffies;
		schedule_delayed_work(&core->diagnostic, 0);
	}
	mutex_unlock(&q6core_lock);
	return rc;
}

static int q6core_exit(struct apr_device *adev)
{
	struct q6core *core = dev_get_drvdata(&adev->dev);

	mutex_lock(&q6core_lock);
	g_core = NULL;
	mutex_unlock(&q6core_lock);
	cancel_delayed_work_sync(&core->diagnostic);
	return 0;
}

static const struct of_device_id q6core_device_id[] = {
	{ .compatible = "qcom,q6core" },
	{},
};
MODULE_DEVICE_TABLE(of, q6core_device_id);

static struct apr_driver qcom_q6core_driver = {
	.probe = q6core_probe,
	.remove = q6core_exit,
	.callback = q6core_callback,
	.driver = {
		.name = "qcom-q6core",
		.of_match_table = q6core_device_id,
		.suppress_bind_attrs = true,
	},
};

module_apr_driver(qcom_q6core_driver);
MODULE_DESCRIPTION("Q6 CORE service for PEDM00 APR diagnostics");
MODULE_LICENSE("GPL v2");
