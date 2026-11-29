#ifndef HT_EXTCON_H
#define HT_EXTCON_H
#include <linux/types.h>
#define EXTCON_NONE 0
#define EXTCON_USB 1
#define EXTCON_USB_HOST 2
#define EXTCON_CHG_USB_SDP 5
#define EXTCON_CHG_USB_DCP 6
#define EXTCON_CHG_USB_CDP 7
#define EXTCON_CHG_USB_ACA 8
#define EXTCON_DISP_DP 44
struct extcon_dev { const char *name; unsigned int cables[8]; int states[8]; int count; };
struct device;
struct notifier_block;
int extcon_get_state(struct extcon_dev *edev, unsigned int id);
int devm_extcon_register_notifier(struct device *dev, struct extcon_dev *edev, unsigned int id, struct notifier_block *nb);
struct extcon_dev *extcon_get_edev_by_phandle(struct device *dev, int index);
const char *extcon_get_edev_name(struct extcon_dev *edev);
#endif
