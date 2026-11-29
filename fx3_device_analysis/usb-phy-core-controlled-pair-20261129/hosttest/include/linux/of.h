#ifndef HT_OF_H
#define HT_OF_H
#include <linux/types.h>
struct device_node { int available; };
int of_property_read_bool(struct device_node *node, const char *propname);
int of_device_is_available(struct device_node *node);
struct device_node *of_parse_phandle(struct device_node *node, const char *phandle, u8 index);
void of_node_put(struct device_node *node);
#endif
