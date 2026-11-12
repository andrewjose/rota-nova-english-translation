# Headless melonDS harness (boot-fix test)

`mhead` runs a ROM in the melonDS core without a GUI: direct boot, FreeBIOS, generated firmware, no JIT, no OpenGL.
It was used to reproduce the white-screen hang and to verify `tools/bootfix_patch.py` (see docs/technical.md).

```
mhead ROM.nds OUTDIR shot@600 START@900 A@1300 shot@2900 end@3000
```
`shot@N` writes `OUTDIR/fNNNNN.ppm` (both screens, 256x384) at frame N, `KEY@N` holds a key (A B SELECT START RIGHT
LEFT UP DOWN R L X Y) for 6 frames from frame N, `end@N` stops. Each shot also prints the ARM9/ARM7 PC, the word at
0x027F6DD8 (written by the ARM7 boot copy) and the first word at 0x02380000 (ARM7 entry).

## Build (Linux, tested with melonDS git 497aa6c)

```sh
git clone https://github.com/melonDS-emu/melonDS && cd melonDS && git checkout 497aa6c
cmake -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_QT_SDL=OFF -DENABLE_JIT=OFF -DENABLE_OGLRENDERER=OFF \
      -DENABLE_GDBSTUB=OFF -DENABLE_LTO=OFF
cmake --build build -j
cd /path/to/this/folder
M=/path/to/melonDS
g++ -std=c++17 -O2 -I$M/src -I$M/build/src mhead.cpp platform_stub.cpp \
    $M/build/src/libcore.a $M/build/src/teakra/src/libteakra.a -lpthread -o mhead
```

`platform_stub.cpp` is a minimal file/thread/semaphore implementation of melonDS's `Platform` interface (no audio,
video output, network or input devices). Expected result: an unpatched English build stays white on both screens
(ARM7 stuck in the BIOS, 0x02380000 zeroed, 0x027F6DD8 never written); with the boot fix it reaches the title,
menu, character select and the opening dialogue.
