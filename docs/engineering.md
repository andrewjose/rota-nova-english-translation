# Rota Nova in English — how it works (for software engineers)

*Middle level: for programmers who have not done ROM hacking or game development. Game- and console-specific
ideas are explained as they come up, by relating them to ordinary software. Plain summary:
[overview.md](overview.md); exact addresses and formats: [technical.md](technical.md).*

## 1. The starting point: what a DS game is

A DS cartridge image (`.nds`) is essentially **a container with a small filesystem plus two executables**:

- **arm9.bin** — the main program for the DS's ARM9 CPU, about 1.5 MB here. Think of it as a statically linked
  binary with no symbols: code, constant data and string literals all in one blob, loaded at RAM address
  0x02000000. A pointer to a string is simply the RAM address of its bytes.
- **arm7.bin** — sound and I/O; untouched.
- **the filesystem** (714 files) — event scripts, message files, pictures, movies. We read and rewrite it with the
  `ndspy` library, like editing files inside a zip.

Nothing is "source code" in a readable form. Everything was found by reading disassembled ARM code, watching memory
in an emulator, and testing hypotheses. Translating such a game is therefore two jobs: **translate the text**, and
**change the program** wherever it assumes Japanese.

## 2. Japanese text vs English text at the byte level

The game stores text in **Shift-JIS**, a legacy Japanese encoding (think of it as an older cousin of UTF-8). Japanese
characters take 2 bytes and are drawn 12 px wide; ASCII letters take 1 byte and are drawn 6 px wide. The Japanese
script used ASCII almost never, so code paths that handle single-byte text were rarely exercised — and several turned
out to be buggy or to assume "2 bytes = 1 character = 12 px". Most of the engine work below follows from that.

Two letters had a special meaning: the game's name-insertion codes are the ASCII letters **F** and **I** followed by a
selector ("FI" = first name, "FA" = family name...). In English, every capital F or I would have been eaten as a code.
The first patch moves those codes to two unused control bytes (0x1C/0x1D), so translators write `[FI]` and normal
letters print normally. This is like changing a template engine's escape character because your content now contains
the old one.

## 3. Where the text lives, and why "just replace the strings" doesn't work

| Text | Where | How it is referenced | Analogy |
|---|---|---|---|
| Story and event dialogue (24,619 lines) | `data/SC0–3.DK4`, one file per hero | inline in a **bytecode** program; jumps are byte offsets | strings embedded in compiled bytecode |
| System messages (3,668) + help pages (202) | `COMMON/MESFILE.DK4`, `COMMON/HELP.DK4` | by message number, through **offset tables** inside arm9 | an index file next to a data file |
| Menus, items, ports, ships, characters (~2,500) | inside arm9.bin | by **absolute pointers** scattered through the code and data tables | string literals in a binary, referenced by address |

English is usually longer than Japanese in bytes, so text cannot simply be overwritten in place. Each kind needs its
own "re-linker":

### Event scripts: a bytecode re-assembler

Each scenario file is an archive of ~300 small programs ("events": a conversation, a cut-scene, a tutorial). An event
is a stream of 16-bit instructions for the game's script interpreter: show dialogue (with speaker id and inline
text), show a choice menu, show one of 8 variants of a line depending on which officer speaks, test a flag, jump. The
jumps are **relative byte offsets**, so making one string longer moves every later instruction and breaks every jump
across it — exactly like inserting bytes into compiled code without relinking.

`tools/sc_tool.py` + `tools/scfmt.py` are therefore a small disassembler/assembler: they parse every instruction
(lengths mirror the game's own instruction walker), replace strings, then recompute every jump offset, the per-menu
string-offset tables and the event's size header. Each event is copied into a ~9 KB stack buffer when it runs, so
the tool warns if an event would exceed 0x2400 bytes (the largest English event is well under).

### Messages: rebuild the index

MESFILE is 41 chunks of up to 4 KB; arm9 holds a table "chunk *i* starts at message *n*" and a table of 3,668 16-bit
offsets inside the chunks. The game caches chunks in two 4 KB slots. The English messages need more than 41 × 4 KB in
total, so the tool repacks the chunks and, when needed, applies a 3-instruction patch that makes the cache use one
8 KB slot — like raising a page size and rebuilding the page table.

### arm9 strings: a relocating linker for literals

`names.csv` lists every translatable string in arm9 with its offset, its slot size, and **every place that points to
it** (found by scanning code and data for its address). Strings that still fit are written in place. Longer ones are
moved — first into gaps inside arm9 (padding and the reclaimed kana strings of the old name keyboard), then into a
new memory area — and every pointer is rewritten. That is a linker's relocation step, done on a binary that was never
meant to be relinked. A few fields are fixed-size records (e.g. cannon names, 15 bytes) and are only truncated or
padded.

## 4. Finding new memory: autoload sections and ITCM

The DS's ARM9 has two small, fast on-chip memories (**ITCM** for code, DTCM for data). The program can't load code
there directly from the cartridge, so the SDK's startup code copies a few blocks at boot from the end of arm9.bin to
their destinations, driven by a small table ("autoload list": destination, size). This is exactly like an ELF program
header table telling a loader which segments to copy where.

That gives us two tricks, both of which only edit the table and append bytes:

- **Grow the existing ITCM block.** Its data ends at 0x01FF9B20, and the next thing in ITCM (an overlay) starts at
  0x01FFA000, so ~1.2 KB in between is unused. New code goes there (the font code, hooks); we enlarge the block's size
  in the table, and fix the one literal the program uses to compute "where free ITCM starts" so its allocator doesn't
  hand that memory out.
- **Add a third autoload entry** to an unused 18 KB region higher in ITCM (0x01FFB880…), for relocated strings and
  the name-entry code. Verified unused by searching for any pointer into it.

Each added block starts with a 4-byte tag (`VWF1`, `NLF1`, `IPW1`, `BTW1`, `TPG1`) so a patch can tell whether it is
already installed: every patch is idempotent and refuses to run on bytes it doesn't recognise.

## 5. Hooks: monkey-patching machine code

Most code fixes follow one pattern. Find the single instruction where the game does the "Japanese-only" thing (e.g.
`x += 6` after drawing a letter), replace it with a **branch-with-link** (`bl`, a function call) into our own small
routine in ITCM, which does the right thing and returns. It is monkey-patching, but at the level of one 4-byte ARM
instruction: the replacement must fit exactly, must preserve the registers the surrounding code expects, and the
displaced instruction is re-executed in the hook when it is still needed. The new routines are written in ARM
assembly and assembled at build time with Keystone.

## 6. The variable-width font (VWF)

The game draws ASCII with a fixed 6 px advance: a monospace font. English in monospace wastes space and looks odd.
A **VWF** means: after drawing each letter, advance by *that letter's* width.

- **Data:** each glyph is 11 rows of one byte (one bit per pixel). The build computes each glyph's ink width, shifts
  glyphs to the left edge, and stores a 96-entry width table (letter width + 1 px spacing; digits stay 6 px so numbers
  still line up in columns; space 4 px).
- **Code:** three places advance the pen (the generic string drawer, the dialogue printer, and the help-page layout),
  and two measure strings (to size windows and centre text). Each gets a hook that looks up the table. The measuring
  function is replaced entirely, but it still returns its old unit ("half-width cells"), rounded up, so every caller
  that multiplies by 6 to size a window keeps working and is never too small.

Analogy: switching a terminal UI from a monospace to a proportional font without rewriting the UI — you patch the
"advance cursor" and "measure string" primitives and keep their contracts.

Real **descenders** came later: the font's baseline sat on the bottom row, so g/p/y were squashed. Every glyph moves
up one row (row 0 was empty in all of them) and seven letters are redrawn with tails. The widths don't change, so the
width table stays valid.

## 7. Bugs that English exposed

- **Pair buffering ("sail.R").** The dialogue surface draws single-byte letters two at a time (a performance trick
  that matched Japanese, where single-byte text was rare). At a line break it did not flush a half-filled pair, so the
  pending letter got drawn together with the *next* line's first letter, at the old position. In Japanese this was
  latent; in English it hit about 11,000 strings. Fix: hook the newline routine to flush first. A classic
  "forgot to flush the buffer before the state change" bug.
- **Help pages** were laid out in byte pairs too, swallowing the byte after an odd-length word (sometimes a line break
  or the string terminator). The layout is now patched to step one byte at a time, in pixels. Pages can only show 10
  rows (an 11th row writes past the drawing surface and kills the page's links), so the build wraps help text with an
  exact model of the patched layout and fails if a page would need more than 10 rows.
- **Numbers** were formatted as full-width (2-byte) digits by one of two `itoa` functions. One branch instruction
  redirects it to the ASCII one, which shares the same buffer and calling convention.
- **Button bars** sized each label slot as `(strlen / 2) * 12` px — "two bytes = one 12 px character" — and never
  cleared the strip, so narrow English left old pixels visible. A hook computes the real pixel width.
- **Sea-mode panels** use a different renderer (in an overlay) that only understands 2-byte codes and draws every
  pair as one 12 px glyph. The fix hooks its glyph lookup: a "code" whose first byte is ASCII (no Shift-JIS lead byte
  is below 0x81) is treated as two letters, and the hook builds a 12 px cell with both letters from the ASCII font.
  The text itself had to be laid out on the slots of that panel that are actually visible (the panel is a long strip
  cut into sprites, some of which are never shown); `tools/tilepanel_patch.py` generates those strings.
- **Item panel:** columns were printed at fixed x positions sized for Japanese, and printing clears to the right, so
  long categories were cut. A small hook reads the printer's pen position after the category and starts the next
  column 3 px later.

## 7b. A start-up race (melonDS white screen)

The DS has two CPUs that boot at the same time. The ARM9 program first zeroes its uninitialised-data area (bss); the
ARM7 program was loaded into main RAM at 0x02380000 and is still copying itself to its own memory from there. The
two regions overlap, so if the ARM9 gets there first it wipes code the ARM7 is running — a classic race between two
threads sharing memory without a barrier. Real hardware and DeSmuME happen to win the race; melonDS's timing loses it
and both screens stay white. (The diagnosis comes from damon-daemon's MIT-licensed v0.6 analysis.)

The fix is a wait: the call that starts the ARM9's start-up copy is redirected to a 12-instruction stub that polls a
word the ARM7 writes near the end of its copy, then continues. Two DS details make it fiddly: the ARM9 cannot read
that memory region at its normal address (the memory protection unit forbids it), so the stub reads a mirror
address; and that address is cached, so each poll invalidates the cache line first (like reading a memory-mapped
register through a cache). The stub gives up after about a million polls, so it can never hang. It lives right after
the end of the ARM9 program, inside the area that is zeroed afterwards — harmless, because it has finished by then.
It was verified with a small headless melonDS build (`tools/test/melonds/`).

## 7c. Layouts that assumed full-width characters

Two screens build their layout by padding text with characters, which only works when every character is 12 px:

- **Birthday calendar:** the game prints the whole calendar into an off-screen image, then copies 24 × 12 px cells
  out of it — one per day. With a proportional font, no string of spaces lines numbers up with those cells. The fix
  replaces five print calls with one routine that places each number at an exact pixel position from a table, and
  shows months as "Jan".."Dec".
- **Cannon picker:** a cell is one 144 px line shown on screen as two 72 px lines; the Japanese name was padded to
  exactly 72 px so the power value started line 2. The fix prints the name, moves the pen to x = 72 and prints the
  rest.

Both are small hooks in the ITCM pool. Lesson: when a UI is built by padding strings, a font change is a layout change.

**Text inside screenshots (v0.3.3).** Four About Online slides are photos of the PC game with Japanese windows in them. A
script finds the text pixels (they differ from the calm background next to them), fills them in from the pixels around
them the way a photo editor's healing brush does, and draws English with a 5-pixel font made for this. It may only use the
256 colours the picture already has, because the palette is part of the file. Where the English needed taller lines than
the Japanese (6 px instead of 5), one of the five chat lines was dropped.

**Labels that vanished (v0.3.3).** On the market's price screen 8 of 18 buttons were empty, although their text was
translated. The code centres a label with "half the slot minus 3 px per byte", a safe estimate for Japanese. English names have
more bytes than their width suggests, so the start position went negative and the drawing routine skipped the label. No text
check could see that; only looking at the screen did. The fix swaps the byte count for the measured width.

**The DS menu title.** The name shown by the console's own menu is not in the program but in a small "banner" block next to
the icon: six fixed-size UTF-16 fields, one per language, protected by a checksum. If the checksum is wrong the DS shows
no title, so the build recomputes it.

## 8. Name entry

The original keyboard is a grid of kana. The patch rewrites its data tables (labels and candidate lists) into a Latin
layout and adds three hooks: double the byte limit (8 two-byte characters → 16 letters), convert full-width letters
to 1-byte ASCII when the name is handed back to the game, and widen them again when the keyboard re-opens with an
existing name (the editor's caret logic assumes 2-byte characters). Since v0.3.3 the last two keys, which used to
open hiragana and katakana pages, type brackets instead (`--keep-kana` restores them). Before removing them we checked who
else uses the keyboard: villages ask for a password on it, and the game compares the typed text with a list of 24 words.
Those words were already translated, so they are typed in English and no player can get stuck without kana.

## 9. Pictures

Some text is baked into images: indexed-colour bitmaps (each pixel is a palette index, 16 or 256 colours), raw sprite
tiles, and the subtitles of the opening movies (LZ-compressed strips). For each one, a script removes the Japanese
(by refilling text pixels from the surrounding background or the repeating pattern of the plate), renders the English
label with a font matching the original style, maps it back to the palette indices of the original text colour and
shadow, and writes the file in exactly the original format. Movie strips are re-compressed (avoiding a
compression mode that is unsafe for video memory) and checked by decompressing.

Info-panel plates must keep their original width, because the game prints the value right after the plate; an
earlier version widened them and the value was drawn over the label ("Wate150"). Labels are now fitted into the
original width (smaller size or tighter letter spacing; "Wtr" as the one abbreviation).

This repository contains only those scripts; the 51 pictures are regenerated from the user's own ROM and compared
with SHA-1 hashes of the playtested results.

## 10. The pipeline and the public repository

`dk4.py init` dumps all text from a ROM into three CSVs; translators fill the `english` column; `dk4.py build` runs
every step above in a fixed order (string relocation → messages → control-code patch → font → other code patches →
pictures → scripts → ROM). Order matters because some patches grow the ITCM block and must come last.

A public repository may not contain the game's text or bytes. So:

- **English-only CSVs keyed by location**, each row carrying `src_sha1`, the SHA-1 of the Japanese line it
  translates. `build.py` re-dumps the Japanese from the user's ROM, joins by key and checks every hash: it is like a
  foreign key plus a checksum, so a wrong ROM or a shifted row is caught instead of silently mistranslating.
- **Patches check hashes, not bytes.** Before overwriting an instruction, a patch must confirm it is the instruction it
  expects. Instead of storing the original bytes, the code stores their SHA-1.
- The round trip (user ROM + English CSVs → working CSVs → build) produces a ROM byte-identical to the one built from
  the private working files.

## 11. How it was tested

- **Emulated unit tests** (Unicorn, a CPU emulator library): the game's own text functions were run on a RAM snapshot
  for all 30,887 strings, with traps for invalid memory access, buffer overruns and runaway loops. This is how the
  pair-buffer bug was measured and its fix verified.
- **Headless emulator playtests** (DeSmuME driven from Python): scripted play of all four routes, every building and
  help page, save/load. A kit pokes memory to warp the fleet, set gold, dates and story flags, and to trigger any event
  directly.
- **Event replay:** every text-bearing event was run in the game; each dialogue box was screenshotted and its ink
  compared with what the font should produce (18,877 boxes, 0 problems). 72 events first looked "stuck at a battle";
  they were waiting for a button on a full-screen picture, and a second pass with a timed press ran them to the end.
- **Forced lines (v0.3.2):** branches that need story flags were not reached by the replay. Instead of setting
  each flag, a hook rewrites the game's "next instruction" pointer, the way a debugger's "set next statement" works:
  the event starts normally, then jumps to each unseen line in turn, so the game's own code expands and draws it.
  For lines with eight alternative wordings, the instruction is edited in memory so all eight choices point at the
  wording under test. All 6,130 lines the replay had missed (2,590 of them behind story flags) were shown this
  way; two real problems (a doubled period after the company name, one stranded word) were found and fixed.
- **Mode and battle tests:** 46 menu screens, all four endings, and one story battle both won and lost.
- **melonDS** (headless, built from source) for the start-up fix.
- **Typesetting model** (`tools/typeset_check.py`): the printer's wrap rule was measured on the real code
  ("a character may only start at x ≤ 215 in the 228 px box"); every line is checked with default and worst-case
  names on every build.

## 12. Trade-offs

- Hooks instead of rewriting functions: minimal, reviewable changes, at the cost of being tied to exact addresses of
  this one ROM revision (enforced by the ROM hash).
- Fixed-width mode (`--no-vwf`) is kept but second-class: the English is written for the VWF.
- Rendering the pictures at build time keeps game art out of the repository, but ties byte-exact results to font
  versions (the build warns if they differ).
- The ITCM gap is nearly full (≈0.1 KB left below the region the test kit uses); new code goes into the 18 KB pool
  (2.2 KB used).
- The boot fix touches the cartridge's secure-area range; that is fine for decrypted dumps, emulators and flashcarts.
