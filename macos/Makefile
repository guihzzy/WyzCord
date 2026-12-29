# SPDX-License-Identifier: GPL-3.0-or-later
# One universal file. Needs Xcode's command line tools (xcode-select --install).
ARCHS ?= -arch arm64 -arch arm64e -arch x86_64  # Phoenix on Apple Silicon is arm64e
CFLAGS ?= -O2 -Wall -Wextra -mmacosx-version-min=13.0

SRC = wyzcord_mac.c ../preload/wyzcord_native.c

wyzcord_mac.dylib: $(SRC) native_builds.h native_prints.h native_prints_canary.h native_mac.c $(wildcard ../preload/core/* ../preload/ui/* ../preload/native/* ../plugins/*/native.*)
	cc $(CFLAGS) $(ARCHS) -dynamiclib -o $@.tmp $(SRC) -framework CoreFoundation -framework Security
	mv -f $@.tmp $@  # a new file, so a running Phoenix keeps its old copy

clean:
	rm -f wyzcord_mac.dylib
