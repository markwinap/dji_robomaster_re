#! /system/bin/sh
rs=""
set errFlag=0
for i in `busybox seq 1 6`; do
    armNum=`echo  $i| busybox awk '{printf("%02d"),$0}'`
    dji_mb_ctrl -R diag -g 24 -t $i -s 0 -c 1 -w 0.1 2>/dev/null 1>/dev/null
    if [ $? -eq 0 ]; then
        rs=${rs}"12$armNum:1,"
    else
        rs=${rs}"12$armNum:0,"
        errFlag=1
    fi
done
echo $rs > /tmp/test_arms_link.log
cat /tmp/test_arms_link.log
return $errFlag