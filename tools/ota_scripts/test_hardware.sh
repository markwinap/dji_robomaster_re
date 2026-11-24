#!/system/bin/sh


while true; do

echo "
0:  Exit
1:  Test Camera
2:  Test Speaker
3:  Test SD Card
4:  Test MIC
5:  Test SBUS
6:  Test WIFI
7:  Test KEYS
8:  Test UART
9:  Test Memory
10: Test Link
11: Test AES132 Link
Please enter your test case number:"

read test_case
echo "------------------------------------------------------------------"
	case $test_case in
	0)
	echo "Exit"
	exit 0
	;;
	1)
	echo "start test camera"
	test_cam_xw607.sh
	;;
	2)
	echo "start test speaker, input volume (0~127):"
	read volume
	tinymix 11 $volume $volume
	sleep 1
	test_speaker_xw607.sh 2
	;;
	3)
	echo "start test SD Card"
	test_sd.sh
	;;
	4)
	echo "start test mic, input volume (0~127):"
	read volume
	busybox kill -9 `busybox ps -T |busybox grep config_soc_pwm0_for_xw607 |busybox grep -v grep |busybox awk '{print $1}'`
	echo "input fan speed (0~100), for example 0 10 20 30 ... 100:"
	read speed
	setprop dji.camera_service 0
	tinymix 12 $volume
	tinymix 13 $volume
	setprop dji.hdvt_service 0
	test_fan_xw607.sh $speed
	sleep 1
	test_mic.sh
	echo "save to /data/test.wav and playing now"
	echo "first playing left mic"
	sleep 1
	tinymix 41 1
	tinymix 40 0
	tinyplay /data/test.wav
	sleep 1
	echo "second playing right mic"
	tinymix 41 0
	tinymix 40 1
	tinyplay /data/test.wav
	echo "end test mic"
	tinymix 41 1
	tinymix 41 1
	setprop dji.hdvt_service 1
	setprop dji.camera_service 1
	config_soc_pwm0_for_xw607.sh &
	;;
	5)
	echo "checkout output"
	test_uart_xw607.sh
	;;
	6)
	echo "start test WIFI"
	test_wifi_xw607.sh
	;;
	7)
	echo "press key"
	test_keys_xw607.sh
	;;
	8)
	echo "test uart"
	test_uart_xw607.sh
	;;
	9)
	echo "test memory"
	test_mem.sh
	;;
	10)
	echo "test link"
	test_link_xw607.sh
	;;
	11)
	echo "test AES132 link"
	test_ATAES132_link_for_xw607.sh
	;;
	*)
	echo "You do not input a right number  between 1~10"
	esac

	ret=$?
	if [ $ret -ne "0" ];then
		echo "Test FAILED!"
	else
		echo "Test  PASS!"
	fi
done

exit $ret
