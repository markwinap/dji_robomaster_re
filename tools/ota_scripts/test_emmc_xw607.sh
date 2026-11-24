#!/system/bin/sh
rm /data/dji/log/test
rm /data/dji/log/test_new
sync

busybox dd if=/dev/urandom of=/data/dji/log/test count=10 bs=1M
ret=$?
if [ $ret -ne 0 ]; then
	echo "dd fails: $ret"
	sync
	exit 1
fi
sync

cp /data/dji/log/test /data/dji/log/test_new
ret=$?
if [ $ret -ne 0 ]; then
	echo "cp fails: $ret"
	sync
	exit 1
fi
sync

busybox diff /data/dji/log/test /data/dji/log/test_new 1>/dev/null 2>&1
ret=$?
if [ $ret == 0 ];then
	echo "emmc test pass"
	exit 0
else
	echo "emmc test fail: $ret"
	exit 1
fi
