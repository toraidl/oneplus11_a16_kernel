#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <linux/usb/phy.h>


struct registration { unsigned int id; struct extcon_dev *edev; struct notifier_block *nb; };
static struct registration regs[32];
static int nregs;
static int query_count[64];
static int schedule_count, notifier_call_count, uevent_count;
static unsigned long last_notifier_val;
static int state_query_error_once;
static int register_error_once;
static int register_unexpected_einval_once;
static int info_count, err_count, nochg_diag_count;
static struct extcon_dev *phandle_edev[2];
static int phandle_error[2];
static int has_extcon_prop;

void mock_log(const char *level, const char *fmt, ...) {
    (void)fmt;
    if (!strcmp(level, "info")) { info_count++; if (strstr(fmt, "supports no USB charger cables")) nochg_diag_count++; }
    if (!strcmp(level, "err")) err_count++;
}

static int cable_index(struct extcon_dev *edev, unsigned int id) {
    int i;
    if (!edev) return -EINVAL;
    for (i = 0; i < edev->count; i++)
        if (edev->cables[i] == id) return i;
    return -EINVAL;
}

int extcon_get_state(struct extcon_dev *edev, unsigned int id) {
    int idx;
    if (id < 64) query_count[id]++;
    if (state_query_error_once) {
        int e = state_query_error_once;
        state_query_error_once = 0;
        return e;
    }
    idx = cable_index(edev, id);
    if (idx < 0) return idx;
    return edev->states[idx];
}

int devm_extcon_register_notifier(struct device *dev, struct extcon_dev *edev, unsigned int id, struct notifier_block *nb) {
    (void)dev;
    if (!edev || !nb) return -EINVAL;
    if (register_error_once) {
        int e = register_error_once;
        register_error_once = 0;
        return e;
    }
    if (cable_index(edev, id) < 0) return -EINVAL;
    if (register_unexpected_einval_once) {
        register_unexpected_einval_once = 0;
        return -EINVAL;
    }
    regs[nregs].id = id; regs[nregs].edev = edev; regs[nregs].nb = nb; nregs++;
    return 0;
}

struct extcon_dev *extcon_get_edev_by_phandle(struct device *dev, int index) {
    (void)dev;
    if (index < 0 || index > 1) return ERR_PTR(-EINVAL);
    if (phandle_error[index]) return ERR_PTR(phandle_error[index]);
    return phandle_edev[index];
}
const char *extcon_get_edev_name(struct extcon_dev *edev) { return edev ? edev->name : "(null)"; }

int of_property_read_bool(struct device_node *node, const char *propname) { (void)node; (void)propname; return has_extcon_prop; }
int of_device_is_available(struct device_node *node) { (void)node; return 1; }
struct device_node *of_parse_phandle(struct device_node *node, const char *phandle, u8 index) { (void)phandle; (void)index; return node; }
void of_node_put(struct device_node *node) { (void)node; }

void *devres_alloc(void (*release)(struct device *, void *), size_t size, int gfp) { (void)release; (void)gfp; return calloc(1, size); }
void devres_free(void *ptr) { free(ptr); }
void devres_add(struct device *dev, void *ptr) { (void)dev; (void)ptr; }
int devres_release(struct device *dev, void (*release)(struct device *, void *), int (*match)(struct device *, void *, void *), void *match_data) { (void)dev; (void)release; (void)match; (void)match_data; return 0; }
void *get_device(struct device *dev) { return dev; }
void put_device(struct device *dev) { (void)dev; }
int kobject_uevent(struct kobject *kobj, int action) { (void)kobj; (void)action; uevent_count++; return 0; }
int add_uevent_var(struct kobj_uevent_env *env, const char *str) { (void)env; (void)str; return 0; }
int try_module_get(struct module *m) { (void)m; return 1; }
void module_put(struct module *m) { (void)m; }

int atomic_notifier_chain_register(struct atomic_notifier_head *nh, struct notifier_block *nb) { nb->next = nh->head; nh->head = nb; return 0; }
int atomic_notifier_chain_unregister(struct atomic_notifier_head *nh, struct notifier_block *nb) { struct notifier_block **p=&nh->head; while (*p) { if (*p==nb) { *p=nb->next; return 0; } p=&(*p)->next; } return -EINVAL; }
int atomic_notifier_call_chain(struct atomic_notifier_head *nh, unsigned long val, void *v) { (void)v; notifier_call_count++; last_notifier_val=val; if (nh->head && nh->head->notifier_call) return nh->head->notifier_call(nh->head, val, v); return NOTIFY_OK; }
int schedule_work(struct work_struct *work) { schedule_count++; if (work->func) work->func(work); return 1; }

static void reset_mock(void) {
    int i;
    nregs = schedule_count = notifier_call_count = uevent_count = 0;
    state_query_error_once = register_error_once = register_unexpected_einval_once = 0;
    info_count = err_count = nochg_diag_count = 0; last_notifier_val = 999999;
    for (i = 0; i < 64; i++) query_count[i] = 0;
    for (i = 0; i < 2; i++) { phandle_edev[i] = 0; phandle_error[i] = 0; }
    has_extcon_prop = 1;
}

static int failures;
#define CHECK(cond, msg) do { if (!(cond)) { printf("FAIL %s:%d: %s\n", __func__, __LINE__, msg); failures++; } } while (0)
static void init_phy(struct usb_phy *x, struct device *dev, struct device_node *node) {
    static struct device_driver drv;
    memset(x, 0, sizeof(*x)); memset(dev, 0, sizeof(*dev)); memset(node, 0, sizeof(*node));
    node->available = 1; dev->of_node = node; dev->driver = &drv; x->dev = dev; x->label = "testphy";
    INIT_LIST_HEAD(&x->head);
}
static void cleanup_phy(struct usb_phy *x) { usb_remove_phy(x); }

static void test_no_extcon(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    reset_mock(); has_extcon_prop = 0; init_phy(&x,&dev,&node);
    CHECK(usb_add_phy_dev(&x)==0, "no extcon add succeeds");
    CHECK(nregs==0 && schedule_count==0 && x.type_nb.notifier_call==0, "no extcon means no registrations/read");
    CHECK(x.chg_type==UNKNOWN_TYPE && x.chg_state==USB_CHARGER_DEFAULT, "initial charger state preserved");
    cleanup_phy(&x);
}

static void test_none_target(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev edev = { .name="usbpd", .cables={EXTCON_USB,EXTCON_USB_HOST,EXTCON_DISP_DP}, .states={0}, .count=3 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV;
    CHECK(usb_add_phy_dev(&x)==0, "none provider add succeeds");
    CHECK(nregs==0, "none provider has no charger registrations");
    CHECK(x.type_nb.notifier_call==0, "none provider leaves type callback disabled");
    CHECK(schedule_count==0 && notifier_call_count==0 && uevent_count==0, "none provider emits no charger notification");
    CHECK(x.chg_type==UNKNOWN_TYPE && x.chg_state==USB_CHARGER_DEFAULT, "none provider preserves UNKNOWN/DEFAULT");
    CHECK(nochg_diag_count==1, "none provider logs one no-charger diagnostic");
    cleanup_phy(&x);
}

static void test_all_order_and_detached_initial_read(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev edev = { .name="all", .cables={EXTCON_CHG_USB_SDP,EXTCON_CHG_USB_DCP,EXTCON_CHG_USB_CDP,EXTCON_CHG_USB_ACA}, .states={0}, .count=4 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV;
    CHECK(usb_add_phy_dev(&x)==0, "all provider add succeeds");
    CHECK(nregs==4, "all provider registers four");
    CHECK(regs[0].id==EXTCON_CHG_USB_SDP && regs[1].id==EXTCON_CHG_USB_CDP && regs[2].id==EXTCON_CHG_USB_DCP && regs[3].id==EXTCON_CHG_USB_ACA, "canonical registration order");
    CHECK(x.type_nb.notifier_call!=0, "all provider type callback enabled");
    CHECK(schedule_count==1 && notifier_call_count==1 && uevent_count==1, "all provider retains initial absent notification");
    CHECK(x.chg_state==USB_CHARGER_ABSENT && x.chg_type==UNKNOWN_TYPE, "detached all provider reads absent");
    CHECK(last_notifier_val==0, "absent notification carries zero current");
    CHECK(nochg_diag_count==0, "all provider emits no new no-charger diagnostic");
    cleanup_phy(&x);
}

static void test_subset_attached_dcp(void) {
    struct usb_phy x; struct device dev; struct device_node node; unsigned int min=99,max=99;
    static struct extcon_dev edev = { .name="subset", .cables={EXTCON_CHG_USB_SDP,EXTCON_CHG_USB_DCP}, .states={0,1}, .count=2 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV;
    CHECK(usb_add_phy_dev(&x)==0, "subset provider add succeeds");
    CHECK(nregs==2 && regs[0].id==EXTCON_CHG_USB_SDP && regs[1].id==EXTCON_CHG_USB_DCP, "subset registers only supported cables in canonical order");
    CHECK(x.chg_type==DCP_TYPE && x.chg_state==USB_CHARGER_PRESENT, "subset attached DCP is detected");
    usb_phy_get_charger_current(&x,&min,&max);
    CHECK(min==500 && max==5000, "DCP current range is real default");
    CHECK(last_notifier_val==5000, "present notification carries max current");
    cleanup_phy(&x);
}

static void test_provider_lookup_error(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    reset_mock(); init_phy(&x,&dev,&node); phandle_error[0]=-EPROBE_DEFER;
    CHECK(usb_add_phy_dev(&x)==-EPROBE_DEFER, "provider lookup error propagates");
    CHECK(nregs==0 && schedule_count==0, "provider lookup error has no side effects");
}

static void test_enomem_fatal(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev edev = { .name="all", .cables={EXTCON_CHG_USB_SDP,EXTCON_CHG_USB_DCP,EXTCON_CHG_USB_CDP,EXTCON_CHG_USB_ACA}, .states={0}, .count=4 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV; register_error_once=-ENOMEM;
    CHECK(usb_add_phy_dev(&x)==-ENOMEM, "ENOMEM remains fatal");
    CHECK(nregs==0, "ENOMEM before first successful registration");
}

static void test_unexpected_registration_einval_fatal(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev edev = { .name="all", .cables={EXTCON_CHG_USB_SDP,EXTCON_CHG_USB_DCP,EXTCON_CHG_USB_CDP,EXTCON_CHG_USB_ACA}, .states={0}, .count=4 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV; register_unexpected_einval_once=1;
    CHECK(usb_add_phy_dev(&x)==-EINVAL, "unexpected registration EINVAL is not swallowed");
}

static int vbus_cb(struct notifier_block *nb, unsigned long state, void *data) { (void)nb; (void)state; (void)data; return NOTIFY_OK; }
static int id_cb(struct notifier_block *nb, unsigned long state, void *data) { (void)nb; (void)state; (void)data; return NOTIFY_OK; }
static void test_real_vbus_and_id_branches(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev main_edev = { .name="main", .cables={EXTCON_USB,EXTCON_USB_HOST,EXTCON_DISP_DP}, .states={1,0,0}, .count=3 };
    static struct extcon_dev id_edev = { .name="id", .cables={EXTCON_USB_HOST}, .states={1}, .count=1 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&main_edev; phandle_edev[1]=&id_edev;
    x.vbus_nb.notifier_call=vbus_cb; x.id_nb.notifier_call=id_cb;
    CHECK(usb_add_phy_dev(&x)==0, "VBUS+ID add succeeds");
    CHECK(nregs==2 && regs[0].id==EXTCON_USB && regs[0].edev==&main_edev && regs[1].id==EXTCON_USB_HOST && regs[1].edev==&id_edev, "real VBUS and separate ID registrations unchanged");
    CHECK(x.type_nb.notifier_call==0 && schedule_count==0, "VBUS branch never uses charger type tracking");
    cleanup_phy(&x);

    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&main_edev; phandle_error[1]=-ENODEV;
    x.vbus_nb.notifier_call=vbus_cb; x.id_nb.notifier_call=id_cb;
    CHECK(usb_add_phy_dev(&x)==0, "VBUS+shared-ID add succeeds");
    CHECK(nregs==2 && regs[1].id==EXTCON_USB_HOST && regs[1].edev==&main_edev, "ID fallback uses main extcon");
    cleanup_phy(&x);
}

static void test_query_error_fatal(void) {
    struct usb_phy x; struct device dev; struct device_node node;
    static struct extcon_dev edev = { .name="all", .cables={EXTCON_CHG_USB_SDP,EXTCON_CHG_USB_DCP,EXTCON_CHG_USB_CDP,EXTCON_CHG_USB_ACA}, .states={0}, .count=4 };
    reset_mock(); init_phy(&x,&dev,&node); phandle_edev[0]=&edev; phandle_error[1]=-ENODEV; state_query_error_once=-EIO;
    CHECK(usb_add_phy_dev(&x)==-EIO, "non-EINVAL cable query error remains fatal");
}

int main(void) {
    test_no_extcon();
    test_none_target();
    test_all_order_and_detached_initial_read();
    test_subset_attached_dcp();
    test_provider_lookup_error();
    test_enomem_fatal();
    test_unexpected_registration_einval_fatal();
    test_real_vbus_and_id_branches();
    test_query_error_fatal();
    if (failures) { printf("host regression: %d FAILURES\n", failures); return 1; }
    printf("host regression: PASS (9 behavioral groups)\n");
    return 0;
}
