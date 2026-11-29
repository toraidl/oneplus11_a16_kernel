# Sol blocker analysis: provider-side failure

The Codex Sol run was stopped by the provider's cybersecurity filter, not by
a project error. Its last message still contained one usable finding:

> 空 config 会在 composite bind 返回 `-EINVAL`，进不了 UDC start 或 pullup。
> 我会用保留 ACM 的断连绑定设计替代这个二分，并继续核对取证路径。

## Consequence

- The D3-E2 empty-config image (`abb9ca79`) is not a useful split: composite
  bind rejects a config with no function before reaching UDC start/pullup.
- Any further split must keep a real function and vary a different factor.

## Candidate functions

ECM/NCM look unavailable because `CONFIG_USB_ETH` is not set even though
`CONFIG_USB_CONFIGFS_ECM/NCM=y`. Need a non-gserial function that is really
built: mass_storage, printer or loopback style.
