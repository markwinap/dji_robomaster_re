#!/system/bin/sh

i2cget -f -y 0 0x50 0 1>/dev/null 2>&1

exit $?
