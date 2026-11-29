/* Read-only target identification by OF_FULLNAME + compatible + reg. */
static int of_platform_find(const char *fullpath, const char *compatible,
			    unsigned long reg0, char *device, int device_cap,
			    char *driver, int driver_cap)
{
	char dent[4096], entry[192], base[512], path[768];
	char compat[512], uevent[2048], link[512];
	unsigned char reg[16];
	long fd, count = 0;
	int result = 0;

	fd = sc4(SYS_openat, AT_FDCWD,
		 (long)"/sys/bus/platform/devices", O_RDONLY, 0);
	if (fd < 0)
		return -1;
	for (;;) {
		long n = sc3(SYS_getdents64, fd, (long)dent, sizeof(dent));
		long pos = 0;
		if (n <= 0)
			break;
		while (pos + 19 < n) {
			unsigned short reclen = (unsigned short)
				((unsigned char)dent[pos + 16] |
				 ((unsigned char)dent[pos + 17] << 8));
			char *name = dent + pos + 19;
			int i = 0, p;
			if (reclen < 20 || pos + reclen > n)
				break;
			while (name[i] && i < (int)sizeof(entry) - 1) {
				entry[i] = name[i];
				i++;
			}
			entry[i] = 0;
			if (i && entry[0] != '.') {
				p = addstr(base, 0, sizeof(base),
					  "/sys/bus/platform/devices/");
				p = addstr(base, p, sizeof(base), entry);
				p = addstr(path, 0, sizeof(path), base);
				p = addstr(path, p, sizeof(path), "/of_node/compatible");
				long nc = readprop(path, (unsigned char *)compat,
						  sizeof(compat));
				p = addstr(path, 0, sizeof(path), base);
				p = addstr(path, p, sizeof(path), "/of_node/reg");
				long nr = readprop(path, reg, sizeof(reg));
				p = addstr(path, 0, sizeof(path), base);
				p = addstr(path, p, sizeof(path), "/uevent");
				long nu = readprop(path, (unsigned char *)uevent,
						  sizeof(uevent));
				char full_line[320];
				int q = addstr(full_line, 0, sizeof(full_line),
					       "OF_FULLNAME=");
				addstr(full_line, q, sizeof(full_line), fullpath);
				if (nc > 0 && nr >= 8 && nu > 0 &&
				    prop_has_token(compat, nc, compatible) &&
				    prop_be32(reg) == reg0 &&
				    prop_has_line(uevent, nu, full_line)) {
					count++;
					if (count == 1) {
						addstr(device, 0, device_cap, entry);
						p = addstr(path, 0, sizeof(path), base);
						p = addstr(path, p, sizeof(path), "/driver");
						int lr = read_link_value(path, link,
									 sizeof(link));
						addstr(driver, 0, driver_cap,
						       lr == 1 ? link : "<unbound>");
					}
				}
			}
			pos += reclen;
		}
	}
	sc3(SYS_close, fd, 0, 0);
	if (count == 1)
		result = 1;
	else if (count > 1)
		result = -2;
	return result;
}

static int bounded_strlen(const char *s, int cap)
{
	int i = 0;
	while (i < cap && s[i])
		i++;
	return i;
}

static int of_platform_find_phandle(unsigned long phandle, char *device,
					    int device_cap, char *driver,
					    int driver_cap)
{
	char dent[4096], entry[192], base[512], path[768], link[512];
	unsigned char value[8];
	long fd, count = 0;
	fd = sc4(SYS_openat, AT_FDCWD,
		 (long)"/sys/bus/platform/devices", O_RDONLY, 0);
	if (fd < 0)
		return -1;
	for (;;) {
		long n = sc3(SYS_getdents64, fd, (long)dent, sizeof(dent));
		long pos = 0;
		if (n <= 0)
			break;
		while (pos + 19 < n) {
			unsigned short reclen = (unsigned short)
				((unsigned char)dent[pos + 16] |
				 ((unsigned char)dent[pos + 17] << 8));
			char *name = dent + pos + 19;
			int i = 0, p;
			if (reclen < 20 || pos + reclen > n)
				break;
			while (name[i] && i < (int)sizeof(entry) - 1) {
				entry[i] = name[i];
				i++;
			}
			entry[i] = 0;
			if (i && entry[0] != '.') {
				p = addstr(base, 0, sizeof(base),
					  "/sys/bus/platform/devices/");
				p = addstr(base, p, sizeof(base), entry);
				p = addstr(path, 0, sizeof(path), base);
				p = addstr(path, p, sizeof(path), "/of_node/phandle");
				long np = readprop(path, value, sizeof(value));
				if (np == 4 && prop_be32(value) == phandle) {
					count++;
					if (count == 1) {
						addstr(device, 0, device_cap, entry);
						p = addstr(path, 0, sizeof(path), base);
						p = addstr(path, p, sizeof(path), "/driver");
						int lr = read_link_value(path, link,
									 sizeof(link));
						addstr(driver, 0, driver_cap,
						       lr == 1 ? link : "<unbound>");
					}
				}
			}
			pos += reclen;
		}
	}
	sc3(SYS_close, fd, 0, 0);
	return count == 1 ? 1 : count > 1 ? -2 : 0;
}

static void ssphy_clock_provider(unsigned long phandle, int index,
				 const char *clock_name)
{
	char dent[4096], entry[192], base[512], path[768];
	char line[1000], compatible[512], uevent[2048], link[512];
	unsigned char value[8];
	long fd, count = 0;
	int p;
	fd = sc4(SYS_openat, AT_FDCWD,
		 (long)"/sys/bus/platform/devices", O_RDONLY, 0);
	if (fd >= 0) {
		for (;;) {
			long n = sc3(SYS_getdents64, fd, (long)dent, sizeof(dent));
			long pos = 0;
			if (n <= 0)
				break;
			while (pos + 19 < n) {
				unsigned short reclen = (unsigned short)
					((unsigned char)dent[pos + 16] |
					 ((unsigned char)dent[pos + 17] << 8));
				char *name = dent + pos + 19;
				int i = 0;
				if (reclen < 20 || pos + reclen > n)
					break;
				while (name[i] && i < (int)sizeof(entry) - 1) {
					entry[i] = name[i];
					i++;
				}
				entry[i] = 0;
				if (i && entry[0] != '.') {
					int q = addstr(base, 0, sizeof(base),
						      "/sys/bus/platform/devices/");
					q = addstr(base, q, sizeof(base), entry);
					q = addstr(path, 0, sizeof(path), base);
					q = addstr(path, q, sizeof(path),
						  "/of_node/phandle");
					long np = readprop(path, value, sizeof(value));
					if (np == 4 && prop_be32(value) == phandle) {
						count++;
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path),
							  "/of_node/compatible");
						long nc = readprop(path,
								  (unsigned char *)compatible,
								  sizeof(compatible));
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path), "/uevent");
						long nu = readprop(path,
								  (unsigned char *)uevent,
								  sizeof(uevent));
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path), "/driver");
						int lr = read_link_value(path, link,
										 sizeof(link));
						line[0] = 0;
						p = addstr(line, 0, sizeof(line),
							   "FX3DIAG: SSPHY-CLOCK-PROVIDER index=");
						char nb[24];
						num2str(index, nb);
						p = addstr(line, p, sizeof(line), nb);
						p = addstr(line, p, sizeof(line), " name=");
						p = addstr(line, p, sizeof(line), clock_name);
						p = addstr(line, p, sizeof(line), " phandle=");
						num2str(phandle, nb);
						p = addstr(line, p, sizeof(line), nb);
						p = addstr(line, p, sizeof(line), " device=");
						p = addstr(line, p, sizeof(line), entry);
						p = addstr(line, p, sizeof(line), " compatible=");
						p = addstr(line, p, sizeof(line), nc > 0 ? compatible : "<unavailable>");
						p = addstr(line, p, sizeof(line), " driver=");
						p = addstr(line, p, sizeof(line), lr == 1 ? link : "<unbound>");
						p = addstr(line, p, sizeof(line), "\n");
						klog(line);
						(void)nu;
					}
				}
				pos += reclen;
			}
		}
		sc3(SYS_close, fd, 0, 0);
	}
	if (!count) {
		char nb[24], line[256];
		p = addstr(line, 0, sizeof(line),
			   "FX3DIAG: SSPHY-CLOCK-PROVIDER index=");
		num2str(index, nb);
		p = addstr(line, p, sizeof(line), nb);
		p = addstr(line, p, sizeof(line), " name=");
		p = addstr(line, p, sizeof(line), clock_name);
		p = addstr(line, p, sizeof(line), " provider_device=NOT-FOUND\n");
		klog(line);
	}
}

static void ssphy_regulator_provider(unsigned long phandle,
					    const char *supply_name)
{
	char dent[4096], entry[192], base[512], path[768];
	char line[900], name[256], link[512], driver[512];
	unsigned char value[8];
	long fd, count = 0;
	int p;
	fd = sc4(SYS_openat, AT_FDCWD,
		 (long)"/sys/class/regulator", O_RDONLY, 0);
	if (fd >= 0) {
		for (;;) {
			long n = sc3(SYS_getdents64, fd, (long)dent, sizeof(dent));
			long pos = 0;
			if (n <= 0)
				break;
			while (pos + 19 < n) {
				unsigned short reclen = (unsigned short)
					((unsigned char)dent[pos + 16] |
					 ((unsigned char)dent[pos + 17] << 8));
				char *entry_name = dent + pos + 19;
				int i = 0;
				if (reclen < 20 || pos + reclen > n)
					break;
				while (entry_name[i] && i < (int)sizeof(entry) - 1) {
					entry[i] = entry_name[i];
					i++;
				}
				entry[i] = 0;
				if (i && entry[0] != '.') {
					int q = addstr(base, 0, sizeof(base),
						      "/sys/class/regulator/");
					q = addstr(base, q, sizeof(base), entry);
					q = addstr(path, 0, sizeof(path), base);
					q = addstr(path, q, sizeof(path), "/of_node/phandle");
					long np = readprop(path, value, sizeof(value));
					if (np == 4 && prop_be32(value) == phandle) {
						count++;
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path), "/name");
						int rn = read_text_value(path, name, sizeof(name));
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path), "/of_node");
						int lr = read_link_value(path, link, sizeof(link));
						q = addstr(path, 0, sizeof(path), base);
						q = addstr(path, q, sizeof(path), "/device/driver");
						int dr = read_link_value(path, driver, sizeof(driver));
						line[0] = 0;
						p = addstr(line, 0, sizeof(line),
							   "FX3DIAG: SSPHY-REGULATOR-PROVIDER supply=");
						p = addstr(line, p, sizeof(line), supply_name);
						p = addstr(line, p, sizeof(line), " class=");
						p = addstr(line, p, sizeof(line), entry);
						p = addstr(line, p, sizeof(line), " name=");
						p = addstr(line, p, sizeof(line), rn == 1 ? name : "<unavailable>");
						p = addstr(line, p, sizeof(line), " of_node=");
						p = addstr(line, p, sizeof(line), lr == 1 ? link : "<unavailable>");
						p = addstr(line, p, sizeof(line), " driver=");
						p = addstr(line, p, sizeof(line), dr == 1 ? driver : "<unavailable>");
						p = addstr(line, p, sizeof(line), " metadata_only=1\n");
						klog(line);
					}
				}
				pos += reclen;
			}
		}
		sc3(SYS_close, fd, 0, 0);
	}
	if (!count) {
		p = addstr(line, 0, sizeof(line),
			   "FX3DIAG: SSPHY-REGULATOR-PROVIDER supply=");
		p = addstr(line, p, sizeof(line), supply_name);
		p = addstr(line, p, sizeof(line), " metadata=NOT-FOUND phandle=");
		char nb[24];
		num2str(phandle, nb);
		p = addstr(line, p, sizeof(line), nb);
		p = addstr(line, p, sizeof(line), "\n");
		klog(line);
	}
}

static void ssphy_resource_provider_metadata(void)
{
	static const char *const sp =
		"/sys/firmware/devicetree/base/soc/ssphy@88e8000/";
	char path[512], names[512], nb[24], name[128];
	unsigned char refs[64];
	long nrefs, nnames;
	int i, offset;
	int p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "clocks");
	nrefs = readprop(path, refs, sizeof(refs));
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "clock-names");
	nnames = readprop(path, (unsigned char *)names, sizeof(names));
	for (i = 0, offset = 0; nrefs >= 8 && offset < nnames && i < 8;
	     i++, offset += bounded_strlen(names + offset, nnames - offset) + 1) {
		int q = 0;
		while (names[offset + q] && q < (int)sizeof(name) - 1) {
			name[q] = names[offset + q];
			q++;
		}
		name[q] = 0;
		unsigned long ph = prop_be32(refs + i * 8);
		ssphy_clock_provider(ph, i, name);
	}
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "resets");
	long nr = readprop(path, refs, sizeof(refs));
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "reset-names");
	long nn = readprop(path, (unsigned char *)names, sizeof(names));
	for (i = 0, offset = 0; nr >= 8 && offset < nn && i < 8;
	     i++, offset += bounded_strlen(names + offset, nn - offset) + 1) {
		unsigned long ph = prop_be32(refs + i * 8);
		int q = 0;
		while (names[offset + q] && q < (int)sizeof(name) - 1) {
			name[q] = names[offset + q];
			q++;
		}
		name[q] = 0;
		char dev[192] = "", driver[512] = "", line[900];
		int found = of_platform_find_phandle(
			ph, dev, sizeof(dev), driver, sizeof(driver));
		int p2 = addstr(line, 0, sizeof(line),
				"FX3DIAG: SSPHY-RESET-PROVIDER index=");
		num2str(i, nb);
		p2 = addstr(line, p2, sizeof(line), nb);
		p2 = addstr(line, p2, sizeof(line), " name=");
		p2 = addstr(line, p2, sizeof(line), name);
		p2 = addstr(line, p2, sizeof(line), " match_result=");
		num2str(found, nb);
		p2 = addstr(line, p2, sizeof(line), nb);
		p2 = addstr(line, p2, sizeof(line), " device=");
		p2 = addstr(line, p2, sizeof(line), dev[0] ? dev : "<not-found>");
		p2 = addstr(line, p2, sizeof(line), " driver=");
		p2 = addstr(line, p2, sizeof(line), driver[0] ? driver : "<unbound>");
		p2 = addstr(line, p2, sizeof(line), " metadata_only=1\n");
		klog(line);
	}
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "vdd-supply");
	if (readprop(path, refs, sizeof(refs)) == 4)
		ssphy_regulator_provider(prop_be32(refs), "vdd");
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "core-supply");
	if (readprop(path, refs, sizeof(refs)) == 4)
		ssphy_regulator_provider(prop_be32(refs), "core");
}

static int ssphy_target_dt_ready(void)
{
	static const char *const sp =
		"/sys/firmware/devicetree/base/soc/ssphy@88e8000/";
	static const char *const pp =
		"/sys/firmware/devicetree/base/soc/qcom,spmi@c440000/"
		"qcom,pm8150b@2/qcom,usb-pdphy@1700/";
	char path[512], line[1400], status[32], nb[32];
	unsigned char compat[512], reg[16], extcon[8], phandle[8];
	long nc, nr, ne, np, ns;
	int p, rc = 0;

	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "compatible");
	nc = readprop(path, compat, sizeof(compat));
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "reg");
	nr = readprop(path, reg, sizeof(reg));
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "extcon");
	ne = readprop(path, extcon, sizeof(extcon));
	p = addstr(path, 0, sizeof(path), pp);
	addstr(path, p, sizeof(path), "phandle");
	np = readprop(path, phandle, sizeof(phandle));
	p = addstr(path, 0, sizeof(path), sp);
	addstr(path, p, sizeof(path), "status");
	ns = read_text_value(path, status, sizeof(status));
	if (nc <= 0 || !prop_has_token((char *)compat, nc,
					"qcom,usb-ssphy-qmp-dp-combo"))
		rc = 1;
	if (nr < 8 || prop_be32(reg) != 0x088e8000UL ||
	    prop_be32(reg + 4) != 0x3000UL)
		rc = 2;
	if (ne != 4 || np != 4 || prop_be32(extcon) != prop_be32(phandle))
		rc = 3;
	if (ns == 1 && !str_eq(status, "okay") && !str_eq(status, "ok"))
		rc = 4;
	line[0] = 0;
	p = addstr(line, 0, sizeof(line), "FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=");
	p = addfile(line, p, sizeof(line), "",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/compatible", 1);
	p = addfile(line, p, sizeof(line), " status=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/status", 0);
	p = addfile(line, p, sizeof(line), " reg_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/reg", 2);
	p = addfile(line, p, sizeof(line), " extcon_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/extcon", 2);
	p = addfile(line, p, sizeof(line), " clock_names=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/clock-names", 1);
	p = addfile(line, p, sizeof(line), " reset_names=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/reset-names", 1);
	p = addfile(line, p, sizeof(line), " vdd_ref_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/vdd-supply", 2);
	p = addfile(line, p, sizeof(line), " core_ref_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/core-supply", 2);
	p = addfile(line, p, sizeof(line), " clocks_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/clocks", 2);
	p = addfile(line, p, sizeof(line), " resets_hex=",
		    "/sys/firmware/devicetree/base/soc/ssphy@88e8000/resets", 2);
	num2str(rc, nb);
	p = addstr(line, p, sizeof(line), " validation_code=");
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
	ssphy_resource_provider_metadata();
	return rc == 0;
}

static int ssphy_platform_match(const char *fullpath, char *device,
				char *driver)
{
	int rc = of_platform_find(fullpath,
				  "qcom,usb-ssphy-qmp-dp-combo",
				  0x088e8000UL, device, 192, driver, 512);
	char nb[24], line[1100];
	int p = 0;
	line[0] = 0;
	p = addstr(line, p, sizeof(line),
		   "FX3DIAG: SSPHY-PLATFORM fullpath=");
	p = addstr(line, p, sizeof(line), fullpath);
	p = addstr(line, p, sizeof(line), " match_result=");
	num2str(rc, nb);
	p = addstr(line, p, sizeof(line), nb);
	p = addstr(line, p, sizeof(line), " device=");
	p = addstr(line, p, sizeof(line), device[0] ? device : "<not-unique>");
	p = addstr(line, p, sizeof(line), " driver=");
	p = addstr(line, p, sizeof(line), driver[0] ? driver : "<unbound>");
	p = addstr(line, p, sizeof(line), "\n");
	klog(line);
	return rc;
}

static int pdphy_platform_match(char *device, char *driver)
{
	return of_platform_find(
		"/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700",
		"qcom,qpnp-pdphy", 0x1700UL, device, 192, driver, 512);
}
