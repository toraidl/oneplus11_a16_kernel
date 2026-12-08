#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
repo=$(cd -- "$here/../.." && pwd)
out="$here/artifacts/host-test"
mkdir -p "$out"
cc=${CC:-cc}
registry_src="$repo/fx3_device_analysis/charging-provider-registry-20261208/module/fx3_provider_registry.c"
gauge_src="$repo/fx3_device_analysis/charging-gauge-api-20261208/module/fx3_gauge_api.c"
printf 'host compiler: '; "$cc" --version | sed -n '1p'
printf '%s\n' "+ $cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-error=unused-parameter -O2 -pthread host shim + real registry + real gauge API + real facade sources"
"$cc" -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-error=unused-parameter -O2 -pthread \
  -I"$here/host-test/include" -I"$here/module" \
  -I"$repo/fx3_device_analysis/charging-gauge-api-20261208/module" \
  "$here/host-test/host_kernel_shim.c" \
  "$here/host-test/fx3facade_host_test.c" \
  "$registry_src" \
  "$gauge_src" \
  "$here/module/fx3_facade_core.c" \
  "$here/module/fx3_facade_gauge_link.c" \
  -o "$out/fx3facade_host_test"
"$out/fx3facade_host_test"
