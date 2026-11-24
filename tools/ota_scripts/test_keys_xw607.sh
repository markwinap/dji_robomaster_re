#!/system/bin/sh
setprop dji.hdvt_service 0
sleep 1

let RS=0;

let HID=`cat /proc/interrupts | grep hid_key  | busybox awk '{print $2}'`;
let HIDm=0;

let FRQ=`cat /proc/interrupts | grep freq_key  | busybox awk '{print $2}'`;
let FRQm=0;

Mod1=`cat /sys/class/gpio/gpio130/value`
Mod2=`cat /sys/class/gpio/gpio129/value`
Mod3=`cat /sys/class/gpio/gpio128/value`
let Mod1m=0;
let Mod2m=0;
let Mod3m=0;

echo 134 >/sys/class/gpio/export
echo 135 >/sys/class/gpio/export
echo 136 >/sys/class/gpio/export
echo 145 >/sys/class/gpio/export
echo 146 >/sys/class/gpio/export

#echo 185 >/sys/class/gpio/export

let gV134=`cat /sys/class/gpio/gpio134/value`;
let gV135=`cat /sys/class/gpio/gpio135/value`;
let gV136=`cat /sys/class/gpio/gpio136/value`;
let gV145=`cat /sys/class/gpio/gpio145/value`;
let gV146=`cat /sys/class/gpio/gpio146/value`;


echo 0 > /sys/class/gpio/gpio134/value
echo 0 > /sys/class/gpio/gpio135/value
echo 0 > /sys/class/gpio/gpio136/value
echo 1 > /sys/class/gpio/gpio146/value
echo 1 > /sys/class/gpio/gpio145/value

echo "Try each button"

let timeLimt=30;
if [ $# -eq 1 ] ;then
    let timeLimt=$1;
fi
echo timeLimt=$timeLimt

let bTime=`date +%s`

while [ RS -lt 5 ];do

    let now=`date +%s`
    let tPass=now-bTime
    if [ tPass -gt timeLimt ] ;then
        echo "Fail: Button test timeout."
        exit 1
    fi

    let val=`cat /proc/interrupts | grep hid_key | busybox awk '{print $2}'`
    if [ val -ne HID -a HIDm -eq 0 ] ;then
        let HIDm=1;
        let RS=RS+1;
        echo "HID button pass";
    fi
    if [ val -ne HID -a HIDm -eq 1 ] ;then
        echo 0 > /sys/class/gpio/gpio145/value
        echo 1 > /sys/class/gpio/gpio146/value
        let HID=val
    fi

    let val=`cat /proc/interrupts | grep freq_key | busybox awk '{print $2}'`
    if [ val -ne FRQ -a FRQm -eq 0 ] ;then
        let FRQm=1;
        let RS=RS+1;
        echo "Freq button pass"
    fi
    if [ val -ne FRQ -a FRQm -eq 1 ] ;then
        echo 1 > /sys/class/gpio/gpio145/value
        echo 0 > /sys/class/gpio/gpio146/value
        let FRQ=val
    fi

    let val=`cat /sys/class/gpio/gpio130/value`
    if [ val -eq 0 -a Mod1m -eq 0 ] ;then
        let Mod1m=1;
        let RS=RS+1;
        echo "Mode 1 button pass"
    fi
    if [ val -eq 0 -a Mod1m -eq 1 ] ;then
        echo 1 > /sys/class/gpio/gpio134/value
        echo 0 > /sys/class/gpio/gpio135/value
        echo 0 > /sys/class/gpio/gpio136/value
    fi

    let val=`cat /sys/class/gpio/gpio129/value`
    if [ val -eq 0 -a Mod2m -eq 0 ] ;then
        let Mod2m=1;
        let RS=RS+1;
        echo "Mode 2 button pass"
    fi
    if [ val -eq 0 -a Mod2m -eq 1 ] ;then
        echo 0 > /sys/class/gpio/gpio134/value
        echo 1 > /sys/class/gpio/gpio135/value
        echo 0 > /sys/class/gpio/gpio136/value
    fi

    let val=`cat /sys/class/gpio/gpio128/value`
    if [ val -eq 0 -a Mod3m -eq 0 ] ;then
        let Mod3m=1;
        let RS=RS+1;
        echo "Mode 3 button pass"
    fi
    if [ val -eq 0 -a Mod3m -eq 1 ] ;then
        echo 1 > /sys/class/gpio/gpio136/value
    fi

done

echo "Button test pass."

setprop dji.hdvt_service 1

exit 0
