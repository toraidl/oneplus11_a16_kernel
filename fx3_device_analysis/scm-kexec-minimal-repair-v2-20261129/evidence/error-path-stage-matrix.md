# v2 probe/remove error-path stage matrix

Evidence source: `evidence/patched-lifecycle-lines.txt`.  “公开源” means a
callback or global state reachable outside the probe thread.  All teardowns
use the same `qcom_scm_teardown()` ordering; flags make partially initialized
stages no-ops.  devres-owned memory is still released by the driver core only
after probe failure/remove returns, but IRQ devres is explicitly destroyed by
`devm_free_irq()` so there is no later double-free/mismatch.

| stage / failure edge | externally visible state at failure | required teardown order | result |
|---|---|---|---|
| `devm_kzalloc` fails | none | immediate `-ENOMEM`; no drvdata/IDR/work | safe trivially |
| parameter conflict or diagnostic mode on non-exact-generic node | drvdata+initialized IDR/work only; no IRQ/publication | close lifecycle; WAITQ teardown; drain; cancel initialized work; clear drvdata; destroy IDR | no live IRQ/work can remain |
| v1.1 `platform_get_irq` fails | no IRQ requested; no publication | same common teardown; `irq_requested=false` makes free no-op | safe |
| v1.1 `devm_request_threaded_irq` fails | IRQ not acquired; no publication | same common teardown; no devm IRQ devres left behind | safe |
| failure in dload address/query, clock lookup/rate, or DMA mask after IRQ success | IRQ may be live and may already have scheduled work; no reset/notifier/global publication | close lifecycle; wake/reject WAITQ; drain normal calls; `devm_free_irq()`; `cancel_work_sync()`; then drvdata clear + IDR destroy | closes v1 UAF window |
| `register_restart_handler` failure | reset controller and `__scm` not yet published; IRQ possibly live | common teardown; no restart flag set; explicit IRQ/work stop before IDR | safe |
| `register_reboot_notifier` failure | restart may be registered; reset/`__scm` still unpublished | unregister restart atomically; then WAITQ/reset/lifecycle drain; IRQ/work stop; IDR destroy | safe |
| `reset_controller_register` failure | reset not published (`reset_registered=false`); notifiers may exist | unregister notifiers; no reset unregister; rest of common teardown | safe |
| probe success, normal remove | global, restart/reboot notifier, reset controller, IRQ/work may all be live | revoke `__scm`; close normal-SMC gate; unregister reboot/restart; unregister reset; wake/reject WAITQ; drain reset callbacks; drain normal SCM; free IRQ; cancel work; clear drvdata; destroy IDR | deterministic controlled lifecycle |
| `qtee_shmbridge_driver_init()` returns registration error after qcom driver registration | qcom driver/platform device may be fully probed | `qcom_scm_init()` unregisters qcom platform driver, which uses normal remove above | covered by normal remove |
| qtee device probe hard-fails after its driver registration | qtee probe internal error paths free pool/DMA/pages on hard failure; qcom remains registered because platform driver registration itself succeeded | not a qcom probe failure; no claim that qtee internal policy is redesigned | documented boundary, not expanded |

## Lock/deadlock ordering proof obligations

- Callback acquisition order is reset-read rwsem -> normal-SCM lifecycle-read
  rwsem -> SCM mutex/WAITQ.  Teardown uses the same order: reset-write drain
  before lifecycle-write drain.
- WAITQ teardown is before both drains, so a callback sleeping in
  `wait_for_completion()` is awakened and returns `-ENODEV` instead of being
  awaited forever.
- `idr_lock` is held only to set/read `waitq.teardown` and lookup/allocate IDR
  entries.  It is not held while completing all entries, waiting for rwsems,
  freeing IRQ, or cancelling work.
- `devm_free_irq()` precedes `cancel_work_sync()`.  `free_irq()` waits for
  executing IRQ handlers; cancelling work after that covers work already
  queued before the source was stopped.
- Residual firmware non-return inside the SMC itself remains a pre-existing
  firmware hang risk, not a newly introduced lock cycle.  The controlled
  diagnostic path avoids the known pre-probe dload availability WAITQ.
