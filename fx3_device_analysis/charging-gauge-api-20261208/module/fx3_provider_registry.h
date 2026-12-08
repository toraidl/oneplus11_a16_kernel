/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Find X3 Phase 4.1 charging provider registry public API.
 *
 * This is a lifecycle registry only.  The provider ID names reserve typed
 * slots for later providers; they do not probe, bind, describe, or power any
 * hardware and do not imply that a provider exists.
 */
#ifndef FX3_PROVIDER_REGISTRY_H
#define FX3_PROVIDER_REGISTRY_H

#include <linux/module.h>
#include <linux/types.h>

enum fx3_provider_id {
	FX3_PROVIDER_ID_SMB5 = 0,
	FX3_PROVIDER_ID_MP2650,
	FX3_PROVIDER_ID_GAUGE,
	FX3_PROVIDER_ID_USBPD,
	FX3_PROVIDER_ID_BOARD,
	FX3_PROVIDER_ID_USBTEMP,
	FX3_PROVIDER_ID_BOOT,
	FX3_PROVIDER_ID_VOOC,
	FX3_PROVIDER_ID_COUNT
};

typedef int (*fx3_provider_check_ready_fn)(void *context);

struct fx3_provider_desc {
	enum fx3_provider_id id;
	fx3_provider_check_ready_fn check_ready;
	void *context;
	struct module *owner;
};

struct fx3_provider_token;
struct fx3_provider_lease;

/**
 * fx3_provider_register - copy a provider descriptor into an inactive slot
 * @desc: descriptor to copy; owner is NULL for a built-in provider
 * @token_out: opaque producer token, written only on success
 *
 * The producer owns the returned token and must serialize its probe/remove
 * lifecycle with fx3_provider_unregister().  Registration alone neither
 * publishes readiness nor invokes the callback.  One producer owns each ID.
 * The registry keeps only the copied callback/context/owner fields and does
 * not take a permanent module reference at registration.
 *
 * Context: sleepable.  Return: 0 on success, -EINVAL for a missing descriptor,
 * output, or callback, -ERANGE for an out-of-range ID, -EEXIST when the ID is
 * registered or draining, or -ENOMEM for allocation failure.
 */
int fx3_provider_register(const struct fx3_provider_desc *desc,
			  struct fx3_provider_token **token_out);

/**
 * fx3_provider_publish - make a registered provider acquirable
 * @token: live producer token from fx3_provider_register()
 *
 * Publication is one-way and idempotent while the token remains registered.
 * It means initialization completed enough for consumers to acquire a lease;
 * it is not a cached readiness result.  Consumers must still use
 * fx3_provider_check_ready() and handle its errno.
 *
 * Context: sleepable.  Return: 0 on success, -EINVAL for an invalid token, or
 * -ESHUTDOWN if unregistration has started.  Using a token after unregister
 * returns is a producer use-after-free bug.
 */
int fx3_provider_publish(struct fx3_provider_token *token);

/**
 * fx3_provider_acquire - acquire a lease on a published provider ID
 * @id: typed provider ID
 * @lease_out: opaque consumer lease, written only on success
 *
 * Selection, module pinning, and entry referencing are atomic under the
 * registry mutex.  A non-NULL owner module is pinned with try_module_get()
 * for this lease only; a NULL owner denotes a built-in provider and needs no
 * pin.  The registry mutex is dropped before the readiness callback is
 * invoked for acquisition, so no callback runs under that mutex.  A nonzero
 * callback result is propagated unchanged and the temporary lease is fully
 * released before the failed acquire returns.  A successful lease is callable
 * even if a later readiness check begins to fail; the consumer must propagate
 * that check errno and release the lease.
 *
 * Context: sleepable.  Return: 0 on success, -EINVAL for a missing output,
 * -ERANGE for an out-of-range ID, -ENODEV when no provider occupies the ID,
 * -EAGAIN when the provider is unpublished or its owner cannot be pinned,
 * -ESHUTDOWN while unregistration is draining, -ENOMEM for allocation
 * failure, or the exact nonzero readiness callback result.  A failed call
 * never publishes a callable lease.
 */
int fx3_provider_acquire(enum fx3_provider_id id,
			 struct fx3_provider_lease **lease_out);

/**
 * fx3_provider_check_ready - invoke the provider readiness callback
 * @lease: live consumer lease from fx3_provider_acquire()
 *
 * The callback runs outside the registry mutex under the lease's entry
 * reference and owner-module pin.  Callback invocation is serialized per
 * provider entry with a sleepable mutex; the registry mutex is never held.
 * The callback return value is propagated unchanged.  The callback context
 * remains owned by the producer.
 *
 * Context: sleepable.  The consumer must not use the lease concurrently with
 * or after releasing it.  The callback must not unregister its own token,
 * release the invoking lease, recursively re-enter readiness checking for the
 * same entry, or block waiting for registry teardown; doing so can deadlock
 * the documented drain protocol.  Return: the callback value, or -EINVAL for
 * a NULL lease.
 */
int fx3_provider_check_ready(struct fx3_provider_lease *lease);

/**
 * fx3_provider_release - release one consumer lease
 * @lease: lease to release; NULL is accepted as a no-op
 *
 * The consumer releases each successful lease exactly once.  Release captures
 * stable local copies, drops the per-lease module pin and lease storage, then
 * drops the entry reference.  The drain completion is signaled only after
 * those release steps.  The lease is invalid when this function returns, and
 * no callback may be invoked through it afterwards.
 *
 * Context: sleepable.
 */
void fx3_provider_release(struct fx3_provider_lease *lease);

/**
 * fx3_provider_unregister - hide, drain, and free a provider registration
 * @token: live producer token from fx3_provider_register()
 *
 * The entry is atomically hidden from new acquisitions and the ID remains
 * unavailable while active leases drain.  The wait is performed outside the
 * registry mutex.  After this function returns the producer token is invalid,
 * the entry is freed, the ID may be registered again, and the producer may
 * free its callback context.  The producer must serialize probe/remove and
 * must not call this function from its own readiness callback.
 *
 * Context: sleepable.  Return: 0 on success, -EINVAL for an invalid token, or
 * -EALREADY if a concurrent unregistration is already draining.  Concurrent
 * unregistration is outside the normal producer serialization contract.
 */
int fx3_provider_unregister(struct fx3_provider_token *token);

#endif /* FX3_PROVIDER_REGISTRY_H */
