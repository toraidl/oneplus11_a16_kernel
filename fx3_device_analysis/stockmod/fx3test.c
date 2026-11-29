#include <linux/module.h>
#include <linux/kernel.h>
static int __init fx3test_init(void){printk(KERN_INFO "FX3TEST_MODULE_LOADED\n");return 0;}
static void __exit fx3test_exit(void){printk(KERN_INFO "FX3TEST_MODULE_UNLOADED\n");}
module_init(fx3test_init);
module_exit(fx3test_exit);
MODULE_LICENSE("GPL");
