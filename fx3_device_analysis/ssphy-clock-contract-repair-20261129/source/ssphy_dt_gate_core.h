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
