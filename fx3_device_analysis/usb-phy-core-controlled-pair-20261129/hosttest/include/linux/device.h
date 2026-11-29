#ifndef HT_DEVICE_H
#define HT_DEVICE_H
#include <linux/types.h>
#include <stdio.h>
struct module;
struct device_node;
struct device_driver { struct module *owner; };
struct device_type;
struct kobject { int unused; };
struct device {
  struct device_node *of_node;
  struct device_type *type;
  struct device_driver *driver;
  struct kobject kobj;
  const char *name;
};
struct kobj_uevent_env { int unused; };
struct device_type { const char *name; int (*uevent)(struct device *, struct kobj_uevent_env *); };
#define KOBJ_CHANGE 1
#define dev_err(dev, fmt, ...) do { mock_log("err", fmt, ##__VA_ARGS__); } while (0)
#define dev_info(dev, fmt, ...) do { mock_log("info", fmt, ##__VA_ARGS__); } while (0)
#define dev_dbg(dev, fmt, ...) do { } while (0)
#define dev_warn(dev, fmt, ...) do { mock_log("warn", fmt, ##__VA_ARGS__); } while (0)
#define dev_WARN_ONCE(dev, cond, fmt, ...) do { } while (0)
void mock_log(const char *level, const char *fmt, ...);
void *devres_alloc(void (*release)(struct device *, void *), size_t size, int gfp);
void devres_free(void *ptr);
void devres_add(struct device *dev, void *ptr);
int devres_release(struct device *dev, void (*release)(struct device *, void *), int (*match)(struct device *, void *, void *), void *match_data);
void *get_device(struct device *dev);
void put_device(struct device *dev);
int kobject_uevent(struct kobject *kobj, int action);
int add_uevent_var(struct kobj_uevent_env *env, const char *str);
#endif
