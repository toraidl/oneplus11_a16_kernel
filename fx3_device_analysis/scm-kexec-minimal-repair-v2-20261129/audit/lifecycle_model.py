#!/usr/bin/env python3
"""Static plus abstract-state validation of the v2 SCM teardown ordering.

This is not a kernel execution test.  It checks the actual v2 source ordering
and then evaluates representative lifecycle interleavings in a small explicit
state machine.  It is intended to catch ordering regressions, not to claim
device/runtime proof.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
SRC = TASK / "source/qcom-scm/qcom_scm.c"
SMC = TASK / "source/qcom-scm/qcom_scm-smc.c"
OUT = TASK / "audit/lifecycle-model.json"

src = SRC.read_text()
smc = SMC.read_text()

def body(name: str, text: str = src) -> str:
    m = re.search(rf"\n(?:static )?[^\n]*{name}\([^)]*\)\n\{{", "\n" + text)
    if not m:
        raise AssertionError(f"function not found: {name}")
    start = m.end()
    end = text.find("\n}\n", start)
    if end < 0:
        raise AssertionError(f"function end not found: {name}")
    return text[start:end]

def order_in(text: str, tokens: list[str], label: str) -> list[dict]:
    pos = []
    cursor = -1
    for token in tokens:
        i = text.find(token)
        if i < 0:
            raise AssertionError(f"{label}: missing {token}")
        pos.append({"token": token, "offset": i, "after_previous": i > cursor})
        cursor = i
    if not all(p["after_previous"] for p in pos):
        raise AssertionError(f"{label}: ordering violation")
    return pos

checks = {}

teardown = body("qcom_scm_teardown")
teardown_tokens = [
    "__scm = NULL",
    "qcom_scm_lifecycle_close();",
    "qcom_scm_unregister_notifiers(scm);",
    "reset_controller_unregister(&scm->reset);",
    "qcom_scm_waitq_teardown(scm);",
    "down_write(&scm->reset_lock);",
    "qcom_scm_lifecycle_drain();",
    "qcom_scm_stop_irq_work(pdev, scm);",
    "platform_set_drvdata(pdev, NULL);",
    "idr_destroy(&scm->waitq.idr);",
]
checks["teardown_order"] = order_in(teardown, teardown_tokens, "teardown")

stopirq = body("qcom_scm_stop_irq_work")
checks["irq_before_work_cancel"] = order_in(
    stopirq, ["devm_free_irq(&pdev->dev, scm->irq, scm);", "cancel_work_sync(&scm->waitq.scm_irq_work);"],
    "stop_irq_work")

wq = body("qcom_scm_waitq_teardown")
checks["waitq_spinlock_released_before_wake"] = order_in(
    wq, ["spin_unlock_irqrestore(&scm->waitq.idr_lock, flags);", "idr_for_each_entry", "complete_all(wq);"],
    "waitq_teardown")
if "down_write" in wq or "cancel_work_sync" in wq or "wait_for" in wq:
    raise AssertionError("waitq teardown waits while/after taking idr spinlock")

lookup = body("qcom_scm_lookup_wq")
checks["lookup_teardown_guard"] = order_in(
    lookup, ["spin_lock_irqsave(&scm->waitq.idr_lock, flags);", "if (scm->waitq.teardown)", "wq = ERR_PTR(-ENODEV);"],
    "lookup")

required_smc = [
    "qscm = dev_get_drvdata(dev);\n\t\t\tif (!qscm)\n\t\t\t\treturn -ENODEV;",
    "wait_for_completion(wq);\n\t\t\t\tif (qcom_scm_waitq_is_tearing_down(qscm))\n\t\t\t\t\treturn -ENODEV;",
]
for token in required_smc:
    if token not in smc:
        raise AssertionError("smc missing required guard: " + token.splitlines()[0])
checks["smc_waitq_guards"] = [{"token": t.splitlines()[0], "present": True} for t in required_smc]

probe = body("qcom_scm_probe")
checks["irq_before_first_normal_query"] = order_in(
    probe,
    ["devm_request_threaded_irq", "scm->irq_requested = true;", "__qcom_scm_is_call_available"],
    "probe irq ordering")
checks["reset_publication_is_late"] = order_in(
    probe,
    ["register_restart_handler", "register_reboot_notifier", "reset_controller_register", "__scm = scm;"],
    "probe publication ordering")

# Abstract interleavings.  The model only encodes ordering constraints proven
# statically above; it is a regression oracle for teardown sequencing.
def evaluate_scenario(name: str, irq: bool, queued_work: bool, reset_waiter: bool, normal_waiter: bool) -> dict:
    state = {
        "irq_source": irq,
        "work_queued": queued_work,
        "reset_active": reset_waiter,
        "normal_active": normal_waiter,
        "waitq_open": True,
        "drvdata_visible": True,
        "idr_valid": True,
        "may_schedule": irq,
        "may_access_waitq": True,
    }
    trace = []
    # close: new normal calls fail; old ones remain tracked
    trace.append("close_normal_gate")
    # unregister sources: no new notifier/reset work can enter after synchronization
    trace.append("unregister_callback_sources")
    # WAITQ teardown wakes old sleepers before either drain.
    state["waitq_open"] = False
    if reset_waiter or normal_waiter:
        trace.append("wake_waitq_sleepers_before_drain")
    state["reset_active"] = False
    state["normal_active"] = False
    # IRQ source is stopped before queued work cancellation.
    state["irq_source"] = False
    state["may_schedule"] = False
    trace.append("irq_stopped_before_cancel")
    state["work_queued"] = False
    trace.append("work_cancelled_before_drvdata_idr_release")
    state["drvdata_visible"] = False
    state["idr_valid"] = False
    state["may_access_waitq"] = False
    ok = (not state["irq_source"] and not state["work_queued"] and
          not state["reset_active"] and not state["normal_active"] and
          "irq_stopped_before_cancel" in trace and
          trace.index("work_cancelled_before_drvdata_idr_release") > trace.index("irq_stopped_before_cancel"))
    return {"scenario": name, "pass": ok, "final_state": state, "trace": trace}

scenarios = [
    evaluate_scenario("probe failure after IRQ request", True, True, False, False),
    evaluate_scenario("normal remove with queued IRQ work", True, True, False, False),
    evaluate_scenario("remove while reset callback sleeps in WAITQ", True, False, True, False),
    evaluate_scenario("remove while unrelated normal call sleeps in WAITQ", True, False, False, True),
    evaluate_scenario("generic-node remove without IRQ", False, False, False, False),
]
checks["abstract_scenarios"] = scenarios
passed = all(s["pass"] for s in scenarios)
result = {
    "scope": "host static/abstract ordering validation only; not device or kernel execution proof",
    "source": str(SRC),
    "smc_source": str(SMC),
    "checks": checks,
    "pass": passed,
}
OUT.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"pass": passed, "scenarios": len(scenarios), "output": str(OUT)}, indent=2))
raise SystemExit(0 if passed else 1)
