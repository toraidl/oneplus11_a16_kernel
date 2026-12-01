# e4f-r11-pinctrl-options-20261201 result

- Image: 93a92fc8d054d5c7a1193d581f1b38e65fca2f40cbbb7d9f59b525c8b470e370
- Device returned stock via PS_HOLD hard reset.
- With pinctrl-msm E2c diagnostic options, GPIO init progressed through gpio0..gpio7; persisted tail ends there (truncated prefix), then hard reset.
- The reserve5 tail is a persisted prefix, not necessarily the exact reset edge.
