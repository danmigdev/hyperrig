# HyperRig's core for Linux: the effects of the pedal's firmware, as they are, with the layer of platform/rpi/core around them: the
# pedal's little that the effects read (hrcore), and a rig of one or two lines with cabs and a limiter (hrrig, hrcab, hrlimit, hrwav).
# For a PC (to develop and to test) and for a Raspberry Pi; nothing here has run on a Pi yet.
#
#     make -C platform/rpi OUT=/some/build/folder          the library, hr_render and hr_rig, with the C compiler of the machine
#     make -C platform/rpi OUT=... CC="clang --target=aarch64-linux-gnu -mcpu=cortex-a72" objects      for a Pi 4, compile only
#     make -C platform/rpi OUT=... loop                    hr_loop, the sound card's two directions as one loop (needs libasound2-dev)
#
# OUT has to be given: nothing is built into the source tree.

PRODUCT := ../../firmware/ultrarig/mini/product
# effects.c names the effects of its list; each is fx_NAME.c, and two of them use thirds.c and harmonizer.c.
EFFECTS := $(shell sed -n 's/^\#define EFFECTS(X) //p' $(PRODUCT)/effects.c | tr -d 'X()' )
FIRMWARE := $(PRODUCT)/effects.c $(foreach e,$(EFFECTS),$(PRODUCT)/fx_$(e).c) $(PRODUCT)/thirds.c $(PRODUCT)/harmonizer.c
CORE := core/hrcore.c core/hrwav.c core/hrcab.c core/hrlimit.c core/hrrig.c
CC ?= cc
CFLAGS ?= -O2 -std=c11 -Wall -Wextra
CPPFLAGS := -DHOST -D_DEFAULT_SOURCE -I$(PRODUCT) -Icore
# BASE=FOLDER adds the effects of the pedal's application: the folder that tools/lift_base_effects.py wrote (the translated C, which
# is not in Git). A preset can then say `base NAME`; the file base-image.bin of that folder is named by HR_BASE_IMAGE when a rig runs.
ifneq ($(BASE),)
CPPFLAGS += -DHR_BASE -DHR_MEMORY_DIRECT -I$(BASE)
CORE += core/hrbase.c
BASE_OBJECTS := $(OUT)/obj/lifted.o
endif
SOURCES := $(FIRMWARE) $(CORE)

ifeq ($(OUT),)
$(error OUT=FOLDER is needed: the build goes outside the source tree)
endif

OBJECTS := $(foreach s,$(SOURCES),$(OUT)/obj/$(notdir $(s:.c=.o))) $(BASE_OBJECTS)

all: $(OUT)/hr_render $(OUT)/hr_rig

objects: $(OBJECTS)

$(OUT)/libhrcore.a: $(OBJECTS)
	rm -f $@
	ar rcs $@ $^

$(OUT)/hr_render: tools/hr_render.c $(OUT)/libhrcore.a
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(OUT)/libhrcore.a -lm

$(OUT)/hr_rig: tools/hr_rig.c $(OUT)/libhrcore.a
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(OUT)/libhrcore.a -lm

# The sound card's loop needs the ALSA library (libasound2-dev): it is not part of `all`, which a PC without it can build.
loop: $(OUT)/hr_loop

$(OUT)/hr_loop: tools/hr_loop.c $(OUT)/libhrcore.a
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(OUT)/libhrcore.a -lasound -lm

# PEDAL=FOLDER (what tools/lift_base_pedal.py wrote) builds hr_pedal: the pedal's whole sound path over a file. A program of its
# own, with its own translated C; the pedal's memory is one array from address 0. Not part of `all`.
pedal: $(OUT)/hr_pedal

$(OUT)/obj/pedal-lifted.o: $(PEDAL)/lifted.c | $(OUT)/obj
	$(CC) -O2 -std=c11 -w -ffp-contract=off -fno-strict-aliasing -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -c $< -o $@

# core/hrfast.c: the capture's layers and head as C of this machine's own, in place of their translation. FAST_CHECK=N does the first N
# calls of each both ways and compares (a build for checking: every such call copies the pedal's RAM three times).
FAST_FLAGS := -O3 -std=c11 -Wall -Wextra -fno-strict-aliasing -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u
ifneq ($(FAST_CHECK),)
FAST_FLAGS += -DHR_FAST_CHECK=$(FAST_CHECK)
endif

$(OUT)/obj/pedal-fast.o: core/hrfast.c $(PEDAL)/lifted.h | $(OUT)/obj
	$(CC) $(FAST_FLAGS) -I$(PEDAL) -c $< -o $@

$(OUT)/hr_pedal: tools/hr_pedal.c core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h core/hrwav.c $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o
	$(CC) $(CFLAGS) $(if $(FAST_CHECK),-DHR_FAST_CHECK=$(FAST_CHECK)) -fno-strict-aliasing -D_DEFAULT_SOURCE -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -Icore -o $@ tools/hr_pedal.c core/hrpedal.c core/hrfft.c core/hrtune.c core/hrnam.c core/hrwav.c $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o -lm

# Test the first split in both banks of the translated application, without a sound card.
split-input-check: $(OUT)/hr_split_input_check
	$< $(PEDAL)/base-image.bin P
	$< $(PEDAL)/base-image.bin Q

$(OUT)/hr_split_input_check: ../../tests/rpi_split_input.c core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o
	$(CC) $(CFLAGS) -fno-strict-aliasing -D_DEFAULT_SOURCE -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -Icore -o $@ $(filter %.c %.o,$^) -lm

# hr_fast_try: core/hrfast.c against the translation on made-up records, every call both ways (tools/hr_fast_try.c). With
# PEDAL=FOLDER, like hr_pedal. Not part of `all`.
fast-try: $(OUT)/hr_fast_try

$(OUT)/obj/fast-try.o: core/hrfast.c $(PEDAL)/lifted.h | $(OUT)/obj
	$(CC) $(filter-out -DHR_FAST_CHECK=%,$(FAST_FLAGS)) -DHR_FAST_CHECK=4000000000 -I$(PEDAL) -c $< -o $@

$(OUT)/hr_fast_try: tools/hr_fast_try.c core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h $(OUT)/obj/pedal-lifted.o $(OUT)/obj/fast-try.o
	$(CC) $(CFLAGS) -fno-strict-aliasing -D_DEFAULT_SOURCE -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -Icore -o $@ tools/hr_fast_try.c core/hrpedal.c core/hrfft.c core/hrtune.c core/hrnam.c $(OUT)/obj/pedal-lifted.o $(OUT)/obj/fast-try.o -lm

# hr_main_try: the application's main task turn by turn, the pedal's memory written around the turns that are asked for, for
# tools/lift_check_main.py (tools/hr_main_try.c). With PEDAL=FOLDER, like hr_pedal. Not part of `all`.
main-try: $(OUT)/hr_main_try

$(OUT)/hr_main_try: tools/hr_main_try.c core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o
	$(CC) $(CFLAGS) -fno-strict-aliasing -D_DEFAULT_SOURCE -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -Icore -o $@ tools/hr_main_try.c core/hrpedal.c core/hrfft.c core/hrtune.c core/hrnam.c $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o -lm

# hr_service: HyperRig on a Raspberry Pi as a program: the pedal's console on a TCP port for an editor, behind a key, and the
# pedal's sound through a sound card when it is built with ALSA=1 (the ALSA library, libasound2-dev). With PEDAL=FOLDER, like hr_pedal.
service: $(OUT)/hr_service

$(OUT)/hr_service $(OUT)/hr_instruments_check: ../../firmware/ultrarig/mini/product/input.h

# Run on the build host with a native service and disposable flash files.
actions-check: $(OUT)/hr_service
	python3 ../../tests/rpi_actions.py $< $(PEDAL)/base-image.bin

instruments-check: $(OUT)/hr_instruments_check
	$< $(PEDAL)/base-image.bin

$(OUT)/hr_instruments_check: ../../tests/rpi_instruments.c tools/hr_service.c tools/hr_actions.h core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h core/hrkey.c core/hrkey.h core/hrws.c core/hrws.h $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o
	$(CC) $(CFLAGS) -fno-strict-aliasing -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u -I$(PEDAL) -Icore -o $@ $(filter-out tools/hr_service.c,$(filter %.c %.o,$^)) -pthread -lm

ifneq ($(ALSA),)
SERVICE_CARD := -DHR_ALSA
SERVICE_LIBRARIES := -lasound
endif

$(OUT)/hr_service: tools/hr_service.c tools/hr_actions.h core/hrpedal.c core/hrpedal.h core/hrfft.c core/hrfft.h core/hrtune.c core/hrtune.h core/hrnam.c core/hrnam.h core/hrkey.c core/hrkey.h core/hrws.c core/hrws.h $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o
	$(CC) $(CFLAGS) -fno-strict-aliasing -DHR_MEMORY_DIRECT -DHR_MEMORY_BASE=0u $(SERVICE_CARD) -I$(PEDAL) -Icore -o $@ tools/hr_service.c core/hrpedal.c core/hrfft.c core/hrtune.c core/hrnam.c core/hrkey.c core/hrws.c $(OUT)/obj/pedal-lifted.o $(OUT)/obj/pedal-fast.o $(SERVICE_LIBRARIES) -pthread -lm

# the translated C: one operation of numbers with a point at a time, as on the pedal, and no warnings asked of machine-written code
$(OUT)/obj/lifted.o: $(BASE)/lifted.c | $(OUT)/obj
	$(CC) -O2 -std=c11 -w -ffp-contract=off -fno-strict-aliasing $(CPPFLAGS) -c $< -o $@

$(OUT)/obj/%.o: $(PRODUCT)/%.c | $(OUT)/obj
	$(CC) $(CFLAGS) $(CPPFLAGS) -c $< -o $@

$(OUT)/obj/%.o: core/%.c $(wildcard core/*.h) | $(OUT)/obj
	$(CC) $(CFLAGS) $(CPPFLAGS) -c $< -o $@

$(OUT)/obj:
	mkdir -p $@

.PHONY: all objects loop pedal fast-try main-try service split-input-check instruments-check actions-check
