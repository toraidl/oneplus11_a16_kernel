/* fx3pmem - physical memory read/write primitive for stock kernel diagnostics.
 * Usage via /proc/fx3pmem:
 *   echo "R 0xADDR LEN" > /proc/fx3pmem  ; then cat /proc/fx3pmem -> hex bytes
 *   echo "W 0xADDR HEXBYTES" > /proc/fx3pmem  ; writes bytes
 * Result also echoed to dmesg for verification.
 */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>
#include <linux/io.h>
#include <linux/slab.h>
#include <linux/mm.h>

static char *rbuf;
static int rlen;
static DEFINE_MUTEX(lock);

static int hexval(int c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}

static ssize_t fx3_write(struct file *f, const char __user *ub, size_t cnt, loff_t *p){
	char cmd[512];unsigned long addr;int len,i;void __iomem*base;
	if(cnt>=sizeof(cmd))cnt=sizeof(cmd)-1;
	if(copy_from_user(cmd,ub,cnt))return -EFAULT;
	cmd[cnt]=0;
	mutex_lock(&lock);
	if(cmd[0]=='R'){
		if(sscanf(cmd+1,"%lx %d",&addr,&len)==2&&len>0&&len<=4096){
			base=memremap(addr,len,MEMREMAP_WB);
			if(!base){rlen=0;mutex_unlock(&lock);return cnt;}
			if(!rbuf)rbuf=kmalloc(len*2+1,GFP_KERNEL);
			if(rbuf){
				for(i=0;i<len;i++)sprintf(rbuf+i*2,"%02x",readb(base+i));
				rlen=len;
			}
			memunmap(base);
		}
	}else if(cmd[0]=='W'){
		char args[480];int hl;
		if(sscanf(cmd+1,"%lx %479s",&addr,args)==2){
			hl=strlen(args);
			base=memremap(addr,hl/2,MEMREMAP_WB);
			if(base){
				for(i=0;i+1<hl;i+=2){
					int hi=hexval(args[i]),lo=hexval(args[i+1]);
					if(hi>=0&&lo>=0)writeb((hi<<4)|lo,base+i/2);
				}
				memunmap(base);
			}
		}
	}
	mutex_unlock(&lock);
	return cnt;
}

static ssize_t fx3_read(struct file *f, char __user *ub, size_t cnt, loff_t *p){
	size_t n;
	mutex_lock(&lock);
	if(!rbuf||!rlen){mutex_unlock(&lock);return 0;}
	if(*p>=rlen*2){mutex_unlock(&lock);return 0;}
	n=min(cnt,(size_t)(rlen*2-*p));
	if(copy_to_user(ub,rbuf+*p,n)){mutex_unlock(&lock);return -EFAULT;}
	*p+=n;
	mutex_unlock(&lock);
	return n;
}

static const struct file_operations fx3ops={.owner=THIS_MODULE,.write=fx3_write,.read=fx3_read};
static struct proc_dir_entry*ent;
static int __init fx3pmem_init(void){
	ent=proc_create("fx3pmem",0600,NULL,&fx3ops);
	if(!ent)return -ENOMEM;
	rbuf=NULL;rlen=0;
	printk(KERN_INFO "FX3PMEM_LOADED\n");
	return 0;
}
static void __exit fx3pmem_exit(void){
	proc_remove(ent);
	kfree(rbuf);
	printk(KERN_INFO "FX3PMEM_UNLOADED\n");
}
module_init(fx3pmem_init);
module_exit(fx3pmem_exit);
MODULE_LICENSE("GPL");
