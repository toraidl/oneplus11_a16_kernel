# E4f-r13 no-pinctrl result

- Image 9be18d14...; pinctrl-msm/kona removed from modules.load and modules.dep.
- reserve5 tail all zero; parser invalid; no logger header/records.
- Device still returns via PS_HOLD hard reset.
- Conclusion: pinctrl is required before the logger/UFS path; removing it is not a viable bisection. r11/r12 show the next visible stage is pinctrl gpio_init; a targeted TLMM/pinctrl fix or independent log channel is needed.
