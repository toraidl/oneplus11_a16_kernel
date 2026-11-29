/* Shared exact C gate core: freestanding-init and host-fixture compatible. */
#define DT_KIND_NONE 0
#define DT_KIND_GCC 1
#define DT_KIND_RPMH 2
#define DT_KIND_FIXED_PIPE 3
#define DT_KIND_SLEEP 4
struct dt_provider_desc {
	unsigned long phandle;
	unsigned int kind;
	unsigned int cells;
};
struct dt_expected_spec {
	unsigned int kind;
	unsigned int nargs;
	unsigned long arg0;
};
static unsigned long dt_be32_core(const unsigned char *p){
	return ((unsigned long)p[0]<<24)|((unsigned long)p[1]<<16)|((unsigned long)p[2]<<8)|p[3];
}
/* Validate a NUL-separated property with exact count, exact contents and no
 * missing terminator/trailing bytes.  Never copies past the measured input. */
static int dt_validate_names_core(const char *names,long len,const char *const *want,int count){
	long pos=0;int i,j;
	if(len<=0||!names||!want)return 101;
	for(i=0;i<count;i++){
		for(j=0;want[i][j];j++){
			if(pos>=len||names[pos]!=want[i][j])return 102;
			pos++;
		}
		if(pos>=len||names[pos]!=0)return 103;
		pos++;
	}
	return pos==len?0:104;
}
/* Parse a variable-length phandle+args property. Provider shape comes from the
 * live provider descriptor (including a zero-cell fixed clock).  All consumed
 * bytes must exactly match the expected ordered list; bad provider, truncated
 * tuple, wrong id or trailing data are fail-closed. */
static int dt_parse_validate_specs_core(const unsigned char *blob,long len,
	const struct dt_provider_desc *providers,int nproviders,
	const struct dt_expected_spec *want,int count){
	long pos=0;int i,j,k;
	if(len<=0||len&3||!blob||!providers||!want)return 111;
	for(i=0;i<count;i++){
		unsigned long ph;const struct dt_provider_desc *provider=0;
		if(pos+4>len)return 112;
		ph=dt_be32_core(blob+pos);pos+=4;
		for(j=0;j<nproviders;j++)if(providers[j].phandle==ph){provider=&providers[j];break;}
		if(!provider)return 113;
		if(provider->kind!=want[i].kind)return 114;
		if(provider->cells>4)return 115;
		if(provider->cells!=want[i].nargs)return 116;
		if(pos+(long)provider->cells*4>len)return 117;
		for(k=0;k<(int)provider->cells;k++){
			unsigned long arg=dt_be32_core(blob+pos);pos+=4;
			if(k==0&&arg!=want[i].arg0)return 118;
		}
	}
	return pos==len?0:119;
}
static int dt_status_disabled_valid_core(const char *status){
	static const char d[]="disabled";int i;
	for(i=0;d[i];i++)if(status[i]!=d[i])return 0;
	return status[i]==0;
}

/* SSPHY0 QMP register/init contract validation.  The register table is
 * positional for the 5.15 phy-msm-ssusb-qmp enum.  Thirteen entries are the
 * exact Kona 5.15 reference shape; entry 6 is the 0xffff optional placeholder
 * that is unreachable for this USB3_AND_DP target.  A fourteenth entry is
 * accepted only by the generic checker when it is the hardware-defined
 * USB3_DP_COM_TYPEC_STATUS offset 0x24; the candidate runtime checker still
 * requires the exact thirteen-entry target table. */
static int dt_validate_qmp_reg_offsets_core(const unsigned char *blob,long len,int exact13){
	static const unsigned long want[13]={0x1c14,0x1f08,0x1f14,0x1c40,0x1c00,0x1c44,0xffff,0x08,0x04,0x1c,0x00,0x10,0x1c8c};
	long n,i;
	if(!blob||len<=0||(len&3))return 410;
	n=len/4;
	if(n>14)return 411;
	if(n<13)return 412;
	for(i=0;i<n;i++){
		unsigned long v=dt_be32_core(blob+i*4);
		if(i==6){if(v!=0xffff)return 413;}
		else if((v&3)||v>=0x3000)return 416;
		if(i<13&&v!=want[i])return 413;
		if(i==13&&v!=0x24)return 414;
	}
	if(exact13&&n!=13)return 415;
	return 0;
}
/* Validate the 5.15 two-u32 qmp_reg_val sequence shape.  There is no sentinel
 * terminator in the 5.15 driver, so a 0xffffffff pair is always an unsafe
 * address/value pair here rather than a stop marker.  exact_len/expected are
 * the byte-exact repaired target sequence; no MMIO access is performed. */
static int dt_validate_qmp_init_seq_core(const unsigned char *blob,long len,const unsigned char *expected,long expected_len){
	long i,pos;
	if(!blob||len<=0||(len&7))return 420;
	for(pos=0,i=0;pos+8<=len;pos+=8,i++){
		unsigned long off=dt_be32_core(blob+pos),val=dt_be32_core(blob+pos+4);
		if(off==0xffffffffUL||val==0xffffffffUL)return 421;
		if(off&3)return 422;
		if(off>=0x3000)return 423;
	}
	if(len!=expected_len)return 424;
	if(!expected)return 425;
	for(pos=0;pos<len;pos++)if(blob[pos]!=expected[pos])return 426;
	return 0;
}
/* Generic bounded checker for an optional override sequence.  It has the
 * same two-u32 shape and no sentinel semantics.  Length zero means absent. */
static int dt_validate_qmp_override_seq_core(const unsigned char *blob,long len){
	long pos;
	if(len==0)return 0;
	if(!blob||len<0||(len&7))return 430;
	for(pos=0;pos+8<=len;pos+=8){
		unsigned long off=dt_be32_core(blob+pos),val=dt_be32_core(blob+pos+4);
		if(off==0xffffffffUL||val==0xffffffffUL)return 431;
		if(off&3)return 432;
		if(off>=0x3000)return 433;
	}
	return 0;
}
