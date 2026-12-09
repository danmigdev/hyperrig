#!/bin/sh
# Sets up a Raspberry Pi 4 with a Blokas Pisound for HyperRig, from a fresh Raspberry Pi OS Lite (64-bit). Everything that is
# changed on the Pi is changed here, so that a blank card and this script give the same Pi again. It can be run more than once.
#
#     sh setup.sh report      what the Pi is: model, memory, system, kernel, sound cards. Changes nothing.
#     sudo sh setup.sh base   the packages for building here, and what `prepare` does
#     sudo sh setup.sh prepare   the Pisound's overlay, the rights for real-time sound, the processor's governor: no package
#     sudo sh setup.sh rt     Raspberry Pi's real-time kernel, when the system has a package of it; the stock kernel stays installed
#     sudo sh setup.sh stock  back to the stock kernel
#     sudo sh setup.sh service FOLDER   HyperRig itself: the program hr_service and the pedal's memory base-image.bin of FOLDER go
#                             to /opt/hyperrig, what the pedal keeps goes to /var/lib/hyperrig, and a service of the system
#                             starts it now and at every start of the Pi. An editor on this network reaches it as one on a
#                             cable reaches a pedal, with nothing to type (unless a key is on: see `key`)
#     sudo sh setup.sh sound on|mute|off   whether the service uses the Pisound: its input through the pedal to its outputs, the
#                             same with silent outputs (a trial that must not be heard), or not at all (as installed). An
#                             editor says the same to the service itself, and which card and which of its inputs.
#     sudo sh setup.sh usb on|off   the Pi's USB-C port as a network device: a computer that the Pi is plugged into sees a
#                             network adapter, and reaches HyperRig over it as over any network (the port is also the
#                             Pi's power: the computer's port has to feed the Pi, or the power has to come another way).
#                             In force after a restart of the Pi.
#     sudo sh setup.sh key [on|off]   on: editors need a key to reach this Pi (made in /etc/hyperrig/key when there is none,
#                             and said); off: none is needed (as installed); alone: the key when it is on, else "open"
#     sudo sh setup.sh remove the service and the program are taken away; the key and what the pedal keeps stay
#
# After `base`, `rt` or `usb` the Pi has to be restarted. Each step says what it found and did.
set -eu

CONFIG=/boot/firmware/config.txt
PACKAGES="alsa-utils libasound2-dev build-essential git rt-tests"
RT_KERNEL=linux-image-rpi-v8-rt

say() { printf '%s\n' "$*"; }

report() {
    say "model:   $(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
    say "memory:  $(awk '/MemTotal/ {printf "%.1f GB", $2 / 1048576}' /proc/meminfo)"
    say "system:  $(. /etc/os-release && echo "$PRETTY_NAME"), $(dpkg --print-architecture 2>/dev/null || uname -m)"
    say "kernel:  $(uname -r) $(uname -v | grep -o 'PREEMPT[_A-Z]*' || true)"
    say "config:  $(grep -E '^(dtoverlay=pisound|kernel=|dtparam=audio)' "$CONFIG" 2>/dev/null | tr '\n' ' ')"
    say "cards:"
    if [ -r /proc/asound/cards ]; then sed 's/^/    /' /proc/asound/cards; else say "    none"; fi
    say "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unknown)"
    say "limits:  $(ulimit -r 2>/dev/null || echo '?') rtprio for $(id -un), groups: $(id -Gn)"
}

need_root() { [ "$(id -u)" = 0 ] || { say "this step changes the system: run it with sudo"; exit 1; }; }

line_in() {            # line_in FILE LINE: the line is in the file once, at its end if it was not there
    grep -qxF "$2" "$1" || { printf '%s\n' "$2" >> "$1"; say "added to $1: $2"; }
}

base() {
    need_root
    apt-get update
    # shellcheck disable=SC2086
    apt-get install -y --no-install-recommends $PACKAGES
    prepare
    say "done: restart the Pi, then 'sh setup.sh report' should list the card pisound"
}

# What any Pi that runs HyperRig needs, without a package: the Pisound as the one card, the rights for real-time sound, the
# processor at its full clock. The installed package runs this; `base` runs it after the packages for building.
prepare() {
    need_root
    cp -n "$CONFIG" "$CONFIG.before-hyperrig"
    # a Pisound says what it is by itself and the system loads its overlay: the line is added only where the card is not there
    if grep -q pisound /proc/asound/cards 2>/dev/null; then say "the Pisound is there already: no overlay line added"; else line_in "$CONFIG" "dtoverlay=pisound"; fi
    # the sound of the Pi's own jack and HDMI is not used: one card, the Pisound
    if grep -q '^dtparam=audio=on' "$CONFIG"; then sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$CONFIG"; say "the Pi's own sound is switched off in $CONFIG"; fi
    # the rights a sound program needs to run before everything else and to keep its memory in place
    printf '@audio - rtprio 95\n@audio - memlock unlimited\n' > /etc/security/limits.d/95-hyperrig-audio.conf
    user=${SUDO_USER:-$(id -un)}
    usermod -a -G audio "$user"
    say "$user is in the group audio; real-time rights for that group are in /etc/security/limits.d/95-hyperrig-audio.conf"
    # the processor at its full clock always: a clock that moves makes the time of a block move
    cat > /etc/systemd/system/hyperrig-governor.service <<'UNIT'
[Unit]
Description=HyperRig: the processor's governor at performance

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done'

[Install]
WantedBy=multi-user.target
UNIT
    systemctl daemon-reload
    systemctl enable --now hyperrig-governor.service
}

rt() {
    need_root
    if ! apt-cache show "$RT_KERNEL" >/dev/null 2>&1; then
        say "this system has no package $RT_KERNEL: nothing changed"
        apt-cache search --names-only 'linux-image-rpi' | sed 's/^/    there is: /'
        exit 1
    fi
    apt-get install -y "$RT_KERNEL"
    image=$(ls /boot/firmware/kernel8_rt.img 2>/dev/null || true)
    if [ -z "$image" ]; then say "the package is installed but /boot/firmware/kernel8_rt.img is not there: nothing chosen"; exit 1; fi
    sed -i '/^kernel=/d' "$CONFIG"
    line_in "$CONFIG" "kernel=kernel8_rt.img"
    say "done: restart the Pi; 'uname -v' should then say PREEMPT_RT"
}

stock() {
    need_root
    sed -i '/^kernel=/d' "$CONFIG"
    say "the stock kernel is chosen again: restart the Pi"
}

PROGRAM=/opt/hyperrig
KEY=/etc/hyperrig/key
KEY_ON=/etc/hyperrig/key-on                             # there: editors need the key; not there: the service is open to this network
OPTIONS=/etc/hyperrig/options                           # of an install of before the service kept its own settings
KEPT=/var/lib/hyperrig
SETTINGS=$KEPT/service                                  # the service's own: sound=, card=, input=, midi= (hr_service.c)
UNIT=/etc/systemd/system/hyperrig.service

service() {
    need_root
    from=${1:?the folder with hr_service and base-image.bin}
    owner=${SUDO_USER:-$(id -un)}
    [ -x "$from/hr_service" ] && [ -r "$from/base-image.bin" ] || { say "$from has no hr_service and base-image.bin"; exit 1; }
    systemctl stop hyperrig.service 2>/dev/null || true
    install -d -m 755 "$PROGRAM"
    install -m 755 "$from/hr_service" "$PROGRAM/hr_service"
    install -m 644 "$from/base-image.bin" "$PROGRAM/base-image.bin"
    install -d -m 750 -o root -g "$owner" /etc/hyperrig
    install -d -m 750 -o "$owner" -g "$owner" "$KEPT"
    if [ -e "$OPTIONS" ]; then                          # what an older install was told goes into the service's own settings, once
        if [ ! -e "$SETTINGS" ]; then
            was=off
            grep -q -- '--card' "$OPTIONS" && was=on
            grep -q -- '--mute' "$OPTIONS" && was=mute
            keep_sound "$was" "$owner"
        fi
        rm -f "$OPTIONS"
    fi
    unit "$owner"
    systemctl daemon-reload
    systemctl enable --now hyperrig.service
    if [ -e "$KEY_ON" ]; then
        say "HyperRig runs as the service hyperrig, for the user $owner, and starts with the Pi; an editor reaches it at port 5155 with the key (sudo sh setup.sh key)"
    else
        say "HyperRig runs as the service hyperrig, for the user $owner, and starts with the Pi; an editor on this network reaches it at port 5155"
    fi
}

# The system's service for the user $1: with the key when it is on, open to the network otherwise.
unit() {
    if [ -e "$KEY_ON" ]; then way="--key $KEY"; else way="--open"; fi
    cat > "$UNIT" <<EOF
[Unit]
Description=HyperRig: the pedal's sound and its console for an editor
After=network.target sound.target

[Service]
User=$1
ExecStart=$PROGRAM/hr_service $PROGRAM/base-image.bin $way --flash $KEPT/flash.bin --settings $SETTINGS
Restart=on-failure
RestartSec=2
LimitRTPRIO=95
LimitMEMLOCK=infinity
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$KEPT
ProtectHome=yes

[Install]
WantedBy=multi-user.target
EOF
}

# The word for the sound into the service's settings, the rest of them as it was (as installed: the Pisound, its left input).
keep_sound() {
    was=$(grep -v '^sound=' "$SETTINGS" 2>/dev/null || true)
    { echo "sound=$1"; [ -n "$was" ] && echo "$was"; } > "$SETTINGS.new"
    chown "$2:$2" "$SETTINGS.new"
    chmod 640 "$SETTINGS.new"
    mv "$SETTINGS.new" "$SETTINGS"
}

sound() {
    need_root
    case "${1:-}" in
        on|mute|off) ;;
        *) say "sound on, sound mute or sound off"; exit 2 ;;
    esac
    owner=$(stat -c %U "$KEPT")
    systemctl stop hyperrig.service
    keep_sound "$1" "$owner"
    systemctl start hyperrig.service
    say "the service was started again: $(tr '\n' ' ' < "$SETTINGS")"
}

# The USB-C port of a Pi 4 as a device, and on it a network adapter of the class CDC NCM, which Windows 11, macOS and Linux have
# a driver for. The kernel has the parts (libcomposite, usb_f_ncm) and a small script puts them together at every start. The
# two ends' addresses are made of the Pi's serial number, so that a computer knows the adapter again. No address is handed
# out: both ends take one of the link's own (169.254.x.x), and the Pi answers by its name there too.
USB_OVERLAY="dtoverlay=dwc2,dr_mode=peripheral"
USB_MODULES=/etc/modules-load.d/hyperrig-usb.conf
USB_SCRIPT=/etc/hyperrig/usb.sh
USB_UNIT=/etc/systemd/system/hyperrig-usb.service
USB_PROFILE=hyperrig-usb

usb() {
    need_root
    case "${1:-}" in
        on)
            cp -n "$CONFIG" "$CONFIG.before-hyperrig"
            # the line has to stand under [all]: the file's last section is made that one when it is another
            [ "$(grep '^\[' "$CONFIG" | tail -1)" = "[all]" ] || printf '[all]\n' >> "$CONFIG"
            line_in "$CONFIG" "$USB_OVERLAY"
            printf 'libcomposite\n' > "$USB_MODULES"
            rm -f /etc/modprobe.d/hyperrig-usb.conf          # of a first form of this step
            install -d -m 755 /etc/hyperrig
            cat > "$USB_SCRIPT" <<'GADGET'
#!/bin/sh
# HyperRig: the Pi's USB-C port as a network adapter (CDC NCM), put together of the kernel's parts. Written by setup.sh usb on.
set -eu
G=/sys/kernel/config/usb_gadget/hyperrig
[ -d /sys/kernel/config/usb_gadget ] || { modprobe libcomposite; mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config; }
[ -d "$G" ] && exit 0
port=$(ls /sys/class/udc 2>/dev/null | head -1)
[ -n "$port" ] || { echo "the USB port is no device: is the overlay in force (a restart after 'usb on')?"; exit 1; }
serial=$(awk '/^Serial/ {print $3}' /proc/cpuinfo)
tail=$(printf '%s' "${serial:-000001}" | tail -c 6 | sed 's/../&:/g; s/:$//')
mkdir "$G"
echo 0x1d6b > "$G/idVendor"                # the Linux Foundation's numbers for a gadget of several parts
echo 0x0104 > "$G/idProduct"
echo 0x0100 > "$G/bcdDevice"
echo 0x0200 > "$G/bcdUSB"
mkdir "$G/strings/0x409"
echo "${serial:-0}" > "$G/strings/0x409/serialnumber"
echo "HyperRig" > "$G/strings/0x409/manufacturer"
echo "HyperRig on a Raspberry Pi" > "$G/strings/0x409/product"
mkdir "$G/configs/c.1" "$G/configs/c.1/strings/0x409"
echo "Network" > "$G/configs/c.1/strings/0x409/configuration"
echo 250 > "$G/configs/c.1/MaxPower"
mkdir "$G/functions/ncm.usb0"
echo "02:48:52:$tail" > "$G/functions/ncm.usb0/host_addr"
echo "06:48:52:$tail" > "$G/functions/ncm.usb0/dev_addr"
ln -s "$G/functions/ncm.usb0" "$G/configs/c.1/"
echo "$port" > "$G/UDC"
GADGET
            chmod 755 "$USB_SCRIPT"
            cat > "$USB_UNIT" <<UNIT
[Unit]
Description=HyperRig: the USB-C port as a network adapter
After=systemd-modules-load.service sys-kernel-config.mount
Before=NetworkManager.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh $USB_SCRIPT

[Install]
WantedBy=multi-user.target
UNIT
            systemctl daemon-reload
            systemctl enable hyperrig-usb.service >/dev/null 2>&1
            if command -v nmcli >/dev/null 2>&1; then
                nmcli -t -f NAME connection show | grep -qx "$USB_PROFILE" && nmcli connection delete "$USB_PROFILE" >/dev/null
                nmcli connection add type ethernet ifname usb0 con-name "$USB_PROFILE" ipv4.method link-local ipv6.method link-local connection.autoconnect yes >/dev/null
                say "the network profile $USB_PROFILE is there for usb0"
            else
                say "no NetworkManager here: usb0 gets no address by itself"
            fi
            if [ -n "$(ls /sys/class/udc 2>/dev/null)" ]; then
                systemctl restart hyperrig-usb.service && say "the port is a network adapter now: a computer on the Pi's USB-C port sees it"
            else
                say "done: restart the Pi; a computer on its USB-C port then sees a network adapter"
            fi
            ;;
        off)
            systemctl disable --now hyperrig-usb.service >/dev/null 2>&1 || true
            G=/sys/kernel/config/usb_gadget/hyperrig
            if [ -d "$G" ]; then
                echo "" > "$G/UDC" 2>/dev/null || true
                rm -f "$G/configs/c.1/ncm.usb0"
                rmdir "$G/configs/c.1/strings/0x409" "$G/configs/c.1" "$G/functions/ncm.usb0" "$G/strings/0x409" "$G" 2>/dev/null || true
            fi
            sed -i "\\|^$USB_OVERLAY\$|d" "$CONFIG"
            rm -f "$USB_MODULES" "$USB_SCRIPT" "$USB_UNIT" /etc/modprobe.d/hyperrig-usb.conf
            systemctl daemon-reload
            if command -v nmcli >/dev/null 2>&1 && nmcli -t -f NAME connection show | grep -qx "$USB_PROFILE"; then nmcli connection delete "$USB_PROFILE" >/dev/null; fi
            say "the USB-C port is no network device any more; the port itself is as before after a restart of the Pi"
            ;;
        *) say "usb on or usb off"; exit 2 ;;
    esac
}

key() {
    need_root
    case "${1:-}" in
        on|off)
            owner=$(stat -c %U "$KEPT" 2>/dev/null || true)
            [ -e "$UNIT" ] && [ -n "$owner" ] || { say "HyperRig is not installed here: setup.sh service FOLDER first"; exit 1; }
            if [ "$1" = on ]; then
                if [ ! -s "$KEY" ]; then
                    ( umask 027; od -An -N32 -tx1 /dev/urandom | tr -d ' \n' > "$KEY"; echo >> "$KEY" )
                    chown root:"$owner" "$KEY"
                fi
                touch "$KEY_ON"
            else
                rm -f "$KEY_ON"
            fi
            unit "$owner"
            systemctl daemon-reload
            systemctl restart hyperrig.service
            if [ "$1" = on ]; then cat "$KEY"; else say open; fi
            ;;
        "")
            if [ -e "$KEY_ON" ] && [ -s "$KEY" ]; then cat "$KEY"; else say open; fi
            ;;
        *) say "key, key on or key off"; exit 2 ;;
    esac
}

remove() {
    need_root
    systemctl disable --now hyperrig.service 2>/dev/null || true
    rm -f "$UNIT"
    systemctl daemon-reload
    rm -rf "$PROGRAM"
    say "the service and the program are gone; the key ($KEY, if one was made) and what the pedal keeps ($KEPT) stay"
}

case "${1:-}" in
    report) report ;;
    base) base ;;
    rt) rt ;;
    stock) stock ;;
    prepare) prepare ;;
    service) service "${2:-}" ;;
    sound) sound "${2:-}" ;;
    usb) usb "${2:-}" ;;
    key) key "${2:-}" ;;
    remove) remove ;;
    *) sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
