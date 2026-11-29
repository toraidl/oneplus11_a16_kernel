/* Shared by the freestanding init and host fixture harness. */
static const char *const pdphy_iio_names[] = {
 "pd_active", "typec_cc_orientation", "connector_type", "typec_power_role",
 "pd_usb_suspend_supported", "typec_src_rp", "pd_in_hard_reset", "pr_current_max",
 "pr_swap", "pd_voltage_min", "pd_voltage_max", "real_type", "typec_mode", "pe_start"
};
static const unsigned int pdphy_iio_ids[] = {4,3,13,2,31,29,30,0,32,12,11,10,1,7};
static unsigned long pdphy_be32(const unsigned char *p) {
 return ((unsigned long)p[0]<<24)|((unsigned long)p[1]<<16)|((unsigned long)p[2]<<8)|p[3];
}
/* Distinguish shape, provider and name errors. Never accept a prefix match. */
static int pdphy_validate_iio(const unsigned char *refs, long nr,
 const char *names, long nn, const unsigned char *ph, long np,
 const unsigned char *cells, long nc) {
 long at=0; unsigned long handle; int i,j;
 if(nr!=112||np!=4||nc!=4||nn<=0) return 1;
 handle=pdphy_be32(ph);
 if(!handle||handle==0xffffffffUL||pdphy_be32(cells)!=1) return 2;
 for(i=0;i<14;i++) {
  if(pdphy_be32(refs+8*i)!=handle||pdphy_be32(refs+8*i+4)!=pdphy_iio_ids[i]) return 3;
  for(j=0;pdphy_iio_names[i][j];j++)
   if(at>=nn||names[at++]!=pdphy_iio_names[i][j]) return 4;
  if(at>=nn||names[at++]!=0) return 4;
 }
 return at==nn?0:4;
}
