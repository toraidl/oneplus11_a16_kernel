#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include <linux/module.h>

#include "fx3_charging_facade_internal.h"
#include "host_kernel_shim.h"

static unsigned int checks;
static unsigned int failures;

static void expect_int(int expected, int actual, const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %d\n", name, actual);
	} else {
		printf("FAIL %s: expected %d got %d\n", name, expected, actual);
		failures++;
	}
}

static void expect_uint(unsigned int expected, unsigned int actual,
			const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %u\n", name, actual);
	} else {
		printf("FAIL %s: expected %u got %u\n", name, expected, actual);
		failures++;
	}
}

static void expect_u64(unsigned long long expected, unsigned long long actual,
		       const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %llu\n", name, actual);
	} else {
		printf("FAIL %s: expected %llu got %llu\n", name, expected, actual);
		failures++;
	}
}

static void expect_bool(bool expected, bool actual, const char *name)
{
	checks++;
	if (actual == expected) {
		printf("PASS %s: got %s\n", name, actual ? "true" : "false");
	} else {
		printf("FAIL %s: expected %s got %s\n", name,
		       expected ? "true" : "false", actual ? "true" : "false");
		failures++;
	}
}

static int dummy_auth(void *context, struct fx3_gauge_auth_readiness *out)
{
	(void)context;
	(void)out;
	return 0;
}

static const struct fx3_gauge_input_ops dummy_ops = {
	.get_auth_readiness = dummy_auth,
};

static void test_absent_and_deferred(void)
{
	struct fx3_gauge_api_binding *binding;
	struct fx3_provider_lease *lease;
	struct fx3_gauge_auth_readiness auth;
	int ret;

	puts("TEST absent/deferred-readiness");
	binding = (struct fx3_gauge_api_binding *)0x1;
	ret = fx3_gauge_api_bind(FX3_PROVIDER_ID_BOARD, &dummy_ops, NULL, &binding);
	expect_int(-ENODEV, ret, "initial bind has no BOARD provider");
	expect_bool(true, binding == (struct fx3_gauge_api_binding *)0x1,
		    "failed initial bind leaves binding untouched");

	auth.state = FX3_GAUGE_AUTH_AUTHENTICATED;
	auth.provider_ready = true;
	auth.sample_mono_ms = 1;
	ret = fx3_charging_facade_provision_auth_readiness(&auth);
	expect_int(-ENODEV, ret, "provision before core init is unavailable");

	ret = fx3_charging_facade_init();
	expect_int(0, ret, "facade core init/register/publish");
	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(-EAGAIN, ret, "published inactive facade defers acquire");
	expect_bool(true, lease == (struct fx3_provider_lease *)0x1,
		    "deferred acquire leaves lease untouched");

	ret = fx3_charging_facade_gauge_link_init();
	expect_int(0, ret, "gauge-link activation and typed bind");
	expect_uint(1, host_module_refs(&fx3host_this_module),
		    "typed binding lease pins facade owner once");
	expect_bool(false, host_module_would_unload(&fx3host_this_module),
		    "active typed binding lease blocks owner unload");
	ret = fx3_charging_facade_activate();
	expect_int(-EALREADY, ret, "duplicate activation rejected");
}

static void test_unavailable_facts(void)
{
	struct fx3_gauge_auth_readiness auth;
	struct fx3_gauge_platform_state platform;
	struct fx3_gauge_charge_state charge;
	struct fx3_fastchg_state fastchg;
	struct fx3_gauge_pack_telemetry telemetry;
	int ret;

	puts("TEST unavailable-facts");
	memset(&auth, 0xa5, sizeof(auth));
	ret = fx3_charging_facade_query_auth_readiness(&auth);
	expect_int(-ENODATA, ret, "unprovisioned auth is ENODATA");
	expect_bool(true, auth.state != FX3_GAUGE_AUTH_UNKNOWN || auth.sample_mono_ms != 0,
		    "failed auth query leaves caller storage alone");
	memset(&platform, 0xa5, sizeof(platform));
	ret = fx3_charging_facade_query_platform_state(&platform);
	expect_int(-ENODATA, ret, "unprovisioned platform is ENODATA");
	memset(&charge, 0xa5, sizeof(charge));
	ret = fx3_charging_facade_query_charge_state(&charge);
	expect_int(-ENODATA, ret, "unprovisioned charge state is ENODATA");
	memset(&fastchg, 0xa5, sizeof(fastchg));
	ret = fx3_charging_facade_query_fastcharge_state(&fastchg);
	expect_int(-ENODATA, ret, "unprovisioned fastcharge state is ENODATA");
	memset(&telemetry, 0xa5, sizeof(telemetry));
	ret = fx3_charging_facade_get_telemetry(&telemetry);
	expect_int(-ENODATA, ret, "unprovisioned facade telemetry is ENODATA");

	expect_int(0, fx3g_legacy_design_capacity_mah(),
		   "legacy design capacity has no fabricated constant");
	expect_int(0, fx3g_legacy_ui_soc_percent(),
		   "legacy UI SOC has no fabricated constant");
	expect_int(0, fx3g_legacy_charging_temp_decidegc(),
		   "legacy charging temperature has no fabricated constant");
	expect_bool(false, fx3g_legacy_fastchg_started(),
		    "legacy fastcharge-started has no fabricated session");
	expect_bool(true, fx3g_legacy_bus_reading_allowed(),
		    "provider-absent bus gate keeps documented compatibility default");
	memset(&telemetry, 0, sizeof(telemetry));
	ret = fx3_gauge_api_get_telemetry(&telemetry);
	expect_int(-ENODATA, ret, "gauge-owned hardware telemetry remains ENODATA");
}

static void test_provisioned_facts(void)
{
	struct fx3_gauge_auth_readiness auth = {
		.state = FX3_GAUGE_AUTH_UNAUTHENTICATED,
		.provider_ready = true,
		.sample_mono_ms = 1000,
	};
	struct fx3_gauge_platform_state platform = {
		.valid = true,
		.high_temp_aging = false,
		.ptcrb_mode = false,
		.rf_ftm_mode = false,
		.ship_mode = false,
		.sample_mono_ms = 1001,
	};
	struct fx3_gauge_charge_state charge = {
		.valid = true,
		.parallel_control = FX3_PARALLEL_CONTROL_MOS,
		.design_capacity_mah = 4500,
		.ui_soc_percent = 57,
		.charging_temp_decidegc = 251,
		.bcc_curr_done_status = 3,
		.sample_mono_ms = 1002,
	};
	struct fx3_fastchg_state fastchg = {
		.valid = true,
		.bus_reading_allowed = false,
		.vooc_by_normal_path = false,
		.active_protocol = FX3_FASTCHG_PROTOCOL_VOOC,
		.reported_type = FX3_FASTCHG_PROTOCOL_VOOC,
		.sample_mono_ms = 1003,
	};
	struct fx3_gauge_pack_telemetry telemetry;
	struct fx3_gauge_auth_readiness auth_out;
	struct fx3_gauge_platform_state platform_out;
	struct fx3_gauge_charge_state charge_out;
	struct fx3_fastchg_state fastchg_out;
	struct fx3_gauge_pack_telemetry telemetry_out;
	struct fx3_gauge_auth_readiness stale;
	struct fx3_gauge_charge_state invalid;
	int ret;

	puts("TEST provisioned-typed-facts");
	fastchg.vooc.present = true;
	fastchg.vooc.started = true;
	fastchg.vooc.in_progress = true;
	fastchg.vooc.dummy_started = false;
	fastchg.vooc.bcc_temp_range_valid = true;
	fastchg.vooc.bcc_max_current_ma = 3000;
	fastchg.vooc.bcc_min_current_ma = 500;
	fastchg.vooc.bcc_exit_current_ma = 100;

	memset(&telemetry, 0, sizeof(telemetry));
	telemetry.valid_mask = FX3_GAUGE_TELEM_VALID_PACK |
		FX3_GAUGE_TELEM_VALID_CELL1 | FX3_GAUGE_TELEM_VALID_CELL2 |
		FX3_GAUGE_TELEM_VALID_SOC | FX3_GAUGE_TELEM_VALID_CAPACITY;
	telemetry.pack.valid = true;
	telemetry.pack.voltage_uv = 8700000;
	telemetry.pack.current_ua_positive_into_cell = -125000;
	telemetry.pack.temperature_decidegc = 250;
	telemetry.pack.sample_mono_ms = 1004;
	telemetry.cell1.valid = true;
	telemetry.cell1.voltage_uv = 4350000;
	telemetry.cell1.current_ua_positive_into_cell = -125000;
	telemetry.cell1.temperature_decidegc = 250;
	telemetry.cell1.sample_mono_ms = 1004;
	telemetry.cell2.valid = true;
	telemetry.cell2.voltage_uv = 4351000;
	telemetry.cell2.current_ua_positive_into_cell = -125000;
	telemetry.cell2.temperature_decidegc = 251;
	telemetry.cell2.sample_mono_ms = 1004;
	telemetry.soc_percent = 57;
	telemetry.remaining_capacity_mah = 2565;
	telemetry.full_charge_capacity_mah = 4500;
	telemetry.design_capacity_mah = 4500;
	telemetry.sample_mono_ms = 1004;

	ret = fx3_charging_facade_provision_auth_readiness(NULL);
	expect_int(-EINVAL, ret, "NULL auth sample rejected");
	stale = auth;
	stale.sample_mono_ms = 0;
	ret = fx3_charging_facade_provision_auth_readiness(&stale);
	expect_int(-EINVAL, ret, "zero auth timestamp rejected");
	ret = fx3_charging_facade_provision_auth_readiness(&auth);
	expect_int(0, ret, "provision auth fixture");
	stale = auth;
	stale.sample_mono_ms = 999;
	ret = fx3_charging_facade_provision_auth_readiness(&stale);
	expect_int(-ESTALE, ret, "older auth sample rejected as stale");

	ret = fx3_charging_facade_provision_platform_state(&platform);
	expect_int(0, ret, "provision platform fixture");
	ret = fx3_charging_facade_provision_charge_state(&charge);
	expect_int(0, ret, "provision charge fixture");
	invalid = charge;
	invalid.ui_soc_percent = 101;
	invalid.sample_mono_ms = 1003;
	ret = fx3_charging_facade_provision_charge_state(&invalid);
	expect_int(-EINVAL, ret, "SOC above 100 rejected");
	ret = fx3_charging_facade_provision_fastcharge_state(&fastchg);
	expect_int(0, ret, "provision fastcharge fixture");
	ret = fx3_charging_facade_provision_telemetry(&telemetry);
	expect_int(0, ret, "provision telemetry fixture");

	memset(&auth_out, 0, sizeof(auth_out));
	ret = fx3_charging_facade_query_auth_readiness(&auth_out);
	expect_int(0, ret, "query provisioned auth");
	expect_int(FX3_GAUGE_AUTH_UNAUTHENTICATED, auth_out.state,
		   "auth state copied without collapse");
	expect_u64(1000, auth_out.sample_mono_ms,
		   "auth freshness is source timestamp");
	memset(&platform_out, 0, sizeof(platform_out));
	ret = fx3_charging_facade_query_platform_state(&platform_out);
	expect_int(0, ret, "query provisioned platform");
	expect_bool(false, platform_out.rf_ftm_mode, "platform RF/FTM copied");
	memset(&charge_out, 0, sizeof(charge_out));
	ret = fx3_charging_facade_query_charge_state(&charge_out);
	expect_int(0, ret, "query provisioned charge");
	expect_uint(4500, charge_out.design_capacity_mah,
		    "design capacity copied in mAh");
	expect_uint(57, charge_out.ui_soc_percent, "UI SOC copied in percent");
	expect_int(251, charge_out.charging_temp_decidegc,
		   "charging temperature copied in deci-degC");
	memset(&fastchg_out, 0, sizeof(fastchg_out));
	ret = fx3_charging_facade_query_fastcharge_state(&fastchg_out);
	expect_int(0, ret, "query provisioned fastcharge");
	expect_bool(true, fastchg_out.vooc.present && fastchg_out.vooc.started,
		    "VOOC fixture state copied");
	expect_int(3000, fastchg_out.vooc.bcc_max_current_ma,
		   "VOOC BCC max copied in mA");
	memset(&telemetry_out, 0, sizeof(telemetry_out));
	ret = fx3_charging_facade_get_telemetry(&telemetry_out);
	expect_int(0, ret, "query provisioned facade telemetry");
	expect_int(8700000, telemetry_out.pack.voltage_uv,
		   "pack voltage copied in uV");
	expect_int(-125000, telemetry_out.pack.current_ua_positive_into_cell,
		   "signed positive-into-pack current copied in uA");
	expect_u64(1004, telemetry_out.sample_mono_ms,
		   "telemetry freshness is source timestamp");

	expect_bool(true, fx3g_legacy_parallel_mos_unauthenticated(),
		    "gauge legacy path sees parallel MOS unauthenticated fixture");
	expect_int(4500, fx3g_legacy_design_capacity_mah(),
		   "gauge legacy path sees provisioned design capacity");
	expect_int(57, fx3g_legacy_ui_soc_percent(),
		   "gauge legacy path sees provisioned UI SOC");
	expect_int(251, fx3g_legacy_charging_temp_decidegc(),
		   "gauge legacy path sees provisioned charging temperature");
	expect_int(3, fx3g_legacy_bcc_curr_done_status(),
		   "gauge legacy path sees provisioned BCC status");
	expect_bool(true, fx3g_legacy_fastchg_started(),
		    "gauge legacy path sees VOOC started fixture");
	expect_bool(true, fx3g_legacy_fastchg_ing(),
		    "gauge legacy path sees VOOC in-progress fixture");
	expect_bool(true, fx3g_legacy_fastchg_type_is_vooc(),
		    "gauge legacy path sees VOOC reported type");
	expect_bool(false, fx3g_legacy_pps_charging(),
		    "gauge legacy path does not invent PPS");
	expect_bool(false, fx3g_legacy_ufcs_charging(),
		    "gauge legacy path does not invent UFCS");
	expect_bool(false, fx3g_legacy_voocphy_charging(),
		    "gauge legacy path does not invent VOOCPHY");
	expect_bool(false, fx3g_legacy_bus_reading_allowed(),
		    "observed fastcharge bus gate overrides provider-absent default");
	memset(&telemetry_out, 0, sizeof(telemetry_out));
	ret = fx3_gauge_api_get_telemetry(&telemetry_out);
	expect_int(-ENODATA, ret, "facade fixture does not become gauge-owned telemetry");

	ret = fx3_charging_facade_clear_facts(FX3_FACADE_FACT_CHARGE);
	expect_int(0, ret, "clear charge fact group");
	ret = fx3_charging_facade_query_charge_state(&charge_out);
	expect_int(-ENODATA, ret, "cleared charge fact returns ENODATA");
	ret = fx3_charging_facade_query_auth_readiness(&auth_out);
	expect_int(0, ret, "clearing one fact leaves auth intact");
	charge.sample_mono_ms = 1102;
	ret = fx3_charging_facade_provision_charge_state(&charge);
	expect_int(0, ret, "reprovision charge after invalidation");
	ret = fx3_charging_facade_clear_facts(FX3_FACADE_FACT_CHARGE);
	expect_int(0, ret, "clear charge fact again");
	charge.sample_mono_ms = 1101;
	ret = fx3_charging_facade_provision_charge_state(&charge);
	expect_int(-ESTALE, ret, "invalidation does not resurrect an older charge sample");
	charge.sample_mono_ms = 1103;
	ret = fx3_charging_facade_provision_charge_state(&charge);
	expect_int(0, ret, "fresh charge sample accepted after invalidation");
}

static void test_tracking(void)
{
	struct fx3_facade_track_stats stats;
	struct fx3_gauge_track_event event;
	char text[64];
	char long_text[1500];
	u64 received;
	int ret;
	int i;

	puts("TEST bounded-tracking");
	for (i = 1; i <= 20; i++) {
		snprintf(text, sizeof(text), "event-%02d", i);
		ret = fx3g_legacy_track_submit(0x10, i, text);
		expect_int(0, ret, "track event accepted");
	}
	ret = fx3_charging_facade_track_stats(&stats);
	expect_int(0, ret, "track stats readable");
	expect_u64(20, stats.accepted, "twenty events accepted");
	expect_u64(4, stats.overwritten, "oldest four overwritten at capacity");
	expect_uint(FX3_FACADE_TRACK_CAPACITY, stats.capacity, "track capacity fixed");
	expect_uint(FX3_FACADE_TRACK_CAPACITY, stats.stored, "track ring bounded full");
	expect_u64(5, stats.oldest_sequence, "oldest retained sequence");
	expect_u64(20, stats.newest_sequence, "newest retained sequence");
	memset(&event, 0, sizeof(event));
	ret = fx3_charging_facade_read_track_event(20, &event, &received);
	expect_int(0, ret, "read newest track event");
	expect_bool(true, strcmp(event.crux_info, "event-20") == 0,
		    "newest event payload retained");
	expect_bool(true, received != 0, "track receive timestamp recorded");
	ret = fx3_charging_facade_read_track_event(4, &event, &received);
	expect_int(-ENODATA, ret, "overwritten event unavailable");

	memset(long_text, 'x', sizeof(long_text) - 1);
	long_text[sizeof(long_text) - 1] = '\0';
	ret = fx3g_legacy_track_submit(0x11, 21, long_text);
	expect_int(0, ret, "long track event accepted bounded");
	ret = fx3_charging_facade_read_track_event(21, &event, &received);
	expect_int(0, ret, "read long track event");
	expect_u64(FX3_GAUGE_TRACK_INFO_LEN - 1,
		   (unsigned long long)strlen(event.crux_info),
		   "long crux_info bounded to fixed event buffer");
	fx3g_legacy_report_seal_fault(FX3_GAUGE_SEAL_FAULT_SEAL);
	fx3g_legacy_report_seal_fault(FX3_GAUGE_SEAL_FAULT_UNSEAL);
	ret = fx3_charging_facade_track_stats(&stats);
	expect_int(0, ret, "track stats after seal reports");
	expect_u64(1, stats.seal_faults, "seal fault counted");
	expect_u64(1, stats.unseal_faults, "unseal fault counted");
}

static void *reader_thread(void *arg)
{
	int i;
	(void)arg;

	for (i = 0; i < 1500; i++) {
		fx3g_legacy_design_capacity_mah();
		fx3g_legacy_ui_soc_percent();
		fx3g_legacy_fastchg_started();
		fx3g_legacy_parallel_mos_unauthenticated();
	}
	return NULL;
}

static void *provision_thread(void *arg)
{
	struct fx3_gauge_charge_state charge;
	int i;
	(void)arg;

	memset(&charge, 0, sizeof(charge));
	charge.valid = true;
	charge.parallel_control = FX3_PARALLEL_CONTROL_MOS;
	charge.design_capacity_mah = 4500;
	charge.ui_soc_percent = 57;
	charge.charging_temp_decidegc = 251;
	for (i = 0; i < 600; i++) {
		charge.sample_mono_ms = 2000 + i;
		fx3_charging_facade_provision_charge_state(&charge);
	}
	return NULL;
}

static void test_concurrent_callbacks(void)
{
	pthread_t readers[3];
	pthread_t provisioner;
	int i;

	puts("TEST concurrent-callback/provision");
	pthread_create(&provisioner, NULL, provision_thread, NULL);
	for (i = 0; i < 3; i++)
		pthread_create(&readers[i], NULL, reader_thread, NULL);
	for (i = 0; i < 3; i++)
		pthread_join(readers[i], NULL);
	pthread_join(provisioner, NULL);
	checks++;
	puts("PASS concurrent gauge callbacks and provisioning completed");
}

static void *core_exit_thread(void *arg)
{
	(void)arg;
	fx3_charging_facade_exit();
	return NULL;
}

static void test_drain_and_reregistration(void)
{
	struct fx3_provider_lease *lease;
	struct fx3_provider_lease *denied;
	struct fx3_gauge_auth_readiness auth;
	struct fx3_facade_track_stats stats;
	pthread_t drainer;
	int ret;

	puts("TEST lease-drain/module-unload/re-registration");
	lease = NULL;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(0, ret, "acquire direct live facade lease");
	expect_int(0, fx3_provider_check_ready(lease), "direct lease readiness success");
	expect_uint(2, host_module_refs(&fx3host_this_module),
		    "typed binding plus direct lease each pin owner once");

	host_module_mark_going(&fx3host_this_module);
	denied = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &denied);
	expect_int(-EAGAIN, ret, "going owner cannot be pinned by new acquire");
	expect_bool(true, denied == (struct fx3_provider_lease *)0x1,
		    "going-owner acquire leaves lease untouched");
	host_module_revive(&fx3host_this_module);

	ret = pthread_create(&drainer, NULL, core_exit_thread, NULL);
	expect_int(0, ret, "start facade exit drain thread");
	ret = host_completion_wait_for_waiters(1, 2000);
	expect_int(0, ret, "unregister waits for live direct lease");
	denied = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &denied);
	expect_int(-ESHUTDOWN, ret, "drain rejects new acquire with ESHUTDOWN");
	fx3_provider_release(lease);
	pthread_join(drainer, NULL);
	expect_uint(0, host_module_refs(&fx3host_this_module),
		    "all owner pins dropped after unbind/release");
	expect_bool(true, host_module_would_unload(&fx3host_this_module),
		    "facade owner is unloadable after drain");
	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(-ENODEV, ret, "post-drain acquire is ENODEV");

	ret = fx3_charging_facade_init();
	expect_int(0, ret, "same ID re-registers after drain");
	ret = fx3_charging_facade_gauge_link_init();
	expect_int(0, ret, "facade reactivates after re-registration");
	memset(&auth, 0, sizeof(auth));
	ret = fx3_charging_facade_query_auth_readiness(&auth);
	expect_int(-ENODATA, ret, "re-registration starts with no retained facts");
	ret = fx3_charging_facade_track_stats(&stats);
	expect_int(0, ret, "track stats after re-registration");
	expect_u64(0, stats.accepted, "re-registration does not retain track events");

	fx3_charging_facade_gauge_link_exit();
	expect_uint(0, host_module_refs(&fx3host_this_module),
		    "gauge-link exit drops typed lease pin");
	expect_bool(true, host_module_would_unload(&fx3host_this_module),
		    "facade owner unloadable after ordered link exit");
	fx3_charging_facade_exit();
	lease = (struct fx3_provider_lease *)0x1;
	ret = fx3_provider_acquire(FX3_PROVIDER_ID_BOARD, &lease);
	expect_int(-ENODEV, ret, "final shutdown removes BOARD provider");
}

int main(void)
{
	alarm(20);
	host_module_init(&fx3host_this_module);

	test_absent_and_deferred();
	test_unavailable_facts();
	test_provisioned_facts();
	test_tracking();
	test_concurrent_callbacks();
	test_drain_and_reregistration();

	printf("HOST-FACADE-LIFECHECK %s %u/%u checks\n",
	       failures ? "FAIL" : "PASS", checks - failures, checks);
	return failures ? 1 : 0;
}
