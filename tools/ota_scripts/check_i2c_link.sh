#!/system/bin/sh

retry_time=0
if [ $# -ne 3 ]; then
	echo "usage: $0 [bus_nu] [chip_addr] [reg_addr]"
	exit 1
fi

i2cget -f -y $1 $2 $3 1>/dev/null 2>&1
ret=$?

while [ $retry_time -lt 3 ]; do
	if [ $ret -ne 0 ]; then
		echo "retry..."
		i2cget -f -y $1 $2 $3 1>/dev/null 2>&1
		ret=$?
	else
		exit $ret
	fi
	retry_time=$(($retry_time+1))
done
exit $ret
