#!/bin/sh
# Read-only inspection for an existing MIDI-hub installation. No GPIO request.
# Only stdout is written; save it by explicit shell redirection if desired.
LC_ALL=C
export LC_ALL
if [ "$#" -ne 0 ]; then
    printf '%s\n' 'usage: sh diagnose.sh (no options; no execute mode)'
    exit 2
fi
if ! command -v id >/dev/null 2>&1; then
    printf '%s\n' 'status=uid_check_unavailable'
    exit 2
fi
if ! diagnostic_uid=$(id -u 2>/dev/null); then
    printf '%s\n' 'status=uid_check_failed'
    exit 2
fi
case "$diagnostic_uid" in ''|*[!0-9]*) printf '%s\n' 'status=uid_check_invalid'; exit 2;; esac
if [ "$diagnostic_uid" = 0 ]; then
    printf '%s\n' 'status=run_as_normal_user_without_sudo'
    exit 2
fi
printf '%s\n' 'schema=hyperrig-pi3-readonly-1' 'midi_hub_configuration_touched=no' \
    'gpio_line_requests=no' 'automatic_installation=no'
if command -v uname >/dev/null 2>&1; then
    printf 'kernel_name=%s\n' "$(uname -s)"
    printf 'kernel_release=%s\n' "$(uname -r)"
    printf 'machine=%s\n' "$(uname -m)"
else
    printf '%s\n' 'kernel=unknown_uname_unavailable'
fi
if command -v getconf >/dev/null 2>&1; then
    printf 'userspace_bits=%s\n' "$(getconf LONG_BIT 2>/dev/null)"
fi
compiler=
for candidate in cc gcc clang; do
    if command -v "$candidate" >/dev/null 2>&1; then compiler=$candidate; break; fi
done
if [ -n "$compiler" ]; then
    printf 'compiler_command=%s\n' "$compiler"
    if printf '%s\n' 'int main(void) { return 0; }' | \
        "$compiler" -std=c11 -x c -fsyntax-only - >/dev/null 2>&1; then
        printf '%s\n' 'compiler_c11_syntax=yes'
        if printf '%s\n' '#include <linux/gpio.h>' | \
            "$compiler" -std=c11 -x c -fsyntax-only - >/dev/null 2>&1; then
            printf '%s\n' 'linux_gpio_header=yes'
            if printf '%s\n' '#include <linux/gpio.h>' \
                '#include <stddef.h>' \
                '_Static_assert(sizeof(struct gpiochip_info)==68, "chip ABI");' \
                '_Static_assert(sizeof(struct gpio_v2_line_info)==256, "line ABI");' \
                '_Static_assert(offsetof(struct gpio_v2_line_info,offset)==64, "offset ABI");' \
                '_Static_assert(offsetof(struct gpio_v2_line_info,flags)==72, "flags ABI");' \
                '_Static_assert(GPIO_GET_CHIPINFO_IOCTL==0x8044B401UL, "chip ioctl");' \
                '_Static_assert(GPIO_V2_GET_LINEINFO_IOCTL==0xC100B405UL, "line ioctl");' \
                'void check(void) {' \
                'struct gpio_v2_line_info a = {0}; struct gpio_v2_line_request b = {0};' \
                '(void)a; (void)b; (void)GPIO_GET_CHIPINFO_IOCTL;' \
                '(void)GPIO_V2_GET_LINEINFO_IOCTL; (void)GPIO_V2_GET_LINE_IOCTL;' \
                '(void)GPIO_V2_LINE_FLAG_USED; (void)GPIO_V2_LINE_FLAG_OPEN_DRAIN;' \
                '(void)GPIO_V2_LINE_FLAG_BIAS_DISABLED; }' | \
                "$compiler" -std=c11 -x c -fsyntax-only - >/dev/null 2>&1; then
                printf '%s\n' 'linux_gpio_v2_header_symbols=yes'
            else printf '%s\n' 'linux_gpio_v2_header_symbols=no'; fi
        else printf '%s\n' 'linux_gpio_header=no'; fi
    else printf '%s\n' 'compiler_c11_syntax=no'; fi
else
    printf '%s\n' 'compiler_command=unavailable' 'linux_gpio_header=not_checked'
fi
script_dir=${0%/*}
if [ "$script_dir" = "$0" ]; then script_dir=.; fi
if command -v python3 >/dev/null 2>&1; then
    # Isolated stdlib only: no sitecustomize, user modules or bytecode writes.
    if ! python3 -I -S -B "$script_dir/diagnose_gpio.py"; then
        printf '%s\n' 'gpio_metadata=helper_failed_no_privilege_escalation'
    fi
else
    printf '%s\n' 'python3=unavailable' 'model=not_checked' 'gpio_metadata=not_checked'
    count=0
    for node in /dev/gpiochip*; do
        if [ -c "$node" ]; then
            count=$((count+1))
            if [ "$count" -gt 16 ]; then break; fi
            printf 'gpio_node=%s\n' "${node##*/}"
        fi
    done
    printf '%s\n' 'gpio_occupation=unknown_without_metadata_reader'
fi
printf '%s\n' 'usbkey_execute=not_run' 'diagnostic_complete=yes'
