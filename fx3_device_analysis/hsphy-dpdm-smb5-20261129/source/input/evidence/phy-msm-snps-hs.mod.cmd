cmd_drivers/usb/phy/phy-msm-snps-hs.mod := printf '%s\n'   phy-msm-snps-hs.o | awk '!x[$$0]++ { print("drivers/usb/phy/"$$0) }' > drivers/usb/phy/phy-msm-snps-hs.mod
