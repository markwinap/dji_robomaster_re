#!/system/bin/sh

ret=0
# check camera link
dji_mb_ctrl -R diag -g 1 -t 0 -s 0 -c 1

if [ $? != 0 ]; then
	echo "camera link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 9 -t 2 -s 0 -c 1
if [ $? != 0 ]; then
	echo "uart to can MCU link test failed"
	ret=1
fi

# check flight link
dji_mb_ctrl -R diag -g 3 -t 6 -s 0 -c 01

if [ $? != 0 ]; then
	echo "flight link test failed"
	ret=1
fi

# check gun link
dji_mb_ctrl -R diag -g 23 -t 0 -s 0 -c 01

if [ $? != 0 ]; then
	echo "gun link test failed"
	ret=1
fi

# check armor 1 - 6 link
dji_mb_ctrl -R diag -g 24 -t 1 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 1 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 24 -t 2 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 2 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 24 -t 3 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 3 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 24 -t 4 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 4 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 24 -t 5 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 5 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 24 -t 6 -s 0 -c 01

if [ $? != 0 ]; then
	echo "armor 6 link test failed"
	ret=1
fi

# check gimbal link
dji_mb_ctrl -R diag -g 4 -t 0 -s 0 -c 01

if [ $? != 0 ]; then
	echo "gimbal link test failed"
	ret=1
fi

# check esc link
dji_mb_ctrl -R diag -g 12 -t 0 -s 0 -c 01

if [ $? != 0 ]; then
	echo "esc  0 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 12 -t 1 -s 0 -c 01

if [ $? != 0 ]; then
	echo "esc  1 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 12 -t 2 -s 0 -c 01

if [ $? != 0 ]; then
	echo "esc  2 link test failed"
	ret=1
fi

dji_mb_ctrl -R diag -g 12 -t 3 -s 0 -c 01

if [ $? != 0 ]; then
	echo "esc  3 link test failed"
	ret=1
fi

if [ $ret == 0 ]; then
	echo " link check all modules success !!!"
fi

exit $ret

