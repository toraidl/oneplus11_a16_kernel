#ifndef HT_USB_PHY_H
#define HT_USB_PHY_H
#include <linux/kernel.h>
#include <linux/err.h>
#include <linux/device.h>
#include <linux/notifier.h>
#include <linux/extcon.h>
#include <linux/usb.h>
#include <linux/of.h>
#include <uapi/linux/usb/charger.h>
enum usb_phy_type { USB_PHY_TYPE_UNDEFINED, USB_PHY_TYPE_USB2, USB_PHY_TYPE_USB3 };
enum usb_phy_events { USB_EVENT_NONE, USB_EVENT_VBUS, USB_EVENT_ID, USB_EVENT_CHARGER, USB_EVENT_ENUMERATED };
struct usb_charger_current { unsigned int sdp_min,sdp_max,dcp_min,dcp_max,cdp_min,cdp_max,aca_min,aca_max; };
struct usb_phy {
 struct device *dev; const char *label; unsigned int flags; enum usb_phy_type type; enum usb_phy_events last_event;
 void *otg; struct device *io_dev; void *io_ops; void *io_priv;
 struct extcon_dev *edev; struct extcon_dev *id_edev; struct notifier_block vbus_nb,id_nb,type_nb;
 enum usb_charger_type chg_type; enum usb_charger_state chg_state; struct usb_charger_current chg_cur; struct work_struct chg_work;
 struct atomic_notifier_head notifier; u16 port_status,port_change; struct list_head head;
 int (*init)(struct usb_phy *); void (*shutdown)(struct usb_phy *); int (*set_vbus)(struct usb_phy *,int); int (*set_power)(struct usb_phy *,unsigned);
 int (*set_suspend)(struct usb_phy *,int); int (*set_wakeup)(struct usb_phy *,bool); int (*notify_connect)(struct usb_phy *,enum usb_device_speed);
 int (*notify_disconnect)(struct usb_phy *,enum usb_device_speed); enum usb_charger_type (*charger_detect)(struct usb_phy *);
};
struct usb_phy *usb_get_phy(enum usb_phy_type type);
struct usb_phy *devm_usb_get_phy_by_node(struct device *dev, struct device_node *node, struct notifier_block *nb);
struct usb_phy *devm_usb_get_phy_by_phandle(struct device *dev, const char *phandle, u8 index);
void usb_put_phy(struct usb_phy *);
int usb_add_phy(struct usb_phy *, enum usb_phy_type type);
int usb_add_phy_dev(struct usb_phy *);
void usb_remove_phy(struct usb_phy *);
void usb_phy_set_event(struct usb_phy *, unsigned long);
void usb_phy_set_charger_current(struct usb_phy *, unsigned int);
void usb_phy_get_charger_current(struct usb_phy *, unsigned int *, unsigned int *);
void usb_phy_set_charger_state(struct usb_phy *, enum usb_charger_state);
static inline int usb_register_notifier(struct usb_phy *x, struct notifier_block *nb) { extern int atomic_notifier_chain_register(struct atomic_notifier_head *, struct notifier_block *); return atomic_notifier_chain_register(&x->notifier, nb); }
static inline void usb_unregister_notifier(struct usb_phy *x, struct notifier_block *nb) { extern int atomic_notifier_chain_unregister(struct atomic_notifier_head *, struct notifier_block *); (void)atomic_notifier_chain_unregister(&x->notifier, nb); }
static inline const char *usb_phy_type_string(enum usb_phy_type type) { switch (type) { case USB_PHY_TYPE_USB2: return "USB2 PHY"; case USB_PHY_TYPE_USB3: return "USB3 PHY"; default: return "UNKNOWN PHY TYPE"; } }
#endif
