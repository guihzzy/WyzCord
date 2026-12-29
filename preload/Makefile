# SPDX-License-Identifier: GPL-3.0-or-later
# This machine's CPU (`make`), or another one: make ARCH=aarch64 CC=aarch64-linux-gnu-gcc
# x86_64 builds wyzcord_preload.so, any other CPU wyzcord_preload.<arch>.so beside it, so one release carries both.
# On ARM64 wyzcord_native.c builds to nothing: only the network hooks are in.
ARCH ?= $(shell uname -m)
ifeq ($(ARCH),arm64)
override ARCH = aarch64
endif
ifeq ($(ARCH),x86_64)
LIB = wyzcord_preload.so
else
LIB = wyzcord_preload.$(ARCH).so
endif
CC = cc

$(LIB): wyzcord_preload.c wyzcord_native.c old_glibc.h $(wildcard core/* ui/* native/* ../plugins/*/native.*)
	$(CC) -O2 -Wall -Wextra -shared -fPIC -include old_glibc.h -o $@.tmp wyzcord_preload.c wyzcord_native.c -ldl
	mv -f $@.tmp $@  # a new file, so a running Phoenix keeps its old copy

clean:
	rm -f wyzcord_preload.so wyzcord_preload.*.so
