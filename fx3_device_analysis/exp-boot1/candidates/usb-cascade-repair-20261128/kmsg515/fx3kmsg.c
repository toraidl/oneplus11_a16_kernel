/* fx3kmsg - dump kernel log buffer to fixed DDR pmsg zone 0xB00C0000 for kexec exfil.
 * loads early, snapshots at insmod; panic notifier re-dumps full kmsg at panic time.
 * pmsg zone survives stock boot (userspace-only zone, no kernel writes). */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/io.h>
#include <linux/kmsg_dump.h>
#include <linux/slab.h>
#include <linux/notifier.h>
#include <linux/panic_notifier.h>
#define DUMP_PHYS 0xB00C0000UL
#define DUMP_SIZE (2*1024*1024)
static void do_dump(void){
	void __iomem *base;
	char *buf;
	size_t len=0,total=0;
	struct kmsg_dump_iter iter;
	base=memremap(DUMP_PHYS,DUMP_SIZE,MEMREMAP_WB);
	if(!base)return;
	buf=kmalloc(65536,GFP_ATOMIC);
	if(!buf){memunmap(base);return;}
	memcpy_toio(base,"FX3KMSG1\0",9);
	kmsg_dump_rewind(&iter);
	while(kmsg_dump_get_line(&iter,true,buf,65536,&len)&&total+len+16<DUMP_SIZE){
		memcpy_toio(base+16+total,buf,len);
		total+=len;
		if(total>=DUMP_SIZE-70000)break;
	}
	{u32 t=(u32)total;memcpy_toio(base+8,&t,4);}
	kfree(buf);
	memunmap(base);
}
static int fx3kmsg_panic(struct notifier_block *nb,unsigned long ev,void *p){
	do_dump();
	return NOTIFY_DONE;
}
static struct notifier_block fx3kmsg_nb={.notifier_call=fx3kmsg_panic,.priority=1000};
static int __init fx3kmsg_init(void){
	do_dump();
	atomic_notifier_chain_register(&panic_notifier_list,&fx3kmsg_nb);
	printk(KERN_INFO "fx3kmsg: armed pmsg-zone panic capture\n");
	return 0;
}
static void __exit fx3kmsg_exit(void){
	atomic_notifier_chain_unregister(&panic_notifier_list,&fx3kmsg_nb);
}
module_init(fx3kmsg_init);
module_exit(fx3kmsg_exit);
MODULE_LICENSE("GPL");
