#!/bin/bash
# Same compile and link recipe as the Arduino IDE uses for "ESP32S3 Dev Module", PSRAM = OPI, Flash = 16 MB.
set -e
R=/home/user/lab/rig; C=/home/user/lab/dl/ard/corex/esp32-core-4.0.0; S=/home/user/lab/dl/ard/s3x/esp32s3-libs
G=/home/user/lab/dl/ard/x32x/xtensa-esp-elf/bin/xtensa-esp32s3-elf-; EST=/home/user/lab/dl/ard/estx/esptool-linux-amd64/esptool
B=${BD:-$R/build}; mkdir -p $B/core; MT=${MT:-qio_opi}
DEF='-DF_CPU=240000000L -DARDUINO=10819 -DARDUINO_ESP32S3_DEV -DARDUINO_ARCH_ESP32 -DARDUINO_BOARD="ESP32S3_DEV" -DARDUINO_VARIANT="esp32s3" -DARDUINO_PARTITION_custom -DARDUINO_HOST_OS="linux" -DARDUINO_FQBN="esp32:esp32:esp32s3" -DESP32=ESP32 -DCORE_DEBUG_LEVEL=0 -DARDUINO_RUNNING_CORE=1 -DARDUINO_EVENT_RUNNING_CORE=1 -DBOARD_HAS_PSRAM -DARDUINO_USB_MODE=1 -DARDUINO_USB_CDC_ON_BOOT=0 -DARDUINO_USB_MSC_ON_BOOT=0 -DARDUINO_USB_DFU_ON_BOOT=0'
CPP="@$S/flags/defines -iprefix $S/include/ @$S/flags/includes -I$S/$MT/include -I$C/cores/esp32 -I$C/variants/esp32s3"
cc1() { f=$1; o=$2; case $f in *.c) ${G}gcc -c @$S/flags/c_flags -w -Os $DEF $CPP $f -o $o;; *.S) ${G}gcc -c -x assembler-with-cpp @$S/flags/S_flags -w $DEF $CPP $f -o $o;; *) ${G}g++ -c @$S/flags/cpp_flags -w -Os $DEF $CPP $f -o $o;; esac; }
export -f cc1; export G S DEF CPP
if [ ! -f $B/core.a ]; then
  find $C/cores/esp32 -name '*.c' -o -name '*.cpp' -o -name '*.S' | while read f; do echo "$f $B/core/$(echo ${f#$C/cores/esp32/} | tr / _).o"; done > $B/core.list
  xargs -P4 -L1 bash -c 'cc1 $0 $1 || exit 255' < $B/core.list
  ${G}gcc-ar cr $B/core.a $B/core/*.o
fi
# compile a sketch plus the library under test
LIB=$1; SK=$2; C2=$C/libraries/ESP_I2S/src; CPP="$CPP -I$LIB/src -I$C2"
(echo '#include <Arduino.h>'; cat $SK) > $B/sketch.cpp
cc1 $B/sketch.cpp $B/sk.o & cc1 $LIB/src/ww_engine.cpp $B/e.o & cc1 $(ls $LIB/src/*_WakeWord.cpp) $B/w.o & cc1 $C2/ESP_I2S.cpp $B/i.o & wait
OBJ="$B/sk.o $B/e.o $B/w.o $B/i.o"
${G}g++ $XL -Wl,--Map=$B/rig.map -L$S/lib -L$S/ld -L$S/$MT -Wl,--wrap=esp_panic_handler -Wl,--wrap=esp_bt_mem_release -Wl,--wrap=esp_bt_controller_mem_release -Wl,--wrap=_Z21esp_matter_mem_callocjj -Wl,--wrap=_Z22esp_matter_mem_reallocPvj -Wl,--wrap=_Z19esp_matter_mem_freePv @$S/flags/ld_flags @$S/flags/ld_scripts -Wl,--start-group $OBJ $B/core.a @$S/flags/ld_libs -Wl,--end-group -Wl,-EL -o $B/rig.elf
[ -n "$QP" ] && python3 -I /home/user/lab/py/qpatch.py
python3 -I $C/tools/gen_esp32part.py -q $R/sketch/partitions.csv $B/part.bin
$EST --chip esp32s3 elf2image --flash-mode dio --flash-freq 80m --flash-size 16MB -o $B/boot.bin $S/bin/bootloader_qio_80m.elf > /dev/null
$EST --chip esp32s3 elf2image --flash-mode dio --flash-freq 80m --flash-size 16MB --elf-sha256-offset 0xb0 -o $B/rig.bin $B/rig.elf > /dev/null
ls -la $B/rig.bin $B/boot.bin $B/part.bin
