#include <stdio.h>
struct fx3_probe_type { int x; };
__attribute__((noinline)) int typed_target(void *ctx, struct fx3_probe_type *out)
{
	(void)ctx; (void)out; return 0;
}
typedef int (*erased_fn)(void *, void *);
typedef int (*typed_fn)(void *, struct fx3_probe_type *);
int main(int argc, char **argv)
{
	if (argc > 1) {
		erased_fn erased = (erased_fn)typed_target;
		return erased(0, 0);
	}
	{
		typed_fn typed = typed_target;
		return typed(0, 0);
	}
}
