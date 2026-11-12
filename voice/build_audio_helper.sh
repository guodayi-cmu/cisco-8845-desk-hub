#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")/.."
mkdir -p build
libdir=$(pkg-config --variable=libdir libpjproject)
includedir=$(pkg-config --variable=includedir libpjproject)
set -- "$libdir"/libpjmedia-audiodev-*.a "$libdir"/libpjmedia-*-apple-darwin*.a "$libdir"/libpj-*.a
clang -Wall -Wextra voice/vendor/pj_audio_devices.c \
    -I"$includedir" -DPJ_AUTOCONF=1 -DPJ_IS_BIG_ENDIAN=0 -DPJ_IS_LITTLE_ENDIAN=1 \
    "$@" -framework CoreAudio -framework AudioToolbox -framework AudioUnit -framework Foundation \
    -o build/pj-audio-devices
