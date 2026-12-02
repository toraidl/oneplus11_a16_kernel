# E5am risks

- The takeover-off legacy SETCRTC may itself hit the frame-done timeout
  or underflow; the debugfs guard suppresses the SDE dump/panic, but the
  worker may block in the driver.  The host stops on two shell timeouts
  and the operator force-resets.
- The off window turns the panel off; the A enable runs the full panel
  reset/PPS/PHY path.  If the panel/link does not come back, the stock
  #155 reboot is the recovery.
- No kernel/module/DTB/flash change; only the temporary boot image.  The
  stock boot partition is untouched.
- The fastboot UI is expected during fastboot boot; the off commit
  should tear it down.  A remaining top band is A/DSI corruption, not
  persistent panel damage.
