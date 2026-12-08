#ifndef _LINUX_STRING_H
#define _LINUX_STRING_H
#include <errno.h>
#include <string.h>
static inline int host_strscpy_impl(char *dest, const char *src, size_t count)
{
	size_t len;

	if (!count)
		return -E2BIG;
	len = strlen(src);
	if (len >= count) {
		memcpy(dest, src, count - 1);
		dest[count - 1] = '\0';
		return -E2BIG;
	}
	memcpy(dest, src, len + 1);
	return (int)len;
}
#define strscpy(dest, src, count) host_strscpy_impl((dest), (src), (count))
#endif
