/* fx3roops - capture ramoops DDR 4MB at 0xB0000000 into vmalloc at insmod time,
 * expose as /proc/fx3roops binary stream. For kexec'd reader kernel exfil. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>
#include <linux/io.h>
#include <linux/vmalloc.h>
#include <linux/slab.h>
#define ROOPS_PHYS 0xB0000000UL
#define ROOPS_SIZE (4*1024*1024)
static char *buf;
static ssize_t fx3_read(struct file *f, char __user *ub, size_t cnt, loff_t *p){
	size_t n;
	if(!buf)return 0;
	if(*p>=ROOPS_SIZE)return 0;
	n=min(cnt,(size_t)(ROOPS_SIZE-*p));
	if(copy_to_user(ub,buf+*p,n))return -EFAULT;
	*p+=n;
	return n;
}
static const struct file_operations ops={
	.owner=THIS_MODULE,
	.read=fx3_read,
};
static int __init fx3roops_init(void){
	void __iomem *base;
	buf=vmalloc(ROOPS_SIZE);
	if(!buf)return -ENOMEM;
	base=memremap(ROOPS_PHYS,ROOPS_SIZE,MEMREMAP_WB);
	if(!base){vfree(buf);buf=0;return -ENOMEM;}
	memcpy_fromio(buf,base,ROOPS_SIZE);
	memunmap(base);
	proc_create("fx3roops",0444,NULL,&ops);
	printk(KERN_INFO "fx3roops: captured %d bytes\n",ROOPS_SIZE);
	return 0;
}
static void __exit fx3roops_exit(void){
	remove_proc_entry("fx3roops",NULL);
	if(buf)vfree(buf);
}
module_init(fx3roops_init);
module_exit(fx3roops_exit);
MODULE_LICENSE("GPL");
