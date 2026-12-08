// SPDX-License-Identifier: GPL-2.0
/*
 * Find X3 Phase 4.1 charging provider lifecycle registry.
 *
 * This module deliberately contains no hardware binding, platform data,
 * power_supply integration, device table, firmware operation, or charging
 * policy.  It only serializes provider registration and lease lifetime.
 */
#include <linux/completion.h>
#include <linux/errno.h>
#include <linux/export.h>
#include <linux/limits.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/slab.h>
#include <linux/types.h>

#include "fx3_provider_registry.h"

struct fx3_provider_entry {
	enum fx3_provider_id id;
	fx3_provider_check_ready_fn check_ready;
	void *context;
	struct module *owner;
	struct mutex check_lock;
	struct completion drain_done;
	unsigned int active_leases;
	bool published;
	bool draining;
};

struct fx3_provider_lease {
	struct fx3_provider_entry *entry;
	struct module *owner;
};

static DEFINE_MUTEX(fx3_registry_lock);
static struct fx3_provider_entry *fx3_registry[FX3_PROVIDER_ID_COUNT];

static bool fx3_provider_id_valid(enum fx3_provider_id id)
{
	return id >= 0 && id < FX3_PROVIDER_ID_COUNT;
}

static struct fx3_provider_entry *fx3_token_entry(
	struct fx3_provider_token *token)
{
	return (struct fx3_provider_entry *)token;
}

static bool fx3_entry_registered_locked(struct fx3_provider_entry *entry)
{
	return fx3_provider_id_valid(entry->id) &&
	       fx3_registry[entry->id] == entry;
}

int fx3_provider_register(const struct fx3_provider_desc *desc,
			  struct fx3_provider_token **token_out)
{
	struct fx3_provider_entry *entry;
	int ret;

	if (!desc || !token_out || !desc->check_ready)
		return -EINVAL;
	if (!fx3_provider_id_valid(desc->id))
		return -ERANGE;

	entry = kzalloc(sizeof(*entry), GFP_KERNEL);
	if (!entry)
		return -ENOMEM;

	entry->id = desc->id;
	entry->check_ready = desc->check_ready;
	entry->context = desc->context;
	entry->owner = desc->owner;
	mutex_init(&entry->check_lock);
	init_completion(&entry->drain_done);

	mutex_lock(&fx3_registry_lock);
	if (fx3_registry[entry->id]) {
		ret = -EEXIST;
	} else {
		fx3_registry[entry->id] = entry;
		*token_out = (struct fx3_provider_token *)entry;
		ret = 0;
	}
	mutex_unlock(&fx3_registry_lock);

	if (ret)
		kfree(entry);

	return ret;
}
EXPORT_SYMBOL_GPL(fx3_provider_register);

int fx3_provider_publish(struct fx3_provider_token *token)
{
	struct fx3_provider_entry *entry;
	int ret;

	if (!token)
		return -EINVAL;
	entry = fx3_token_entry(token);

	mutex_lock(&fx3_registry_lock);
	if (!fx3_entry_registered_locked(entry)) {
		ret = -EINVAL;
	} else if (entry->draining) {
		ret = -ESHUTDOWN;
	} else {
		entry->published = true;
		ret = 0;
	}
	mutex_unlock(&fx3_registry_lock);

	return ret;
}
EXPORT_SYMBOL_GPL(fx3_provider_publish);

int fx3_provider_acquire(enum fx3_provider_id id,
			 struct fx3_provider_lease **lease_out)
{
	struct fx3_provider_entry *entry;
	struct fx3_provider_lease *lease;
	int ret;

	if (!lease_out)
		return -EINVAL;
	if (!fx3_provider_id_valid(id))
		return -ERANGE;

	lease = kzalloc(sizeof(*lease), GFP_KERNEL);
	if (!lease)
		return -ENOMEM;

	mutex_lock(&fx3_registry_lock);
	entry = fx3_registry[id];
	if (!entry) {
		ret = -ENODEV;
	} else if (entry->draining) {
		ret = -ESHUTDOWN;
	} else if (!entry->published) {
		ret = -EAGAIN;
	} else if (entry->active_leases == UINT_MAX) {
		ret = -EAGAIN;
	} else if (entry->owner && !try_module_get(entry->owner)) {
		ret = -EAGAIN;
	} else {
		entry->active_leases++;
		lease->entry = entry;
		lease->owner = entry->owner;
		ret = 0;
	}
	mutex_unlock(&fx3_registry_lock);

	if (!ret) {
		ret = fx3_provider_check_ready(lease);
		if (ret) {
			fx3_provider_release(lease);
			return ret;
		}
		*lease_out = lease;
	} else {
		kfree(lease);
	}

	return ret;
}
EXPORT_SYMBOL_GPL(fx3_provider_acquire);

int fx3_provider_check_ready(struct fx3_provider_lease *lease)
{
	struct fx3_provider_entry *entry;
	int ret;

	if (!lease)
		return -EINVAL;
	entry = lease->entry;

	mutex_lock(&entry->check_lock);
	ret = entry->check_ready(entry->context);
	mutex_unlock(&entry->check_lock);

	return ret;
}
EXPORT_SYMBOL_GPL(fx3_provider_check_ready);

void fx3_provider_release(struct fx3_provider_lease *lease)
{
	struct fx3_provider_entry *entry;
	struct module *owner;

	if (!lease)
		return;

	entry = lease->entry;
	owner = lease->owner;

	if (owner)
		module_put(owner);
	kfree(lease);

	mutex_lock(&fx3_registry_lock);
	if (entry->active_leases)
		entry->active_leases--;
	if (!entry->active_leases && entry->draining)
		complete(&entry->drain_done);
	mutex_unlock(&fx3_registry_lock);
}
EXPORT_SYMBOL_GPL(fx3_provider_release);

int fx3_provider_unregister(struct fx3_provider_token *token)
{
	struct fx3_provider_entry *entry;
	int ret;

	if (!token)
		return -EINVAL;
	entry = fx3_token_entry(token);

	mutex_lock(&fx3_registry_lock);
	if (!fx3_entry_registered_locked(entry)) {
		ret = -EINVAL;
	} else if (entry->draining) {
		ret = -EALREADY;
	} else {
		entry->draining = true;
		entry->published = false;
		if (!entry->active_leases)
			complete(&entry->drain_done);
		ret = 0;
	}
	mutex_unlock(&fx3_registry_lock);
	if (ret)
		return ret;

	wait_for_completion(&entry->drain_done);

	mutex_lock(&fx3_registry_lock);
	if (fx3_entry_registered_locked(entry))
		fx3_registry[entry->id] = NULL;
	mutex_unlock(&fx3_registry_lock);

	kfree(entry);
	return 0;
}
EXPORT_SYMBOL_GPL(fx3_provider_unregister);

static int __init fx3_provider_registry_init(void)
{
	return 0;
}

static void __exit fx3_provider_registry_exit(void)
{
}

module_init(fx3_provider_registry_init);
module_exit(fx3_provider_registry_exit);

MODULE_DESCRIPTION("Find X3 Phase 4.1 provider lifecycle registry");
MODULE_LICENSE("GPL");
