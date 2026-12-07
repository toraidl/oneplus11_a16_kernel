// SPDX-License-Identifier: Apache-2.0
/* No-op replacement for legacy u:r:kernel:s0 /fx3-drm-test helper.
 * ADSP, APR, Bolero, CDSP, and cont-splash display are all kernel-native under
 * SELinux Enforcing, so the legacy trigger-polling & 900s watchdog helper is
 * retired to prevent false reboots and u:r:kernel:s0 audit spam.
 */
int main(void)
{
	return 0;
}
