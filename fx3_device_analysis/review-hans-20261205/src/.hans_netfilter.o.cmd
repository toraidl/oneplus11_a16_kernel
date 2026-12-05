cmd_/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o := clang -Wp,-MMD,/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/.hans_netfilter.o.d -nostdinc -isystem /home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/lib64/clang/14.0.7/include -I/home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include -I./arch/arm64/include/generated -I/home/bruce/kernel_build/.kernel-sources/e5-src/include -I./include -I/home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi -I./arch/arm64/include/generated/uapi -I/home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi -I./include/generated/uapi -include /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler-version.h -include /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kconfig.h -include /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler_types.h -D__KERNEL__ --target=aarch64-linux-gnu -fintegrated-as -Werror=unknown-warning-option -Werror=ignored-optimization-argument -mlittle-endian -DKASAN_SHADOW_SCALE_SHIFT= -Qunused-arguments -fmacro-prefix-map=/home/bruce/kernel_build/.kernel-sources/e5-src/= -Wall -Wundef -Werror=strict-prototypes -Wno-trigraphs -fno-strict-aliasing -fno-common -fshort-wchar -fno-PIE -Werror=implicit-function-declaration -Werror=implicit-int -Werror=return-type -Wno-format-security -std=gnu89 -mgeneral-regs-only -DCONFIG_CC_HAS_K_CONSTRAINT=1 -Wno-psabi -fno-asynchronous-unwind-tables -fno-unwind-tables -mbranch-protection=pac-ret+leaf+bti -Wa,-march=armv8.5-a -DARM64_ASM_ARCH='"armv8.5-a"' -ffixed-x18 -DKASAN_SHADOW_SCALE_SHIFT= -fno-delete-null-pointer-checks -Wno-frame-address -Wno-address-of-packed-member -O2 -Wframe-larger-than=2048 -fstack-protector-strong -Wno-gnu -mno-global-merge -Wno-unused-but-set-variable -Wno-unused-const-variable -fno-omit-frame-pointer -fno-optimize-sibling-calls -ftrivial-auto-var-init=zero -enable-trivial-auto-var-init-zero-knowing-it-will-be-removed-from-clang -fno-stack-clash-protection -g -gdwarf-4 -fsanitize=shadow-call-stack -fno-lto -flto=thin -fsplit-lto-unit -fvisibility=default -fsanitize=cfi -fsanitize-cfi-cross-dso -fno-sanitize-cfi-canonical-jump-tables -fno-sanitize-trap=cfi -fno-sanitize-blacklist -Wdeclaration-after-statement -Wvla -Wno-pointer-sign -Wno-array-bounds -Werror -fno-strict-overflow -fno-stack-check -Werror=date-time -Werror=incompatible-pointer-types -fno-builtin-wcslen -Wno-initializer-overrides -Wno-format -Wno-sign-compare -Wno-format-zero-length -Wno-pointer-to-enum-cast -Wno-tautological-constant-out-of-range-compare -Wno-unaligned-access -Wno-enum-compare-conditional -mstack-protector-guard=sysreg -mstack-protector-guard-reg=sp_el0 -mstack-protector-guard-offset=1504 -I/home/bruce/kernel_build/.kernel-sources/e5-src  -fsanitize=array-bounds -fsanitize=local-bounds -fsanitize-undefined-trap-on-error  -DMODULE  -DKBUILD_BASENAME='"hans_netfilter"' -DKBUILD_MODNAME='"oplus_hans"' -D__KBUILD_MODNAME=kmod_oplus_hans -c -o /home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o /home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.c

source_/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o := /home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.c

deps_/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o := \
    $(wildcard include/config/IPV6) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler-version.h \
    $(wildcard include/config/CC_VERSION_TEXT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kconfig.h \
    $(wildcard include/config/CPU_BIG_ENDIAN) \
    $(wildcard include/config/BOOGER) \
    $(wildcard include/config/FOO) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler_types.h \
    $(wildcard include/config/HAVE_ARCH_COMPILER_H) \
    $(wildcard include/config/CC_HAS_ASM_INLINE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler_attributes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler-clang.h \
    $(wildcard include/config/ARCH_USE_BUILTIN_BSWAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/compiler.h \
    $(wildcard include/config/CFI_CLANG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter.h \
    $(wildcard include/config/HAVE_EFFICIENT_UNALIGNED_ACCESS) \
    $(wildcard include/config/NETFILTER) \
    $(wildcard include/config/JUMP_LABEL) \
    $(wildcard include/config/NETFILTER_FAMILY_ARP) \
    $(wildcard include/config/NETFILTER_FAMILY_BRIDGE) \
    $(wildcard include/config/NF_NAT) \
    $(wildcard include/config/NF_CONNTRACK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/init.h \
    $(wildcard include/config/HAVE_ARCH_PREL32_RELOCATIONS) \
    $(wildcard include/config/STRICT_KERNEL_RWX) \
    $(wildcard include/config/STRICT_MODULE_RWX) \
    $(wildcard include/config/LTO_CLANG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compiler.h \
    $(wildcard include/config/TRACE_BRANCH_PROFILING) \
    $(wildcard include/config/PROFILE_ALL_BRANCHES) \
    $(wildcard include/config/STACK_VALIDATION) \
    $(wildcard include/config/64BIT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/rwonce.h \
    $(wildcard include/config/LTO) \
    $(wildcard include/config/AS_HAS_LDAPR) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/alternative-macros.h \
  arch/arm64/include/generated/asm/cpucaps.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/insn-def.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/brk-imm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stringify.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/rwonce.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kasan-checks.h \
    $(wildcard include/config/KASAN_GENERIC) \
    $(wildcard include/config/KASAN_SW_TAGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/types.h \
    $(wildcard include/config/HAVE_UID16) \
    $(wildcard include/config/UID16) \
    $(wildcard include/config/ARCH_DMA_ADDR_T_64BIT) \
    $(wildcard include/config/PHYS_ADDR_T_64BIT) \
    $(wildcard include/config/ARCH_32BIT_USTAT_F_TINODE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/types.h \
  arch/arm64/include/generated/uapi/asm/types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/int-ll64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/int-ll64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/bitsperlong.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitsperlong.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/bitsperlong.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/posix_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stddef.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/stddef.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/posix_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/posix_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kcsan-checks.h \
    $(wildcard include/config/KCSAN) \
    $(wildcard include/config/KCSAN_IGNORE_ATOMICS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/skbuff.h \
    $(wildcard include/config/BRIDGE_NETFILTER) \
    $(wildcard include/config/NET_TC_SKB_EXT) \
    $(wildcard include/config/HIGHMEM) \
    $(wildcard include/config/DEBUG_KMAP_LOCAL_FORCE_MAP) \
    $(wildcard include/config/NET_SOCK_MSG) \
    $(wildcard include/config/SKB_EXTENSIONS) \
    $(wildcard include/config/IPV6_NDISC_NODETYPE) \
    $(wildcard include/config/NET_SWITCHDEV) \
    $(wildcard include/config/NET_CLS_ACT) \
    $(wildcard include/config/NET_REDIRECT) \
    $(wildcard include/config/TLS_DEVICE) \
    $(wildcard include/config/NET_SCHED) \
    $(wildcard include/config/NET_RX_BUSY_POLL) \
    $(wildcard include/config/XPS) \
    $(wildcard include/config/NETWORK_SECMARK) \
    $(wildcard include/config/KCOV) \
    $(wildcard include/config/TRACEPOINTS) \
    $(wildcard include/config/DEBUG_NET) \
    $(wildcard include/config/PAGE_POOL) \
    $(wildcard include/config/NETWORK_PHY_TIMESTAMPING) \
    $(wildcard include/config/XFRM) \
    $(wildcard include/config/MPTCP) \
    $(wildcard include/config/NETFILTER_XT_TARGET_TRACE) \
    $(wildcard include/config/NF_TABLES) \
    $(wildcard include/config/IP_VS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kernel.h \
    $(wildcard include/config/PREEMPT_VOLUNTARY) \
    $(wildcard include/config/PREEMPT_DYNAMIC) \
    $(wildcard include/config/PREEMPT_) \
    $(wildcard include/config/DEBUG_ATOMIC_SLEEP) \
    $(wildcard include/config/SMP) \
    $(wildcard include/config/MMU) \
    $(wildcard include/config/PROVE_LOCKING) \
    $(wildcard include/config/TRACING) \
    $(wildcard include/config/FTRACE_MCOUNT_RECORD) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stdarg.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/align.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/const.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/const.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/const.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/array_size.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/limits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/limits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/limits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/linkage.h \
    $(wildcard include/config/FUNCTION_ALIGNMENT) \
    $(wildcard include/config/ARCH_USE_SYM_ANNOTATIONS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/export.h \
    $(wildcard include/config/MODVERSIONS) \
    $(wildcard include/config/MODULE_REL_CRCS) \
    $(wildcard include/config/MODULES) \
    $(wildcard include/config/TRIM_UNUSED_KSYMS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/linkage.h \
    $(wildcard include/config/ARM64_BTI_KERNEL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bitops.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/bits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/build_bug.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/typecheck.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/kernel.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sysinfo.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/bitops.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/builtin-__ffs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/builtin-ffs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/builtin-__fls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/builtin-fls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/ffz.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/fls64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/find.h \
    $(wildcard include/config/GENERIC_FIND_FIRST_BIT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/sched.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/hweight.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/arch_hweight.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/const_hweight.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/atomic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/atomic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/atomic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/barrier.h \
    $(wildcard include/config/ARM64_PSEUDO_NMI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/barrier.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/cmpxchg.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/lse.h \
    $(wildcard include/config/ARM64_LSE_ATOMICS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/atomic_ll_sc.h \
    $(wildcard include/config/CC_HAS_K_CONSTRAINT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/jump_label.h \
    $(wildcard include/config/HAVE_ARCH_JUMP_LABEL_RELATIVE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/jump_label.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/insn.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/alternative.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/atomic_lse.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/atomic/atomic-arch-fallback.h \
    $(wildcard include/config/GENERIC_ATOMIC64) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/atomic/atomic-long.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/atomic/atomic-instrumented.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/instrumented.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/instrumented-atomic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/lock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/instrumented-lock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/non-atomic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/le.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/byteorder.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/byteorder/little_endian.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/byteorder/little_endian.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/swab.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/swab.h \
  arch/arm64/include/generated/uapi/asm/swab.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/swab.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/byteorder/generic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bitops/ext2-atomic-setbit.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kstrtox.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/log2.h \
    $(wildcard include/config/ARCH_HAS_ILOG2_U32) \
    $(wildcard include/config/ARCH_HAS_ILOG2_U64) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/math.h \
  arch/arm64/include/generated/asm/div64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/div64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/minmax.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/panic.h \
    $(wildcard include/config/PANIC_TIMEOUT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/printk.h \
    $(wildcard include/config/MESSAGE_LOGLEVEL_DEFAULT) \
    $(wildcard include/config/CONSOLE_LOGLEVEL_DEFAULT) \
    $(wildcard include/config/CONSOLE_LOGLEVEL_QUIET) \
    $(wildcard include/config/EARLY_PRINTK) \
    $(wildcard include/config/PRINTK) \
    $(wildcard include/config/PRINTK_INDEX) \
    $(wildcard include/config/DYNAMIC_DEBUG) \
    $(wildcard include/config/DYNAMIC_DEBUG_CORE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kern_levels.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ratelimit_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/param.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/param.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/param.h \
    $(wildcard include/config/HZ) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/param.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/spinlock_types.h \
    $(wildcard include/config/PREEMPT_RT) \
    $(wildcard include/config/DEBUG_LOCK_ALLOC) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/spinlock_types_raw.h \
    $(wildcard include/config/DEBUG_SPINLOCK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/spinlock_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/qspinlock_types.h \
    $(wildcard include/config/NR_CPUS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/qrwlock_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/lockdep_types.h \
    $(wildcard include/config/PROVE_RAW_LOCK_NESTING) \
    $(wildcard include/config/PREEMPT_LOCK) \
    $(wildcard include/config/LOCKDEP) \
    $(wildcard include/config/LOCK_STAT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rwlock_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/once_lite.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/static_call_types.h \
    $(wildcard include/config/HAVE_STATIC_CALL) \
    $(wildcard include/config/HAVE_STATIC_CALL_INLINE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/time.h \
    $(wildcard include/config/POSIX_TIMERS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cache.h \
    $(wildcard include/config/ARCH_HAS_CACHE_LINE_SIZE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/cache.h \
    $(wildcard include/config/KASAN_HW_TAGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/cputype.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/sysreg.h \
    $(wildcard include/config/BROKEN_GAS_INST) \
    $(wildcard include/config/ARM64_PA_BITS_52) \
    $(wildcard include/config/ARM64_4K_PAGES) \
    $(wildcard include/config/ARM64_16K_PAGES) \
    $(wildcard include/config/ARM64_64K_PAGES) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kasan-tags.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mte-def.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kasan-enabled.h \
    $(wildcard include/config/KASAN) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/static_key.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/math64.h \
    $(wildcard include/config/ARCH_SUPPORTS_INT128) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/math64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/time64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/time64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/time.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/time_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/time32.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/timex.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/timex.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/timex.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/arch_timer.h \
    $(wildcard include/config/ARM_ARCH_TIMER_OOL_WORKAROUND) \
    $(wildcard include/config/COMPAT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/hwcap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/hwcap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/cpufeature.h \
    $(wildcard include/config/ARM64_PAN) \
    $(wildcard include/config/ARM64_SW_TTBR0_PAN) \
    $(wildcard include/config/ARM64_SVE) \
    $(wildcard include/config/ARM64_CNP) \
    $(wildcard include/config/ARM64_PTR_AUTH) \
    $(wildcard include/config/ARM64_MTE) \
    $(wildcard include/config/ARM64_DEBUG_PRIORITY_MASKING) \
    $(wildcard include/config/ARM64_BTI) \
    $(wildcard include/config/ARM64_TLB_RANGE) \
    $(wildcard include/config/ARM64_PA_BITS) \
    $(wildcard include/config/ARM64_HW_AFDBM) \
    $(wildcard include/config/ARM64_AMU_EXTN) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bug.h \
    $(wildcard include/config/GENERIC_BUG) \
    $(wildcard include/config/BUG_ON_DATA_CORRUPTION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/bug.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/asm-bug.h \
    $(wildcard include/config/DEBUG_BUGVERBOSE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/bug.h \
    $(wildcard include/config/BUG) \
    $(wildcard include/config/GENERIC_BUG_RELATIVE_POINTERS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/instrumentation.h \
    $(wildcard include/config/DEBUG_ENTRY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/smp.h \
    $(wildcard include/config/UP_LATE_INIT) \
    $(wildcard include/config/DEBUG_PREEMPT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/errno.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/errno.h \
  arch/arm64/include/generated/uapi/asm/errno.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/errno.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/errno-base.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/list.h \
    $(wildcard include/config/DEBUG_LIST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/poison.h \
    $(wildcard include/config/ILLEGAL_POINTER_VALUE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpumask.h \
    $(wildcard include/config/CPUMASK_OFFSTACK) \
    $(wildcard include/config/HOTPLUG_CPU) \
    $(wildcard include/config/DEBUG_PER_CPU_MAPS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/threads.h \
    $(wildcard include/config/BASE_SMALL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bitmap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/string.h \
    $(wildcard include/config/BINARY_PRINTF) \
    $(wildcard include/config/FORTIFY_SOURCE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/err.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/overflow.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/string.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/string.h \
    $(wildcard include/config/ARCH_HAS_UACCESS_FLUSHCACHE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/smp_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/llist.h \
    $(wildcard include/config/ARCH_HAVE_NMI_SAFE_CMPXCHG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/preempt.h \
    $(wildcard include/config/PREEMPT_COUNT) \
    $(wildcard include/config/TRACE_PREEMPT_TOGGLE) \
    $(wildcard include/config/PREEMPTION) \
    $(wildcard include/config/PREEMPT_NOTIFIERS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cleanup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/preempt.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/thread_info.h \
    $(wildcard include/config/THREAD_INFO_IN_TASK) \
    $(wildcard include/config/GENERIC_ENTRY) \
    $(wildcard include/config/HAVE_ARCH_WITHIN_STACK_FRAMES) \
    $(wildcard include/config/HARDENED_USERCOPY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/restart_block.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/current.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/thread_info.h \
    $(wildcard include/config/SHADOW_CALL_STACK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/memory.h \
    $(wildcard include/config/ARM64_VA_BITS) \
    $(wildcard include/config/KASAN_SHADOW_OFFSET) \
    $(wildcard include/config/VMAP_STACK) \
    $(wildcard include/config/DEBUG_VIRTUAL) \
    $(wildcard include/config/EFI) \
    $(wildcard include/config/ARM_GIC_V3_ITS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sizes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/page-def.h \
    $(wildcard include/config/ARM64_PAGE_SHIFT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mmdebug.h \
    $(wildcard include/config/DEBUG_VM) \
    $(wildcard include/config/DEBUG_VM_PGFLAGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/memory_model.h \
    $(wildcard include/config/FLATMEM) \
    $(wildcard include/config/SPARSEMEM_VMEMMAP) \
    $(wildcard include/config/SPARSEMEM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pfn.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/stack_pointer.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/smp.h \
    $(wildcard include/config/ARM64_ACPI_PARKING_PROTOCOL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/percpu.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/percpu.h \
    $(wildcard include/config/HAVE_SETUP_PER_CPU_AREA) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/percpu-defs.h \
    $(wildcard include/config/DEBUG_FORCE_WEAK_PER_CPU) \
    $(wildcard include/config/AMD_MEM_ENCRYPT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/clocksource/arm_arch_timer.h \
    $(wildcard include/config/ARM_ARCH_TIMER) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/timecounter.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/timex.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/time32.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/time.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bvec.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/highmem.h \
    $(wildcard include/config/TRANSPARENT_HUGEPAGE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/fs.h \
    $(wildcard include/config/BLOCKIO_UX_OPT) \
    $(wildcard include/config/READ_ONLY_THP_FOR_FS) \
    $(wildcard include/config/CONT_PTE_HUGEPAGE) \
    $(wildcard include/config/FS_POSIX_ACL) \
    $(wildcard include/config/SECURITY) \
    $(wildcard include/config/CGROUP_WRITEBACK) \
    $(wildcard include/config/IMA) \
    $(wildcard include/config/FILE_LOCKING) \
    $(wildcard include/config/FSNOTIFY) \
    $(wildcard include/config/FS_ENCRYPTION) \
    $(wildcard include/config/FS_VERITY) \
    $(wildcard include/config/EPOLL) \
    $(wildcard include/config/UNICODE) \
    $(wildcard include/config/QUOTA) \
    $(wildcard include/config/FS_DAX) \
    $(wildcard include/config/BLOCK) \
    $(wildcard include/config/MIGRATION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/wait_bit.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/wait.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/spinlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irqflags.h \
    $(wildcard include/config/TRACE_IRQFLAGS) \
    $(wildcard include/config/IRQSOFF_TRACER) \
    $(wildcard include/config/PREEMPT_TRACER) \
    $(wildcard include/config/DEBUG_IRQFLAGS) \
    $(wildcard include/config/TRACE_IRQFLAGS_SUPPORT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/irqflags.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/ptrace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/ptrace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/sve_context.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bottom_half.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/lockdep.h \
    $(wildcard include/config/DEBUG_LOCKING_API_SELFTESTS) \
  arch/arm64/include/generated/asm/mmiowb.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/mmiowb.h \
    $(wildcard include/config/MMIOWB) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/spinlock.h \
  arch/arm64/include/generated/asm/qspinlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/qspinlock.h \
  arch/arm64/include/generated/asm/qrwlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/qrwlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/processor.h \
    $(wildcard include/config/KUSER_HELPERS) \
    $(wildcard include/config/ARM64_FORCE_52BIT) \
    $(wildcard include/config/HAVE_HW_BREAKPOINT) \
    $(wildcard include/config/ARM64_PTR_AUTH_KERNEL) \
    $(wildcard include/config/ARM64_TAGGED_ADDR_ABI) \
    $(wildcard include/config/GCC_PLUGIN_STACKLEAK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/android_vendor.h \
    $(wildcard include/config/ANDROID_VENDOR_OEM_DATA) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/android_kabi.h \
    $(wildcard include/config/ANDROID_KABI_RESERVE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/processor.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/vdso/processor.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/hw_breakpoint.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/virt.h \
    $(wildcard include/config/KVM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/sections.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/sections.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/kasan.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mte-kasan.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/pgtable-types.h \
    $(wildcard include/config/PGTABLE_LEVELS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/pgtable-nopud.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/pgtable-nop4d.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/pgtable-hwdef.h \
    $(wildcard include/config/ARM64_CONT_PTE_SHIFT) \
    $(wildcard include/config/ARM64_CONT_PMD_SHIFT) \
    $(wildcard include/config/ARM64_VA_BITS_52) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/pointer_auth.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/prctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/random.h \
    $(wildcard include/config/ARCH_RANDOM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/once.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/random.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ioctl.h \
  arch/arm64/include/generated/uapi/asm/ioctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/ioctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/ioctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irqnr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/irqnr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/prandom.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/percpu.h \
    $(wildcard include/config/NEED_PER_CPU_EMBED_FIRST_CHUNK) \
    $(wildcard include/config/NEED_PER_CPU_PAGE_FIRST_CHUNK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/siphash.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/archrandom.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/arm-smccc.h \
    $(wildcard include/config/ARM64) \
    $(wildcard include/config/HAVE_ARM_SMCCC) \
    $(wildcard include/config/ARM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/spectre.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/fpsimd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/sigcontext.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rwlock.h \
    $(wildcard include/config/PREEMPT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/spinlock_api_smp.h \
    $(wildcard include/config/INLINE_SPIN_LOCK) \
    $(wildcard include/config/INLINE_SPIN_LOCK_BH) \
    $(wildcard include/config/INLINE_SPIN_LOCK_IRQ) \
    $(wildcard include/config/INLINE_SPIN_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_SPIN_TRYLOCK) \
    $(wildcard include/config/INLINE_SPIN_TRYLOCK_BH) \
    $(wildcard include/config/UNINLINE_SPIN_UNLOCK) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_BH) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_SPIN_UNLOCK_IRQRESTORE) \
    $(wildcard include/config/GENERIC_LOCKBREAK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rwlock_api_smp.h \
    $(wildcard include/config/INLINE_READ_LOCK) \
    $(wildcard include/config/INLINE_WRITE_LOCK) \
    $(wildcard include/config/INLINE_READ_LOCK_BH) \
    $(wildcard include/config/INLINE_WRITE_LOCK_BH) \
    $(wildcard include/config/INLINE_READ_LOCK_IRQ) \
    $(wildcard include/config/INLINE_WRITE_LOCK_IRQ) \
    $(wildcard include/config/INLINE_READ_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_WRITE_LOCK_IRQSAVE) \
    $(wildcard include/config/INLINE_READ_TRYLOCK) \
    $(wildcard include/config/INLINE_WRITE_TRYLOCK) \
    $(wildcard include/config/INLINE_READ_UNLOCK) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK) \
    $(wildcard include/config/INLINE_READ_UNLOCK_BH) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_BH) \
    $(wildcard include/config/INLINE_READ_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_IRQ) \
    $(wildcard include/config/INLINE_READ_UNLOCK_IRQRESTORE) \
    $(wildcard include/config/INLINE_WRITE_UNLOCK_IRQRESTORE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/wait.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kdev_t.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/kdev_t.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dcache.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rculist.h \
    $(wildcard include/config/PROVE_RCU_LIST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcupdate.h \
    $(wildcard include/config/PREEMPT_RCU) \
    $(wildcard include/config/TINY_RCU) \
    $(wildcard include/config/RCU_LAZY) \
    $(wildcard include/config/TASKS_RCU_GENERIC) \
    $(wildcard include/config/RCU_STALL_COMMON) \
    $(wildcard include/config/NO_HZ_FULL) \
    $(wildcard include/config/RCU_NOCB_CPU) \
    $(wildcard include/config/TASKS_RCU) \
    $(wildcard include/config/TASKS_TRACE_RCU) \
    $(wildcard include/config/TASKS_RUDE_RCU) \
    $(wildcard include/config/TREE_RCU) \
    $(wildcard include/config/DEBUG_OBJECTS_RCU_HEAD) \
    $(wildcard include/config/PROVE_RCU) \
    $(wildcard include/config/ARCH_WEAK_RELEASE_ACQUIRE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcutree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rculist_bl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/list_bl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bit_spinlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/seqlock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mutex.h \
    $(wildcard include/config/MUTEX_SPIN_ON_OWNER) \
    $(wildcard include/config/DEBUG_MUTEXES) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/osq_lock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/debug_locks.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ww_mutex.h \
    $(wildcard include/config/DEBUG_RT_MUTEXES) \
    $(wildcard include/config/DEBUG_WW_MUTEX_SLOWPATH) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rtmutex.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rbtree_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/lockref.h \
    $(wildcard include/config/ARCH_USE_CMPXCHG_LOCKREF) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/generated/bounds.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stringhash.h \
    $(wildcard include/config/DCACHE_WORD_ACCESS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hash.h \
    $(wildcard include/config/HAVE_ARCH_HASH) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/path.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/stat.h \
  arch/arm64/include/generated/uapi/asm/stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/compat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/compat.h \
    $(wildcard include/config/COMPAT_FOR_U64_ALIGNMENT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched.h \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING_NATIVE) \
    $(wildcard include/config/SCHED_INFO) \
    $(wildcard include/config/SCHEDSTATS) \
    $(wildcard include/config/FAIR_GROUP_SCHED) \
    $(wildcard include/config/RT_GROUP_SCHED) \
    $(wildcard include/config/RT_MUTEXES) \
    $(wildcard include/config/UCLAMP_TASK) \
    $(wildcard include/config/UCLAMP_BUCKETS_COUNT) \
    $(wildcard include/config/KMAP_LOCAL) \
    $(wildcard include/config/SCHED_CORE) \
    $(wildcard include/config/CGROUP_SCHED) \
    $(wildcard include/config/BLK_DEV_IO_TRACE) \
    $(wildcard include/config/PSI) \
    $(wildcard include/config/MEMCG) \
    $(wildcard include/config/LRU_GEN) \
    $(wildcard include/config/COMPAT_BRK) \
    $(wildcard include/config/CGROUPS) \
    $(wildcard include/config/BLK_CGROUP) \
    $(wildcard include/config/PAGE_OWNER) \
    $(wildcard include/config/EVENTFD) \
    $(wildcard include/config/STACKPROTECTOR) \
    $(wildcard include/config/ARCH_HAS_SCALED_CPUTIME) \
    $(wildcard include/config/CPU_FREQ_TIMES) \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING_GEN) \
    $(wildcard include/config/POSIX_CPUTIMERS) \
    $(wildcard include/config/POSIX_CPU_TIMERS_TASK_WORK) \
    $(wildcard include/config/KEYS) \
    $(wildcard include/config/SYSVIPC) \
    $(wildcard include/config/DETECT_HUNG_TASK) \
    $(wildcard include/config/IO_URING) \
    $(wildcard include/config/AUDIT) \
    $(wildcard include/config/AUDITSYSCALL) \
    $(wildcard include/config/UBSAN) \
    $(wildcard include/config/UBSAN_TRAP) \
    $(wildcard include/config/COMPACTION) \
    $(wildcard include/config/TASK_XACCT) \
    $(wildcard include/config/CPUSETS) \
    $(wildcard include/config/X86_CPU_RESCTRL) \
    $(wildcard include/config/FUTEX) \
    $(wildcard include/config/PERF_EVENTS) \
    $(wildcard include/config/NUMA) \
    $(wildcard include/config/NUMA_BALANCING) \
    $(wildcard include/config/RSEQ) \
    $(wildcard include/config/TASK_DELAY_ACCT) \
    $(wildcard include/config/FAULT_INJECTION) \
    $(wildcard include/config/LATENCYTOP) \
    $(wildcard include/config/FUNCTION_GRAPH_TRACER) \
    $(wildcard include/config/UPROBES) \
    $(wildcard include/config/BCACHE) \
    $(wildcard include/config/LIVEPATCH) \
    $(wildcard include/config/BPF_SYSCALL) \
    $(wildcard include/config/X86_MCE) \
    $(wildcard include/config/KRETPROBES) \
    $(wildcard include/config/ARCH_HAS_PARANOID_L1D_FLUSH) \
    $(wildcard include/config/RT_SOFTINT_OPTIMIZATION) \
    $(wildcard include/config/ARCH_TASK_STRUCT_ON_STACK) \
    $(wildcard include/config/DEBUG_RSEQ) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sched.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pid.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/refcount.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sem.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sem.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ipc.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/uidgid.h \
    $(wildcard include/config/MULTIUSER) \
    $(wildcard include/config/USER_NS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/highuid.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rhashtable-types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/workqueue.h \
    $(wildcard include/config/DEBUG_OBJECTS_WORK) \
    $(wildcard include/config/FREEZER) \
    $(wildcard include/config/SYSFS) \
    $(wildcard include/config/WQ_WATCHDOG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/timer.h \
    $(wildcard include/config/DEBUG_OBJECTS_TIMERS) \
    $(wildcard include/config/NO_HZ_COMMON) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ktime.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/jiffies.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/jiffies.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/generated/timeconst.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/ktime.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/timekeeping.h \
    $(wildcard include/config/GENERIC_CMOS_UPDATE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/clocksource_ids.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/debugobjects.h \
    $(wildcard include/config/DEBUG_OBJECTS) \
    $(wildcard include/config/DEBUG_OBJECTS_FREE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ipc.h \
  arch/arm64/include/generated/uapi/asm/ipcbuf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/ipcbuf.h \
  arch/arm64/include/generated/uapi/asm/sembuf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/sembuf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/shm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/page.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/personality.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/personality.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/getorder.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/shm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/hugetlb_encode.h \
  arch/arm64/include/generated/uapi/asm/shmbuf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/shmbuf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/shmparam.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/shmparam.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/plist.h \
    $(wildcard include/config/DEBUG_PLIST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hrtimer.h \
    $(wildcard include/config/HIGH_RES_TIMERS) \
    $(wildcard include/config/TIME_LOW_RES) \
    $(wildcard include/config/TIMERFD) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hrtimer_defs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rbtree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/timerqueue.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/seccomp.h \
    $(wildcard include/config/SECCOMP) \
    $(wildcard include/config/HAVE_ARCH_SECCOMP_FILTER) \
    $(wildcard include/config/SECCOMP_FILTER) \
    $(wildcard include/config/CHECKPOINT_RESTORE) \
    $(wildcard include/config/SECCOMP_CACHE_DEBUG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/seccomp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/seccomp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/unistd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/unistd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/unistd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/seccomp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/unistd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/nodemask.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/numa.h \
    $(wildcard include/config/NODES_SHIFT) \
    $(wildcard include/config/NUMA_KEEP_MEMINFO) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/resource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/resource.h \
  arch/arm64/include/generated/uapi/asm/resource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/resource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/resource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/latencytop.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/prio.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/signal_types.h \
    $(wildcard include/config/OLD_SIGACTION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/signal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/signal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/signal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/signal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/signal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/signal-defs.h \
  arch/arm64/include/generated/uapi/asm/siginfo.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/siginfo.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/syscall_user_dispatch.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mm_types_task.h \
    $(wildcard include/config/ARCH_WANT_BATCHED_UNMAP_TLB_FLUSH) \
    $(wildcard include/config/SPLIT_PTLOCK_CPUS) \
    $(wildcard include/config/ARCH_ENABLE_SPLIT_PMD_PTLOCK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/task_io_accounting.h \
    $(wildcard include/config/TASK_IO_ACCOUNTING) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/posix-timers.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/alarmtimer.h \
    $(wildcard include/config/RTC_CLASS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/task_work.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/rseq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kcsan.h \
  arch/arm64/include/generated/asm/kmap_size.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/kmap_size.h \
    $(wildcard include/config/DEBUG_KMAP_LOCAL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/task_stack.h \
    $(wildcard include/config/STACK_GROWSUP) \
    $(wildcard include/config/DEBUG_STACK_USAGE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/magic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kasan.h \
    $(wildcard include/config/KASAN_STACK) \
    $(wildcard include/config/KASAN_VMALLOC) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/list_lru.h \
    $(wildcard include/config/MEMCG_KMEM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/shrinker.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/radix-tree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/xarray.h \
    $(wildcard include/config/XARRAY_MULTI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/gfp.h \
    $(wildcard include/config/CMA) \
    $(wildcard include/config/ZONE_DMA) \
    $(wildcard include/config/ZONE_DMA32) \
    $(wildcard include/config/ZONE_DEVICE) \
    $(wildcard include/config/PM_SLEEP) \
    $(wildcard include/config/CONTIG_ALLOC) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mmzone.h \
    $(wildcard include/config/FORCE_MAX_ZONEORDER) \
    $(wildcard include/config/MEMORY_ISOLATION) \
    $(wildcard include/config/SWAP) \
    $(wildcard include/config/LRU_GEN_STATS) \
    $(wildcard include/config/MEMORY_HOTPLUG) \
    $(wildcard include/config/PAGE_EXTENSION) \
    $(wildcard include/config/DEFERRED_STRUCT_PAGE_INIT) \
    $(wildcard include/config/HAVE_MEMORYLESS_NODES) \
    $(wildcard include/config/SPARSEMEM_EXTREME) \
    $(wildcard include/config/HAVE_ARCH_PFN_VALID) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pageblock-flags.h \
    $(wildcard include/config/HUGETLB_PAGE) \
    $(wildcard include/config/HUGETLB_PAGE_SIZE_VARIABLE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/page-flags-layout.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/sparsemem.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mm_types.h \
    $(wildcard include/config/HAVE_ALIGNED_STRUCT_PAGE) \
    $(wildcard include/config/USERFAULTFD) \
    $(wildcard include/config/SPECULATIVE_PAGE_FAULT) \
    $(wildcard include/config/HAVE_ARCH_COMPAT_MMAP_BASES) \
    $(wildcard include/config/MEMBARRIER) \
    $(wildcard include/config/AIO) \
    $(wildcard include/config/MMU_NOTIFIER) \
    $(wildcard include/config/IOMMU_SUPPORT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/auxvec.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/auxvec.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/auxvec.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kref.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rwsem.h \
    $(wildcard include/config/RWSEM_SPIN_ON_OWNER) \
    $(wildcard include/config/DEBUG_RWSEMS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/completion.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/swait.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/uprobes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/uprobes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/debug-monitors.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/esr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/probes.h \
    $(wildcard include/config/KPROBES) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mmu.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/page-flags.h \
    $(wildcard include/config/ARCH_USES_PG_UNCACHED) \
    $(wildcard include/config/MEMORY_FAILURE) \
    $(wildcard include/config/PAGE_IDLE_FLAG) \
    $(wildcard include/config/THP_SWAP) \
    $(wildcard include/config/KSM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/local_lock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/local_lock_internal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/memory_hotplug.h \
    $(wildcard include/config/ARCH_HAS_ADD_PAGES) \
    $(wildcard include/config/HAVE_ARCH_NODEDATA_EXTENSION) \
    $(wildcard include/config/MEMORY_HOTREMOVE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/notifier.h \
    $(wildcard include/config/TREE_SRCU) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/srcu.h \
    $(wildcard include/config/TINY_SRCU) \
    $(wildcard include/config/SRCU) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcu_segcblist.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/srcutree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcu_node_tree.h \
    $(wildcard include/config/RCU_FANOUT) \
    $(wildcard include/config/RCU_FANOUT_LEAF) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/topology.h \
    $(wildcard include/config/USE_PERCPU_NUMA_NODE_ID) \
    $(wildcard include/config/SCHED_SMT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/arch_topology.h \
    $(wildcard include/config/GENERIC_ARCH_TOPOLOGY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/topology.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/topology.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/mm.h \
    $(wildcard include/config/ARCH_HAS_MEMBARRIER_CALLBACKS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sync_core.h \
    $(wildcard include/config/ARCH_HAS_SYNC_CORE_BEFORE_USERMODE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/capability.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/capability.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/semaphore.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/fcntl.h \
    $(wildcard include/config/ARCH_32BIT_OFF_T) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/fcntl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/fcntl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/fcntl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/openat2.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/migrate_mode.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/percpu-rwsem.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcuwait.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/signal.h \
    $(wildcard include/config/SCHED_AUTOGROUP) \
    $(wildcard include/config/BSD_PROCESS_ACCT) \
    $(wildcard include/config/TASKSTATS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/signal.h \
    $(wildcard include/config/PROC_FS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/jobctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/task.h \
    $(wildcard include/config/HAVE_EXIT_THREAD) \
    $(wildcard include/config/ARCH_WANTS_DYNAMIC_TASK_STRUCT) \
    $(wildcard include/config/HAVE_ARCH_THREAD_STRUCT_WHITELIST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/uaccess.h \
    $(wildcard include/config/SET_FS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/fault-inject-usercopy.h \
    $(wildcard include/config/FAULT_INJECTION_USERCOPY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/uaccess.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/kernel-pgtable.h \
    $(wildcard include/config/RANDOMIZE_BASE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mte.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bitfield.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/extable.h \
    $(wildcard include/config/BPF_JIT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cred.h \
    $(wildcard include/config/DEBUG_CREDENTIALS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/key.h \
    $(wildcard include/config/KEY_NOTIFICATIONS) \
    $(wildcard include/config/NET) \
    $(wildcard include/config/SYSCTL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sysctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sysctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/assoc_array.h \
    $(wildcard include/config/ASSOCIATIVE_ARRAY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/user.h \
    $(wildcard include/config/WATCH_QUEUE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/percpu_counter.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ratelimit.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcu_sync.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/delayed_call.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/uuid.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/uuid.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/errseq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ioprio.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/rt.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/iocontext.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ioprio.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/fs_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mount.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mnt_idmapping.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/fs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/quota.h \
    $(wildcard include/config/QUOTA_NETLINK_INTERFACE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/dqblk_xfs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dqblk_v1.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dqblk_v2.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dqblk_qtree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/projid.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/quota.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/nfs_fs_i.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mm.h \
    $(wildcard include/config/HAVE_ARCH_MMAP_RND_BITS) \
    $(wildcard include/config/HAVE_ARCH_MMAP_RND_COMPAT_BITS) \
    $(wildcard include/config/DEBUG_INFO_BTF) \
    $(wildcard include/config/MEM_SOFT_DIRTY) \
    $(wildcard include/config/ARCH_USES_HIGH_VMA_FLAGS) \
    $(wildcard include/config/ARCH_HAS_PKEYS) \
    $(wildcard include/config/PPC) \
    $(wildcard include/config/X86) \
    $(wildcard include/config/PARISC) \
    $(wildcard include/config/IA64) \
    $(wildcard include/config/SPARC64) \
    $(wildcard include/config/HAVE_ARCH_USERFAULTFD_MINOR) \
    $(wildcard include/config/SHMEM) \
    $(wildcard include/config/DEV_PAGEMAP_OPS) \
    $(wildcard include/config/DEVICE_PRIVATE) \
    $(wildcard include/config/PCI_P2PDMA) \
    $(wildcard include/config/ARCH_HAS_PTE_SPECIAL) \
    $(wildcard include/config/ARCH_HAS_PTE_DEVMAP) \
    $(wildcard include/config/DEBUG_VM_RB) \
    $(wildcard include/config/PAGE_POISONING) \
    $(wildcard include/config/INIT_ON_ALLOC_DEFAULT_ON) \
    $(wildcard include/config/INIT_ON_FREE_DEFAULT_ON) \
    $(wildcard include/config/DEBUG_PAGEALLOC) \
    $(wildcard include/config/HUGETLBFS) \
    $(wildcard include/config/MAPPING_DIRTY_HELPERS) \
    $(wildcard include/config/ANON_VMA_NAME) \
    $(wildcard include/config/CONT_PTE_HUGEPAGE_DEBUG) \
    $(wildcard include/config/CONT_PTE_FAULT_AROUND) \
    $(wildcard include/config/CONT_PTE_HUGEPAGE_ANON_DEBUG) \
    $(wildcard include/config/POOL_ASYNC_RECLAIM) \
    $(wildcard include/config/REUSE_SWP_ACCOUNT_DEBUG) \
    $(wildcard include/config/MAPPED_WALK_MIDDLE_CONT_PTE_DEBUG) \
    $(wildcard include/config/NON_SPF_FAULT_RETRY_DEBUG) \
    $(wildcard include/config/CONT_PTE_FILE_HUGEPAGE_DISABLE) \
    $(wildcard include/config/CHP_SPECIAL_PROCESS_BLACKLIST_ENABLE) \
    $(wildcard include/config/CONT_PTE_HUGEPAGE_LRU) \
    $(wildcard include/config/POOL_DIRECT_RECLAIM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mmap_lock.h \
    $(wildcard include/config/SPECULATIVE_PAGE_FAULT_STATS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/tracepoint-defs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vm_event.h \
    $(wildcard include/config/VM_EVENT_COUNTERS) \
    $(wildcard include/config/DEBUG_TLBFLUSH) \
    $(wildcard include/config/DEBUG_VM_VMACACHE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vm_event_item.h \
    $(wildcard include/config/HAVE_ARCH_TRANSPARENT_HUGEPAGE_PUD) \
    $(wildcard include/config/MEMORY_BALLOON) \
    $(wildcard include/config/BALLOON_COMPACTION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/range.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/percpu-refcount.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/page_ext.h \
    $(wildcard include/config/PAGE_PINNER) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stacktrace.h \
    $(wildcard include/config/STACKTRACE) \
    $(wildcard include/config/ARCH_STACKWALK) \
    $(wildcard include/config/HAVE_RELIABLE_STACKTRACE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stackdepot.h \
    $(wildcard include/config/STACKDEPOT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/page_ref.h \
    $(wildcard include/config/DEBUG_PAGE_REF) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/memremap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ioport.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pgtable.h \
    $(wildcard include/config/HIGHPTE) \
    $(wildcard include/config/ARCH_HAS_NONLEAF_PMD_YOUNG) \
    $(wildcard include/config/GUP_GET_PTE_LOW_HIGH) \
    $(wildcard include/config/HAVE_ARCH_SOFT_DIRTY) \
    $(wildcard include/config/ARCH_ENABLE_THP_MIGRATION) \
    $(wildcard include/config/HAVE_ARCH_HUGE_VMAP) \
    $(wildcard include/config/X86_ESPFIX64) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/pgtable.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/proc-fns.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/pgtable-prot.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/tlbflush.h \
    $(wildcard include/config/ARM64_WORKAROUND_REPEAT_TLBI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/fixmap.h \
    $(wildcard include/config/ACPI_APEI_GHES) \
    $(wildcard include/config/ARM_SDE_INTERFACE) \
    $(wildcard include/config/UNMAP_KERNEL_AT_EL0) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/boot.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/fixmap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/pgtable_uffd.h \
    $(wildcard include/config/HAVE_ARCH_USERFAULTFD_WP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/huge_mm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/coredump.h \
    $(wildcard include/config/CORE_DUMP_DEFAULT_ELF_HEADERS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vmstat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hardirq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/context_tracking_state.h \
    $(wildcard include/config/CONTEXT_TRACKING) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ftrace_irq.h \
    $(wildcard include/config/HWLAT_TRACER) \
    $(wildcard include/config/OSNOISE_TRACER) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vtime.h \
    $(wildcard include/config/VIRT_CPU_ACCOUNTING) \
    $(wildcard include/config/IRQ_TIME_ACCOUNTING) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/hardirq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/irq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/irq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/kvm_arm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/hardirq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irq.h \
    $(wildcard include/config/GENERIC_IRQ_EFFECTIVE_AFF_MASK) \
    $(wildcard include/config/GENERIC_IRQ_IPI) \
    $(wildcard include/config/IRQ_DOMAIN_HIERARCHY) \
    $(wildcard include/config/GENERIC_IRQ_MIGRATION) \
    $(wildcard include/config/GENERIC_PENDING_IRQ) \
    $(wildcard include/config/HARDIRQS_SW_RESEND) \
    $(wildcard include/config/GENERIC_IRQ_LEGACY) \
    $(wildcard include/config/GENERIC_IRQ_MULTI_HANDLER) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irqhandler.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irqreturn.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/io.h \
    $(wildcard include/config/HAS_IOPORT_MAP) \
    $(wildcard include/config/PCI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/io.h \
  arch/arm64/include/generated/asm/early_ioremap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/early_ioremap.h \
    $(wildcard include/config/GENERIC_EARLY_IOREMAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/io.h \
    $(wildcard include/config/GENERIC_IOMAP) \
    $(wildcard include/config/TRACE_MMIO_ACCESS) \
    $(wildcard include/config/GENERIC_IOREMAP) \
    $(wildcard include/config/VIRT_TO_BUS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/pci_iomap.h \
    $(wildcard include/config/NO_GENERIC_PCI_IOPORT_MAP) \
    $(wildcard include/config/GENERIC_PCI_IOMAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/logic_pio.h \
    $(wildcard include/config/INDIRECT_PIO) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/fwnode.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vmalloc.h \
    $(wildcard include/config/HAVE_ARCH_HUGE_VMALLOC) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/vmalloc.h \
    $(wildcard include/config/PTDUMP_DEBUGFS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/slab.h \
    $(wildcard include/config/DEBUG_SLAB) \
    $(wildcard include/config/FAILSLAB) \
    $(wildcard include/config/HAVE_HARDENED_USERCOPY_ALLOCATOR) \
    $(wildcard include/config/SLAB) \
    $(wildcard include/config/SLUB) \
    $(wildcard include/config/SLOB) \
    $(wildcard include/config/CC_IS_GCC) \
    $(wildcard include/config/CLANG_VERSION) \
  arch/arm64/include/generated/asm/irq_regs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/irq_regs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irqdesc.h \
    $(wildcard include/config/GENERIC_IRQ_DEBUGFS) \
    $(wildcard include/config/SPARSE_IRQ) \
    $(wildcard include/config/IRQ_DOMAIN) \
    $(wildcard include/config/HANDLE_DOMAIN_IRQ) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kobject.h \
    $(wildcard include/config/UEVENT_HELPER) \
    $(wildcard include/config/DEBUG_KOBJECT_RELEASE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sysfs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kernfs.h \
    $(wildcard include/config/KERNFS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/idr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kobject_ns.h \
  arch/arm64/include/generated/asm/hw_irq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/hw_irq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/cacheflush.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kgdb.h \
    $(wildcard include/config/HAVE_ARCH_KGDB) \
    $(wildcard include/config/KGDB) \
    $(wildcard include/config/SERIAL_KGDB_NMI) \
    $(wildcard include/config/KGDB_HONOUR_BLOCKLIST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kprobes.h \
    $(wildcard include/config/KPROBES_SANITY_TEST) \
    $(wildcard include/config/OPTPROBES) \
    $(wildcard include/config/KPROBES_ON_FTRACE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ftrace.h \
    $(wildcard include/config/FUNCTION_TRACER) \
    $(wildcard include/config/DYNAMIC_FTRACE) \
    $(wildcard include/config/HAVE_DYNAMIC_FTRACE_WITH_ARGS) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_REGS) \
    $(wildcard include/config/DYNAMIC_FTRACE_WITH_DIRECT_CALLS) \
    $(wildcard include/config/HAVE_DYNAMIC_FTRACE_WITH_DIRECT_CALLS) \
    $(wildcard include/config/STACK_TRACER) \
    $(wildcard include/config/FRAME_POINTER) \
    $(wildcard include/config/FUNCTION_PROFILER) \
    $(wildcard include/config/FTRACE_SYSCALLS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/trace_recursion.h \
    $(wildcard include/config/FTRACE_RECORD_RECURSION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/interrupt.h \
    $(wildcard include/config/IRQ_FORCED_THREADING) \
    $(wildcard include/config/GENERIC_IRQ_PROBE) \
    $(wildcard include/config/IRQ_TIMINGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/trace_clock.h \
  arch/arm64/include/generated/asm/trace_clock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/trace_clock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kallsyms.h \
    $(wildcard include/config/KALLSYMS_ALL) \
    $(wildcard include/config/KALLSYMS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/buildid.h \
    $(wildcard include/config/STACKTRACE_BUILD_ID) \
    $(wildcard include/config/CRASH_CORE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/module.h \
    $(wildcard include/config/MODULES_TREE_LOOKUP) \
    $(wildcard include/config/BPF_EVENTS) \
    $(wildcard include/config/DEBUG_INFO_BTF_MODULES) \
    $(wildcard include/config/EVENT_TRACING) \
    $(wildcard include/config/MODULE_UNLOAD) \
    $(wildcard include/config/MITIGATION_ITS) \
    $(wildcard include/config/CONSTRUCTORS) \
    $(wildcard include/config/FUNCTION_ERROR_INJECTION) \
    $(wildcard include/config/RETPOLINE) \
    $(wildcard include/config/MODULE_SIG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kmod.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/umh.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/elf.h \
    $(wildcard include/config/ARCH_USE_GNU_PROPERTY) \
    $(wildcard include/config/ARCH_HAVE_ELF_PROT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/elf.h \
    $(wildcard include/config/COMPAT_VDSO) \
  arch/arm64/include/generated/asm/user.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/user.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/elf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/elf-em.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/moduleparam.h \
    $(wildcard include/config/ALPHA) \
    $(wildcard include/config/PPC64) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rbtree_latch.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/error-injection.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/error-injection.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cfi.h \
    $(wildcard include/config/CFI_CLANG_SHADOW) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/module.h \
    $(wildcard include/config/ARM64_MODULE_PLTS) \
    $(wildcard include/config/ARM64_ERRATUM_843419) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/module.h \
    $(wildcard include/config/HAVE_MOD_ARCH_SPECIFIC) \
    $(wildcard include/config/MODULES_USE_ELF_REL) \
    $(wildcard include/config/MODULES_USE_ELF_RELA) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ptrace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pid_namespace.h \
    $(wildcard include/config/PID_NS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/nsproxy.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ns_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ptrace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/ftrace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/compat.h \
    $(wildcard include/config/ARCH_HAS_SYSCALL_WRAPPER) \
    $(wildcard include/config/X86_X32_ABI) \
    $(wildcard include/config/COMPAT_OLD_SIGACTION) \
    $(wildcard include/config/ODD_RT_SIGACTION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/socket.h \
  arch/arm64/include/generated/uapi/asm/socket.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/socket.h \
  arch/arm64/include/generated/uapi/asm/sockios.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/sockios.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sockios.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/uio.h \
    $(wildcard include/config/ARCH_HAS_COPY_MC) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/uio.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/socket.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/libc-compat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/hdlc/ioctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/aio_abi.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/syscall_wrapper.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/freelist.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/kprobes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/kprobes.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/kgdb.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/cacheflush.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/highmem-internal.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/net.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sockptr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/net.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/textsearch.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/checksum.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/checksum.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/in6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/in6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/checksum.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dma-mapping.h \
    $(wildcard include/config/DMA_API_DEBUG) \
    $(wildcard include/config/HAS_DMA) \
    $(wildcard include/config/NEED_DMA_MAP_STATE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/device.h \
    $(wildcard include/config/ENERGY_MODEL) \
    $(wildcard include/config/GENERIC_MSI_IRQ_DOMAIN) \
    $(wildcard include/config/PINCTRL) \
    $(wildcard include/config/GENERIC_MSI_IRQ) \
    $(wildcard include/config/DMA_OPS) \
    $(wildcard include/config/DMA_DECLARE_COHERENT) \
    $(wildcard include/config/DMA_CMA) \
    $(wildcard include/config/SWIOTLB) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_DEVICE) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_CPU) \
    $(wildcard include/config/ARCH_HAS_SYNC_DMA_FOR_CPU_ALL) \
    $(wildcard include/config/DMA_OPS_BYPASS) \
    $(wildcard include/config/PM) \
    $(wildcard include/config/OF) \
    $(wildcard include/config/DEVTMPFS) \
    $(wildcard include/config/SYSFS_DEPRECATED) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dev_printk.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/energy_model.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/cpufreq.h \
    $(wildcard include/config/CPU_FREQ) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/topology.h \
    $(wildcard include/config/SCHED_DEBUG) \
    $(wildcard include/config/SCHED_MC) \
    $(wildcard include/config/CPU_FREQ_GOV_SCHEDUTIL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/idle.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/sd_flags.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/klist.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pm.h \
    $(wildcard include/config/VT_CONSOLE_SLEEP) \
    $(wildcard include/config/PM_CLK) \
    $(wildcard include/config/PM_GENERIC_DOMAINS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/device/bus.h \
    $(wildcard include/config/ACPI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/device/class.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/device/driver.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/device.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pm_wakeup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dma-direction.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/scatterlist.h \
    $(wildcard include/config/NEED_SG_DMA_LENGTH) \
    $(wildcard include/config/DEBUG_SG) \
    $(wildcard include/config/SGL_ALLOC) \
    $(wildcard include/config/ARCH_NO_SG_CHAIN) \
    $(wildcard include/config/SG_POOL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mem_encrypt.h \
    $(wildcard include/config/ARCH_HAS_MEM_ENCRYPT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mem_encrypt.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netdev_features.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/clock.h \
    $(wildcard include/config/HAVE_UNSTABLE_SCHED_CLOCK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/flow_dissector.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_ether.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/splice.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pipe_fs_i.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_packet.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/flow.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/page_pool.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ptr_ring.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter/nf_conntrack_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter/nf_conntrack_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/in.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/in.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter_defs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netdevice.h \
    $(wildcard include/config/DCB) \
    $(wildcard include/config/HYPERV_NET) \
    $(wildcard include/config/WLAN) \
    $(wildcard include/config/AX25) \
    $(wildcard include/config/MAC80211_MESH) \
    $(wildcard include/config/NET_IPIP) \
    $(wildcard include/config/NET_IPGRE) \
    $(wildcard include/config/IPV6_SIT) \
    $(wildcard include/config/IPV6_TUNNEL) \
    $(wildcard include/config/RPS) \
    $(wildcard include/config/NETPOLL) \
    $(wildcard include/config/XDP_SOCKETS) \
    $(wildcard include/config/BQL) \
    $(wildcard include/config/RFS_ACCEL) \
    $(wildcard include/config/FCOE) \
    $(wildcard include/config/XFRM_OFFLOAD) \
    $(wildcard include/config/NET_POLL_CONTROLLER) \
    $(wildcard include/config/LIBFCOE) \
    $(wildcard include/config/WIRELESS_EXT) \
    $(wildcard include/config/VLAN_8021Q) \
    $(wildcard include/config/NET_DSA) \
    $(wildcard include/config/TIPC) \
    $(wildcard include/config/IRDA) \
    $(wildcard include/config/ATALK) \
    $(wildcard include/config/MPLS_ROUTING) \
    $(wildcard include/config/MCTP) \
    $(wildcard include/config/NETFILTER_INGRESS) \
    $(wildcard include/config/PCPU_DEV_REFCNT) \
    $(wildcard include/config/GARP) \
    $(wildcard include/config/MRP) \
    $(wildcard include/config/CGROUP_NET_PRIO) \
    $(wildcard include/config/MACSEC) \
    $(wildcard include/config/NET_FLOW_LIMIT) \
    $(wildcard include/config/ETHTOOL_NETLINK) \
    $(wildcard include/config/NET_L3_MASTER_DEV) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/delay.h \
  arch/arm64/include/generated/asm/delay.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/delay.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/prefetch.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dynamic_queue_limits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/net_namespace.h \
    $(wildcard include/config/NF_FLOW_TABLE) \
    $(wildcard include/config/IEEE802154_6LOWPAN) \
    $(wildcard include/config/IP_SCTP) \
    $(wildcard include/config/WEXT_CORE) \
    $(wildcard include/config/MPLS) \
    $(wildcard include/config/CAN) \
    $(wildcard include/config/CRYPTO_USER) \
    $(wildcard include/config/SMC) \
    $(wildcard include/config/NET_NS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/core.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/mib.h \
    $(wildcard include/config/XFRM_STATISTICS) \
    $(wildcard include/config/TLS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/snmp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/snmp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/u64_stats_sync.h \
  arch/arm64/include/generated/asm/local64.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/local64.h \
  arch/arm64/include/generated/asm/local.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/local.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/unix.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/packet.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/ipv4.h \
    $(wildcard include/config/IP_MULTIPLE_TABLES) \
    $(wildcard include/config/IP_ROUTE_CLASSID) \
    $(wildcard include/config/IP_MROUTE) \
    $(wildcard include/config/IP_MROUTE_MULTIPLE_TABLES) \
    $(wildcard include/config/IP_ROUTE_MULTIPATH) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_frag.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/ipv6.h \
    $(wildcard include/config/IPV6_MULTIPLE_TABLES) \
    $(wildcard include/config/IPV6_SUBTREES) \
    $(wildcard include/config/IPV6_MROUTE) \
    $(wildcard include/config/IPV6_MROUTE_MULTIPLE_TABLES) \
    $(wildcard include/config/NF_DEFRAG_IPV6) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/dst_ops.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/icmpv6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/nexthop.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/ieee802154_6lowpan.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/sctp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/netfilter.h \
    $(wildcard include/config/NF_DEFRAG_IPV4) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/conntrack.h \
    $(wildcard include/config/NF_CT_PROTO_DCCP) \
    $(wildcard include/config/NF_CT_PROTO_SCTP) \
    $(wildcard include/config/NF_CT_PROTO_GRE) \
    $(wildcard include/config/NF_CONNTRACK_EVENTS) \
    $(wildcard include/config/NF_CONNTRACK_LABELS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/list_nulls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter/nf_conntrack_tcp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter/nf_conntrack_tcp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter/nf_conntrack_dccp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter/nf_conntrack_tuple_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter/nf_conntrack_sctp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter/nf_conntrack_sctp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/nftables.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/xfrm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/xfrm.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/mpls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/can.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/xdp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/smc.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/bpf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bpf-netns.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/bpf.h \
    $(wildcard include/config/CGROUP_BPF) \
    $(wildcard include/config/BPF_LIRC_MODE2) \
    $(wildcard include/config/EFFICIENT_UNALIGNED_ACCESS) \
    $(wildcard include/config/CGROUP_NET_CLASSID) \
    $(wildcard include/config/BPF_KPROBE_OVERRIDE) \
    $(wildcard include/config/SOCK_CGROUP_DATA) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/bpf_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/mctp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/seq_file_net.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/seq_file.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netprio_cgroup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cgroup.h \
    $(wildcard include/config/CGROUP_CPUACCT) \
    $(wildcard include/config/CGROUP_DATA) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/cgroupstats.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/taskstats.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/user_namespace.h \
    $(wildcard include/config/INOTIFY_USER) \
    $(wildcard include/config/FANOTIFY) \
    $(wildcard include/config/PERSISTENT_KEYRINGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kernel_stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cgroup-defs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bpf-cgroup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bpf.h \
    $(wildcard include/config/BPF_JIT_ALWAYS_ON) \
    $(wildcard include/config/INET) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/file.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bpfptr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bpf_types.h \
    $(wildcard include/config/BPF_LSM) \
    $(wildcard include/config/FUSE_BPF) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/psi_types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kthread.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cgroup_subsys.h \
    $(wildcard include/config/CGROUP_DEVICE) \
    $(wildcard include/config/CGROUP_FREEZER) \
    $(wildcard include/config/CGROUP_PERF) \
    $(wildcard include/config/CGROUP_HUGETLB) \
    $(wildcard include/config/CGROUP_PIDS) \
    $(wildcard include/config/CGROUP_RDMA) \
    $(wildcard include/config/CGROUP_MISC) \
    $(wildcard include/config/CGROUP_DEBUG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/xdp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/neighbour.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netlink.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/scm.h \
    $(wildcard include/config/SECURITY_NETWORK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/security.h \
    $(wildcard include/config/SECURITY_INFINIBAND) \
    $(wildcard include/config/SECURITY_NETWORK_XFRM) \
    $(wildcard include/config/SECURITY_PATH) \
    $(wildcard include/config/SECURITYFS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/kernel_read_file.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netlink.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netdevice.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/if_ether.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/if_link.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_link.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_bonding.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/pkt_cls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/pkt_sched.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hashtable.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter/nf_conntrack_zones_common.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter_ipv4.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter_ipv4.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/netfilter_ipv6.h \
    $(wildcard include/config/SYN_COOKIES) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/netfilter_ipv6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/tcp.h \
    $(wildcard include/config/TCP_MD5SIG) \
    $(wildcard include/config/BPF) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/tcp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/win_minmax.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/sock.h \
    $(wildcard include/config/SOCK_RX_QUEUE_MAPPING) \
    $(wildcard include/config/SOCK_VALIDATE_XMIT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/page_counter.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/memcontrol.h \
    $(wildcard include/config/MEMCG_SWAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/vmpressure.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/eventfd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/writeback.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/flex_proportions.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/backing-dev-defs.h \
    $(wildcard include/config/DEBUG_FS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/blk_types.h \
    $(wildcard include/config/FAIL_MAKE_REQUEST) \
    $(wildcard include/config/BLK_CGROUP_IOCOST) \
    $(wildcard include/config/BLK_INLINE_ENCRYPTION) \
    $(wildcard include/config/DM_DEFAULT_KEY) \
    $(wildcard include/config/BLK_DEV_INTEGRITY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/blk-cgroup.h \
    $(wildcard include/config/BLK_CGROUP_FC_APPID) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/blkdev.h \
    $(wildcard include/config/BLK_RQ_ALLOC_TIME) \
    $(wildcard include/config/BLK_WBT) \
    $(wildcard include/config/BLK_DEV_ZONED) \
    $(wildcard include/config/BLK_DEBUG_FS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/major.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/genhd.h \
    $(wildcard include/config/BLOCK_HOLDER_DEPRECATED) \
    $(wildcard include/config/CDROM) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mempool.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bio.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/blkzoned.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sbitmap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/elevator.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/blk-mq.h \
    $(wildcard include/config/FAIL_IO_TIMEOUT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/filter.h \
    $(wildcard include/config/HAVE_EBPF_JIT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/set_memory.h \
    $(wildcard include/config/ARCH_HAS_SET_MEMORY) \
    $(wildcard include/config/ARCH_HAS_SET_DIRECT_MAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/set_memory.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/set_memory.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/if_vlan.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/etherdevice.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/crc32.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/bitrev.h \
    $(wildcard include/config/HAVE_ARCH_BITREVERSE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/bitrev.h \
  arch/arm64/include/generated/asm/unaligned.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/unaligned.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/unaligned/packed_struct.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rtnetlink.h \
    $(wildcard include/config/NET_INGRESS) \
    $(wildcard include/config/NET_EGRESS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/rtnetlink.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_addr.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_vlan.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/crypto/sha1.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/sch_generic.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/gen_stats.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/gen_stats.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/rtnetlink.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netlink.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/flow_offload.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/filter.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rculist_nulls.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/poll.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/poll.h \
  arch/arm64/include/generated/uapi/asm/poll.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/asm-generic/poll.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/eventpoll.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/indirect_call_wrapper.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/dst.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/neighbour.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/tcp_states.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/net_tstamp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/l3mdev.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/fib_rules.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/fib_rules.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/fib_notifier.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_connection_sock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_sock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/jhash.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/request_sock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netns/hash.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_timewait_sock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/timewait_sock.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/tcp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_hashtables.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ip.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ip.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ipv6.h \
    $(wildcard include/config/IPV6_ROUTER_PREF) \
    $(wildcard include/config/IPV6_ROUTE_INFO) \
    $(wildcard include/config/IPV6_OPTIMISTIC_DAD) \
    $(wildcard include/config/IPV6_SEG6_HMAC) \
    $(wildcard include/config/IPV6_MIP6) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/ipv6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/udp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/udp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/route.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inetpeer.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/ipv6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/jump_label_ratelimit.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/if_inet6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/ndisc.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/ipv6_stubs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/icmpv6.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/if_arp.h \
    $(wildcard include/config/FIREWIRE_NET) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/if_arp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/ip_fib.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/arp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/in_route.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/route.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/sock_reuseport.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/ip.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/lwtunnel.h \
    $(wildcard include/config/LWTUNNEL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/lwtunnel.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/inet_ecn.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/dsfield.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/mptcp.h \
    $(wildcard include/config/MPTCP_IPV6) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/addrconf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/net/netfilter/ipv6/nf_defrag_ipv6.h \
  /home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans.h \
    $(wildcard include/config/CFS_BANDWIDTH) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/freezer.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mmu_context.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/mmu_context.h \
    $(wildcard include/config/PID_IN_CONTEXTIDR) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/hotplug.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/mm_hooks.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/mmu_context.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/android/binder.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/hooks/binder.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/hooks/vendor_hooks.h \
    $(wildcard include/config/ANDROID_VENDOR_HOOKS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/tracepoint.h \
    $(wildcard include/config/HAVE_SYSCALL_TRACEPOINTS) \
    $(wildcard include/config/TRACEPOINT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/static_call.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpu.h \
    $(wildcard include/config/PM_SLEEP_SMP) \
    $(wildcard include/config/PM_SLEEP_SMP_NONZERO_CPU) \
    $(wildcard include/config/ARCH_HAS_CPU_FINALIZE_INIT) \
    $(wildcard include/config/HOTPLUG_SMT) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/node.h \
    $(wildcard include/config/HMEM_REPORTING) \
    $(wildcard include/config/MEMORY_HOTPLUG_SPARSE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpuhotplug.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/define_trace.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/hooks/signal.h \
  include/generated/uapi/linux/version.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/cputime.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/sched.h \
    $(wildcard include/config/PARAVIRT) \
    $(wildcard include/config/UCLAMP_TASK_GROUP) \
    $(wildcard include/config/IRQ_WORK) \
    $(wildcard include/config/HAVE_SCHED_AVG_IRQ) \
    $(wildcard include/config/SCHED_THERMAL_PRESSURE) \
    $(wildcard include/config/PARAVIRT_TIME_ACCOUNTING) \
    $(wildcard include/config/SCHED_HRTICK) \
    $(wildcard include/config/CPU_IDLE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/autogroup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/deadline.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/debug.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/init.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/isolation.h \
    $(wildcard include/config/CPU_ISOLATION) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/tick.h \
    $(wildcard include/config/GENERIC_CLOCKEVENTS) \
    $(wildcard include/config/SUSPEND) \
    $(wildcard include/config/TICK_ONESHOT) \
    $(wildcard include/config/GENERIC_CLOCKEVENTS_BROADCAST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/clockchips.h \
    $(wildcard include/config/ARCH_HAS_TICK_BROADCAST) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/clocksource.h \
    $(wildcard include/config/ARCH_CLOCKSOURCE_DATA) \
    $(wildcard include/config/GENERIC_GETTIMEOFDAY) \
    $(wildcard include/config/CLOCKSOURCE_WATCHDOG) \
    $(wildcard include/config/ARCH_CLOCKSOURCE_INIT) \
    $(wildcard include/config/TIMER_PROBE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/of.h \
    $(wildcard include/config/OF_DYNAMIC) \
    $(wildcard include/config/SPARC) \
    $(wildcard include/config/OF_PROMTREE) \
    $(wildcard include/config/OF_KOBJ) \
    $(wildcard include/config/OF_NUMA) \
    $(wildcard include/config/OF_OVERLAY) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mod_devicetable.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/property.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/clocksource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/vdso/clocksource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/vdso/clocksource.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/loadavg.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/nohz.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/numa_balancing.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/smt.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/stat.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/sysctl.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/wake_q.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/sched/xacct.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/sched/types.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/binfmts.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/exec.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/binfmts.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/context_tracking.h \
    $(wildcard include/config/HAVE_CONTEXT_TRACKING_OFFSTACK) \
    $(wildcard include/config/CONTEXT_TRACKING_FORCE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpufreq.h \
    $(wildcard include/config/CPU_FREQ_STAT) \
    $(wildcard include/config/CPU_THERMAL) \
    $(wildcard include/config/PM_OPP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/clk.h \
    $(wildcard include/config/COMMON_CLK) \
    $(wildcard include/config/HAVE_CLK_PREPARE) \
    $(wildcard include/config/HAVE_CLK) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/of_device.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/platform_device.h \
    $(wildcard include/config/HIBERNATE_CALLBACKS) \
    $(wildcard include/config/SUPERH) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/of_platform.h \
    $(wildcard include/config/OF_ADDRESS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pm_opp.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pm_qos.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpuidle.h \
    $(wildcard include/config/ARCH_NEEDS_CPU_IDLE_COUPLED) \
    $(wildcard include/config/ARCH_HAS_CPU_RELAX) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/cpuset.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ctype.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/debugfs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/delayacct.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/init_task.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/utsname.h \
    $(wildcard include/config/UTS_NS) \
    $(wildcard include/config/PROC_SYSCTL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/utsname.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/securebits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/securebits.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/livepatch.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/membarrier.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/migrate.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mempolicy.h \
    $(wildcard include/config/TMPFS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/dax.h \
    $(wildcard include/config/DAX) \
    $(wildcard include/config/DEV_DAX_HMEM_DEVICES) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/pagemap.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hugetlb_inline.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/mempolicy.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/hugetlb.h \
    $(wildcard include/config/HUGETLB_PAGE_FREE_VMEMMAP) \
    $(wildcard include/config/ARCH_ENABLE_HUGEPAGE_MIGRATION) \
    $(wildcard include/config/ARCH_WANT_HUGE_PMD_SHARE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/userfaultfd_k.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/userfaultfd.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/nmi.h \
    $(wildcard include/config/HAVE_NMI_WATCHDOG) \
    $(wildcard include/config/LOCKUP_DETECTOR) \
    $(wildcard include/config/SOFTLOCKUP_DETECTOR) \
    $(wildcard include/config/HARDLOCKUP_DETECTOR) \
    $(wildcard include/config/HARDLOCKUP_DETECTOR_PERF) \
    $(wildcard include/config/HARDLOCKUP_CHECK_TIMESTAMP) \
    $(wildcard include/config/HAVE_ACPI_APEI_NMI) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/proc_fs.h \
    $(wildcard include/config/PROC_PID_ARCH_STATUS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/profile.h \
    $(wildcard include/config/PROFILING) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/psi.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/rcupdate_wait.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/stop_machine.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/suspend.h \
    $(wildcard include/config/VT) \
    $(wildcard include/config/HIBERNATION) \
    $(wildcard include/config/HIBERNATION_SNAPSHOT_DEV) \
    $(wildcard include/config/PM_SLEEP_DEBUG) \
    $(wildcard include/config/PM_AUTOSLEEP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/swap.h \
    $(wildcard include/config/FRONTSWAP) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/syscalls.h \
    $(wildcard include/config/CLONE_BACKWARDS) \
    $(wildcard include/config/CLONE_BACKWARDS3) \
    $(wildcard include/config/ARCH_SPLIT_ARG64) \
    $(wildcard include/config/OLD_SIGSUSPEND) \
    $(wildcard include/config/OLD_SIGSUSPEND3) \
    $(wildcard include/config/ADVISE_SYSCALLS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/syscall.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/trace_events.h \
    $(wildcard include/config/DYNAMIC_EVENTS) \
    $(wildcard include/config/KPROBE_EVENTS) \
    $(wildcard include/config/UPROBE_EVENTS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/ring_buffer.h \
    $(wildcard include/config/RING_BUFFER_ALLOW_SWAP) \
    $(wildcard include/config/RING_BUFFER) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/trace_seq.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/seq_buf.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/perf_event.h \
    $(wildcard include/config/CPU_SUP_INTEL) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/perf_event.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/bpf_perf_event.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/bpf_perf_event.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/perf_event.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/irq_work.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/irq_work.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/perf_regs.h \
    $(wildcard include/config/HAVE_PERF_REGS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/uapi/asm/perf_regs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/tsacct_kern.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/tlb.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/asm-generic/tlb.h \
    $(wildcard include/config/MMU_GATHER_TABLE_FREE) \
    $(wildcard include/config/MMU_GATHER_RCU_TABLE_FREE) \
    $(wildcard include/config/MMU_GATHER_HAVE_TABLE_FREE) \
    $(wildcard include/config/MMU_GATHER_NO_GATHER) \
    $(wildcard include/config/MMU_GATHER_PAGE_SIZE) \
    $(wildcard include/config/MMU_GATHER_NO_RANGE) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/mmu_notifier.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/interval_tree.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/arch/arm64/include/asm/paravirt.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/cpupri.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/cpudeadline.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/trace/events/sched.h \
    $(wildcard include/config/OPLUS_SCHED_SWTICH_DEBUG) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/stats.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/autogroup.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/kernel/sched/features.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/drivers/android/binder_internal.h \
    $(wildcard include/config/ANDROID_BINDER_DEVICES) \
    $(wildcard include/config/ANDROID_BINDERFS) \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/linux/miscdevice.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/include/uapi/linux/android/binderfs.h \
  /home/bruce/kernel_build/.kernel-sources/e5-src/drivers/android/binder_alloc.h \
    $(wildcard include/config/ANDROID_BINDER_IPC_SELFTEST) \

/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o: $(deps_/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o)

$(deps_/home/bruce/kernel_build/fx3_device_analysis/review-hans-20261205/src/hans_netfilter.o):
