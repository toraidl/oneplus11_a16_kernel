// SPDX-License-Identifier: GPL-2.0-only
/*
 * Minimal MMNOC TBU GDSC vote holder.
 *
 * This module deliberately uses only the regulator consumer API.  It does
 * not touch MMIO, device trees, clocks, interconnects, or any other driver.
 */
#include <linux/err.h>
#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/regulator/consumer.h>

struct tbu_gdsc_vote {
	const char *label;
	const char *regulator_name;
	struct regulator *regulator;
	int get_error;
	int enable_error;
	int state;
	bool held;
	char report[32];
};

static struct tbu_gdsc_vote tbu_votes[] = {
	{
		.label = "hf0",
		.regulator_name = "hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc",
		.state = -ENODATA,
	},
	{
		.label = "hf1",
		.regulator_name = "hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc",
		.state = -ENODATA,
	},
	{
		.label = "sf0",
		.regulator_name = "hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc",
		.state = -ENODATA,
	},
	{
		.label = "sf1",
		.regulator_name = "hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc",
		.state = -ENODATA,
	},
};

static void tbu_format_report(struct tbu_gdsc_vote *vote)
{
	if (vote->get_error) {
		scnprintf(vote->report, sizeof(vote->report), "get_err=%d",
			  vote->get_error);
	} else if (vote->enable_error) {
		scnprintf(vote->report, sizeof(vote->report), "enable_err=%d",
			  vote->enable_error);
	} else if (vote->state < 0) {
		scnprintf(vote->report, sizeof(vote->report), "state_err=%d",
			  vote->state);
	} else {
		scnprintf(vote->report, sizeof(vote->report), "%s",
			  vote->state ? "enabled" : "disabled");
	}
}

static int __init tbu_gdsc_vote_init(void)
{
	const char *result;
	int enabled = 0;
	size_t i;
	int ret;

	for (i = 0; i < ARRAY_SIZE(tbu_votes); i++) {
		struct tbu_gdsc_vote *vote = &tbu_votes[i];

		vote->regulator = regulator_get(NULL, vote->regulator_name);
		if (IS_ERR(vote->regulator)) {
			vote->get_error = PTR_ERR(vote->regulator);
			vote->regulator = NULL;
			continue;
		}

		ret = regulator_enable(vote->regulator);
		if (ret) {
			vote->enable_error = ret;
			regulator_put(vote->regulator);
			vote->regulator = NULL;
			continue;
		}

		vote->held = true;
		enabled++;
		vote->state = regulator_is_enabled(vote->regulator);
	}

	for (i = 0; i < ARRAY_SIZE(tbu_votes); i++)
		tbu_format_report(&tbu_votes[i]);

	if (enabled == ARRAY_SIZE(tbu_votes))
		result = "ok";
	else if (enabled)
		result = "partial";
	else
		result = "none";

	pr_info("TBU-GDSC-VOTE result=%s hf0=%s hf1=%s sf0=%s sf1=%s\n",
		result, tbu_votes[0].report, tbu_votes[1].report,
		tbu_votes[2].report, tbu_votes[3].report);

	/* A completely ineffective module must not look like a successful vote. */
	if (!enabled)
		return -ENODEV;

	return 0;
}

static void __exit tbu_gdsc_vote_exit(void)
{
	int disable_errors = 0;
	int released = 0;
	int i;
	int ret;

	for (i = (int)ARRAY_SIZE(tbu_votes) - 1; i >= 0; i--) {
		struct tbu_gdsc_vote *vote = &tbu_votes[i];

		if (!vote->held)
			continue;

		ret = regulator_disable(vote->regulator);
		if (ret) {
			pr_err("TBU-GDSC-VOTE %s disable_err=%d\n",
			       vote->label, ret);
			disable_errors++;
		}
		regulator_put(vote->regulator);
		vote->regulator = NULL;
		vote->held = false;
		released++;
	}

	pr_info("TBU-GDSC-VOTE exit released=%d disable_errors=%d\n",
		released, disable_errors);
}

module_init(tbu_gdsc_vote_init);
module_exit(tbu_gdsc_vote_exit);

MODULE_DESCRIPTION("Minimal MMNOC TBU GDSC regulator vote holder");
MODULE_LICENSE("GPL");
