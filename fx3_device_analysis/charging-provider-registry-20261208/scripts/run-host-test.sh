#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
out="$here/artifacts/host-test"
mkdir -p "$out"
cc=${CC:-cc}
printf 'host compiler: '; "$cc" --version | sed -n '1p'
printf '%s\n' "+ $cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -O2 -pthread -Ihost-test/include -Imodule host-test/host_kernel_shim.c host-test/fx3pr_host_test.c module/fx3_provider_registry.c -o artifacts/host-test/fx3pr_host_test"
"$cc" -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -O2 -pthread \
  -I"$here/host-test/include" -I"$here/module" \
  "$here/host-test/host_kernel_shim.c" \
  "$here/host-test/fx3pr_host_test.c" \
  "$here/module/fx3_provider_registry.c" \
  -o "$out/fx3pr_host_test"
"$out/fx3pr_host_test"
