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
SOURCES := $(FIRMWARE) $(CORE)
CC ?= cc
CFLAGS ?= -O2 -std=c11 -Wall -Wextra
CPPFLAGS := -DHOST -D_DEFAULT_SOURCE -I$(PRODUCT) -Icore

ifeq ($(OUT),)
$(error OUT=FOLDER is needed: the build goes outside the source tree)
endif

OBJECTS := $(foreach s,$(SOURCES),$(OUT)/obj/$(notdir $(s:.c=.o)))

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

$(OUT)/obj/%.o: $(PRODUCT)/%.c | $(OUT)/obj
	$(CC) $(CFLAGS) $(CPPFLAGS) -c $< -o $@

$(OUT)/obj/%.o: core/%.c $(wildcard core/*.h) | $(OUT)/obj
	$(CC) $(CFLAGS) $(CPPFLAGS) -c $< -o $@

$(OUT)/obj:
	mkdir -p $@

.PHONY: all objects loop
