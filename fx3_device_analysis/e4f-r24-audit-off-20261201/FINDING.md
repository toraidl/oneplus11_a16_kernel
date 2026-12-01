# E4f-r24a：audit=0（结论不确定）

镜像 `5d987b76...`（r23 kernel + `audit=0`）。reserve5 环只到
`FX3SEL bdev finish_end`（1.837 s），设备挂死。r23 已证明 bdev 本身
能完成，因此该尾部更可能是 logger 的 4 KB 块刷新没写出后续记录，
而不是内核停在 bdev。**audit=0 是否有效无法从该尾部判定。**
