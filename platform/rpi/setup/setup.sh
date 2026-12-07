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
#                             to /opt/hyperrig, a key is made in /etc/hyperrig/key when there is none, what the pedal keeps goes
#                             to /var/lib/hyperrig, and a service of the system starts it now and at every start of the Pi
#     sudo sh setup.sh sound on|mute|off   whether the service uses the Pisound: its input through the pedal to its outputs, the
#                             same with silent outputs (a trial that must not be heard), or not at all (as installed). An
#                             editor says the same to the service itself, and which card and which of its inputs.
#     sudo sh setup.sh key    the key, which an editor needs once to reach this Pi
#     sudo sh setup.sh remove the service and the program are taken away; the key and what the pedal keeps stay
#
# After `base` or `rt` the Pi has to be restarted. Each step says what it found and did.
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
    if [ ! -s "$KEY" ]; then
        ( umask 027; od -An -N32 -tx1 /dev/urandom | tr -d ' \n' > "$KEY"; echo >> "$KEY" )
        chown root:"$owner" "$KEY"
        say "a key was made: $KEY"
    fi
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
    cat > "$UNIT" <<EOF
[Unit]
Description=HyperRig: the pedal's sound and its console for an editor
After=network.target sound.target

[Service]
User=$owner
ExecStart=$PROGRAM/hr_service $PROGRAM/base-image.bin --key $KEY --flash $KEPT/flash.bin --settings $SETTINGS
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
    systemctl daemon-reload
    systemctl enable --now hyperrig.service
    say "HyperRig runs as the service hyperrig, for the user $owner, and starts with the Pi; an editor reaches it at port 5155 with the key (sudo sh setup.sh key)"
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

key() {
    need_root
    [ -s "$KEY" ] || { say "no key yet: it is made when the service is installed"; exit 1; }
    cat "$KEY"
}

remove() {
    need_root
    systemctl disable --now hyperrig.service 2>/dev/null || true
    rm -f "$UNIT"
    systemctl daemon-reload
    rm -rf "$PROGRAM"
    say "the service and the program are gone; the key ($KEY) and what the pedal keeps ($KEPT) stay"
}

case "${1:-}" in
    report) report ;;
    base) base ;;
    rt) rt ;;
    stock) stock ;;
    prepare) prepare ;;
    service) service "${2:-}" ;;
    sound) sound "${2:-}" ;;
    key) key ;;
    remove) remove ;;
    *) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
