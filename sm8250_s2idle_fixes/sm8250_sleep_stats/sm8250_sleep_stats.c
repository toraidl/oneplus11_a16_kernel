// SPDX-License-Identifier: GPL-2.0-only
/*
 * SM8250 (Kona) SoC & Subsystem RPMh Sleep Stats Observer (Linux 5.15)
 *
 * Reads AOSD / CXSD / DDR sleep stats from the 4.19-compatible
 * qcom,rpm-stats@c3f0004 DT node and per-subsystem sleep stats from SMEM,
 * exposing them under /sys/kernel/debug/sm8250_sleep_stats/stats.
 */

#include <linux/debugfs.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/seq_file.h>
#include <linux/soc/qcom/smem.h>
#include <clocksource/arm_arch_timer.h>

#define RPMH_STATS_NUM_RECORDS	3
#define ARCH_TIMER_FREQ_HZ	19200000ULL

struct sleep_stats {
	u32 stat_type;
	u32 count;
	u64 last_entered_at;
	u64 last_exited_at;
	u64 accumulated;
};

struct subsystem_entry {
	const char *name;
	u32 smem_item;
	u32 pid;
};

static const struct subsystem_entry sm8250_subsystems[] = {
	{ "apss",        631, QCOM_SMEM_HOST_ANY },
	{ "modem",       605, 1 },
	{ "adsp",        606, 2 },
	{ "adsp_island", 613, 2 },
	{ "cdsp",        607, 5 },
	{ "slpi",        608, 3 },
	{ "slpi_island", 613, 3 },
	{ "gpu",         609, 0 },
	{ "display",     610, 0 },
};

static void __iomem *soc_stats_reg;
static phys_addr_t soc_stats_phys;
static u32 soc_stats_num_records = RPMH_STATS_NUM_RECORDS;
static struct dentry *dbg_dir;

static u64 ticks_to_ms(u64 ticks)
{
	return div64_u64(ticks * 1000ULL, ARCH_TIMER_FREQ_HZ);
}

static void print_entry(struct seq_file *s, const char *name,
			const struct sleep_stats *st)
{
	u64 acc = st->accumulated;
	bool in_sleep = st->last_entered_at > st->last_exited_at;

	if (in_sleep) {
		u64 now = __arch_counter_get_cntvct();
		if (now > st->last_entered_at)
			acc += now - st->last_entered_at;
	}

	seq_printf(s, "%-12s count=%-8u acc_ms=%-10llu active_sleep=%d last_in=%llu last_out=%llu\n",
		   name, st->count, ticks_to_ms(acc), in_sleep ? 1 : 0,
		   st->last_entered_at, st->last_exited_at);
}

static int sm8250_sleep_stats_show(struct seq_file *s, void *unused)
{
	u32 i;

	seq_printf(s, "=== SOC SLEEP STATS (RPMh @ %pa) ===\n", &soc_stats_phys);
	if (soc_stats_reg) {
		for (i = 0; i < soc_stats_num_records; i++) {
			struct sleep_stats st;
			char tag[5];
			void __iomem *rec = soc_stats_reg +
					    i * sizeof(struct sleep_stats);

			memcpy_fromio(&st, rec, sizeof(st));
			tag[0] = st.stat_type & 0xff;
			tag[1] = (st.stat_type >> 8) & 0xff;
			tag[2] = (st.stat_type >> 16) & 0xff;
			tag[3] = (st.stat_type >> 24) & 0xff;
			tag[4] = '\0';
			if (tag[0] < 0x20 || tag[0] > 0x7e) {
				tag[0] = (st.stat_type >> 24) & 0xff;
				tag[1] = (st.stat_type >> 16) & 0xff;
				tag[2] = (st.stat_type >> 8) & 0xff;
				tag[3] = st.stat_type & 0xff;
			}
			print_entry(s, tag, &st);
		}
	} else {
		seq_puts(s, "(qcom,rpm-stats DT node not mapped)\n");
	}

	seq_puts(s, "\n=== SUBSYSTEM SLEEP STATS (SMEM) ===\n");
	for (i = 0; i < ARRAY_SIZE(sm8250_subsystems); i++) {
		const struct subsystem_entry *e = &sm8250_subsystems[i];
		struct sleep_stats *st;
		size_t sz = 0;

		st = qcom_smem_get(e->pid, e->smem_item, &sz);
		if (IS_ERR(st) || sz < sizeof(*st))
			continue;
		print_entry(s, e->name, st);
	}

	return 0;
}

DEFINE_SHOW_ATTRIBUTE(sm8250_sleep_stats);

static int __init sm8250_sleep_stats_init(void)
{
	struct device_node *np;
	struct resource res_base, res_off;

	np = of_find_compatible_node(NULL, NULL, "qcom,rpm-stats");
	if (!np)
		np = of_find_compatible_node(NULL, NULL, "qcom,rpmh-sleep-stats");
	if (np) {
		if (!of_address_to_resource(np, 0, &res_base) &&
		    !of_address_to_resource(np, 1, &res_off)) {
			void __iomem *off_io = ioremap(res_off.start, resource_size(&res_off));
			if (off_io) {
				u32 off_val = readl_relaxed(off_io);
				iounmap(off_io);
				soc_stats_phys = res_base.start | off_val;
				soc_stats_reg = ioremap(soc_stats_phys, resource_size(&res_base));
			}
			of_property_read_u32(np, "qcom,num-records",
					     &soc_stats_num_records);
			if (soc_stats_num_records == 0 || soc_stats_num_records > 8)
				soc_stats_num_records = RPMH_STATS_NUM_RECORDS;
		}
		of_node_put(np);
	}

	dbg_dir = debugfs_create_dir("sm8250_sleep_stats", NULL);
	if (!IS_ERR_OR_NULL(dbg_dir))
		debugfs_create_file("stats", 0444, dbg_dir, NULL,
				    &sm8250_sleep_stats_fops);

	pr_info("sm8250_sleep_stats: initialized (phys=%pa, records=%u)\n",
		&soc_stats_phys, soc_stats_num_records);
	return 0;
}

static void __exit sm8250_sleep_stats_exit(void)
{
	debugfs_remove_recursive(dbg_dir);
	if (soc_stats_reg)
		iounmap(soc_stats_reg);
}

module_init(sm8250_sleep_stats_init);
module_exit(sm8250_sleep_stats_exit);
MODULE_DESCRIPTION("SM8250 RPMh SoC & Subsystem Sleep Stats Observer");
MODULE_LICENSE("GPL v2");
