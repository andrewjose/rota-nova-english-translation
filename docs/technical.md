# Rota Nova in English — technical reference

*Deep level, for ROM hackers and reverse engineers. Addresses are ARM9 RAM addresses unless noted; for the static
arm9 image, **file offset = RAM − 0x02000000**. Plain summary: [overview.md](overview.md); concepts explained:
[engineering.md](engineering.md).*

## 1. Input ROM

| | |
|---|---|
| Title / code | Daikoukai Jidai IV: Rota Nova, ADKJ (Japan) |
| Size | 67,108,864 bytes |
| SHA-1 | `57000b53914b27e20598fe35d6ed2abbb5905cdd` |
| MD5 | `1bed97424d9f9f50401d80a0afdd0444` |
| CRC32 | `446D516B` |
| arm9 | 1,516,760 bytes, module params at file 0xB4C; autoload list ITCM 0x01FF8000 size 0x1B20, DTCM 0x027E0000 size 0x660 |

`repo_csv.py`, `dk4.py build` (via `original.sha1`) and every patch (via per-site SHA-1) refuse other inputs.
The output written by `ndspy` is 60,438,792 bytes (trailing padding not kept).

## 2. Build order (`dk4.py build`)

1. **names.csv → arm9** (`tools/ne_patches.build_arm9`): fixed fields, in-place strings, relocation (in-image free
   space first, then the ITCM pool), pointer rewrite, Latin name entry, pool autoload entry, verification.
   1b. `bday_patch` (birthday calendar) and `cannonpick_patch` (cannon picker), both in the ITCM pool.
2. **MESFILE / HELP** (`tools/mes_tool.py build`): HELP text word-wrapped by `help_wrap.wrap_checked` (VWF table of
   the original arm9, or 6 px with `--no-vwf`); entry/offset tables in arm9; 8 KB cache patch when needed.
3. **F/I patch** (2 bytes, below).
4. **arm9 code, in this order** (several grow the ITCM block, so order is fixed): `vwf.apply_vwf`
   (or `apply_help_fix` with `--no-vwf`) → `font_descender_patch` → `nlflush_patch` → `numfmt_patch` →
   `itempanel_patch` → `btnlabel_patch` (VWF only) → `tilepanel_patch` → `bootfix_patch` (**last**: it appends a stub
   after the end of arm9, so nothing may grow an autoload block after it).
5. **typeset_check** report (never fails the build).
6. **Graphics** (`graphics/graphics_step.apply`): regenerate 51 files from the original ones, compare with
   `manifest.json`, copy.
7. **SC0–3** (`tools/sc_tool.py build` + `check` per file).
8. Assemble with ndspy (only changed files are replaced); `banner_patch` rewrites the banner titles.

Measured result of the v0.3.3 build (MD5 `17d19da648b60822bc61904f8857b0c8`, CRC32 `4E8BA7A4`, 60,438,792 B; v0.3.2 was
`aa0b1a57d134b85a5274e0e2dc038c94`): 235 arm9 strings moved (all in-image, 7,169 B in-image free left), name-entry pool 1,372 B of
18,240 B plus BDY1/CPK1/CTL1, MESFILE 182,328 B in 41 entries with the 8 KB cache patch, HELP 47,412 B, SC0 +18,864 B /
SC1 +21,812 / SC2 +21,172 / SC3 +14,748, 0 oversize events, typeset summary all 0. Files that differ from v0.3.2: arm9, banner,
MESFILE, `__marker`, `kbj04`, `kbj08`, `Online24/27/31/33`; SC0–3, HELP, arm7 and overlay 0 are identical.

## 3. Public data format and hash verification

- `translations/script_SC{0..3}_en.csv`: `file, block, ins, slot, kind, speaker, pos, src_sha1, english`
- `translations/messages_en.csv`: `file, entry, index, src_sha1, english`
- `translations/names_en.csv`: `offset, ram_addr, group, ref_type, max_bytes, ref_sites, table(base/stride), src_sha1, english`
  (non-ASCII English, only in 11 UI rows: full-width percent sign, circle/cross marks, written as `\uXXXX`).

`src_sha1` = SHA-1 of the UTF-8 encoding of the source cell exactly as `dk4.py init` dumps it (`sc_tool.t_decode`
escapes `{XX}`/`{XXXX}` and `\n`; `mes_tool.bytes_to_text` escapes `\xHH`, `\\`, `\n`, HELP links as `{label:N}`;
names: cp932 C string at `offset`, newline written as `\n`). `repo_csv.make_project` dumps the ROM, joins by key,
verifies hash and the structural columns (`kind`, `speaker`, `pos`), and writes the working CSVs (identical, cell for
cell, to the private ones). `repo_csv.py export` is the inverse.

Patch modules store `SHA-1(original bytes)` per site instead of the bytes, computed over exactly the range that is
checked (4 bytes for one instruction, 12–16 for a function prologue, 1,045 for the ASCII font).

## 4. Text containers

### 4.1 ILNK (MESFILE.DK4, HELP.DK4, SC0–3.DK4)
`"ILNK"`, `u32 n`, `u32 off[n+1]` (absolute; `off[0] = 8 + 4(n+1)`, `off[n] = file size`), then the entries.

### 4.2 Event scripts `data/SC0–3.DK4` (one per hero: Rafael, Hoodlum, Lil, Maria)
343 / 325 / 336 / 303 blocks; event id N = block N−1. Block: `"CS"` + 2 bytes, `u32 size`, `size` bytes of code,
zero padding to 4. Code = little-endian u16 words, `class = hw >> 13`, `sub = (hw >> 8) & 0x1F`; lengths mirror the
walker 0x0202A510:

| hw | Meaning | Layout |
|---|---|---|
| 0x00xx | end (`u16 0`) / op (4 B) | |
| 0x01xx–0x04xx | jump | `u16 rel`; target = pos + 4 + rel (forward only) |
| 0x21xx / 0x22xx | 2 / 3-option menu (`choice1`) | `u16 off[n]`, strings at pos + 2 + 2n + off; mask bit (7−i) set = option i is an external message id |
| 0x40xx | dialogue (`text`) | `u16 0xFFFF`, u8, u8 speaker, inline C string, pad to even; other u16 = message reference (6 B) |
| 0x41xx | 8-variant line (`choice`) | `u16 off[8]`, `u16 speaker` at +18, strings at pos + 0x14 + off; mask as above |
| others | 2–8 B ops | see `scfmt.decode_one` |

Speaker = index into the character table (`names.csv` table 0x02120B80, stride 0x20), identical in all four files
(0 Rafael, 1 Hoodlum, 2 Lil, 3 Maria, 4 Genas, 5 Klau ...; 254 narrator; 0xD000+ = 8-variant officer lines).
Rebuild (`scfmt.build_block`): re-encode strings (choice slots that shared an offset keep sharing it only while equal),
recompute every jump and string offset table, size header and padding. An unchanged block rebuilds byte-identical.
The runner 0x02023E04 copies an event into a stack frame of 0x241C bytes → keep blocks ≤ 0x2400.

### 4.3 MESFILE (`COMMON/MESFILE.DK4`)
41 ILNK entries; arm9 table 0x0214186C = 41 × `{u16 first_msg, u16 entry_size}`, 0x02141910 = 3,668 × `u16`
offset in entry (+ 0 sentinel at 0x021435B8). Message padding: if `len % 4`: NUL + spaces to a multiple of 4, else
nothing; empty = `00 20 20 20`. `getMessage` 0x020534F4, `entryForMsg` 0x02053628 (41 is hard-coded:
`cmp r3,#0x29`). Messages are copied to `this+0x2030` (0x0229070C) → max 679 bytes. An entry holding one message
at offset 0 breaks the length computation, so the packer moves one message in from the previous entry.
**8 KB cache patch** in `slotFor` 0x020535E0 (file 0x535FC `cmp r3,#1`, 0x53604 `mov r0,#0`, 0x53608 `bx lr`): one
8 KB slot instead of two 4 KB ones; applied automatically when the text no longer fits 41 × 4 KB (the case in v0.3.1).

### 4.4 HELP (`COMMON/HELP.DK4`)
202 ILNK entries, content + 1–4 NUL to a multiple of 4. Links: `{` label `:` page-byte `}` (CSV `{label:N}`).
Buffer 0x02233040, limit < 0x4740 bytes. Layout 0x0207CE1C draws row r at y = 12r on a 256 × 128 surface
(created at 0x0207D218); the link hit-rect table 0x02119324 has 10 rows. **Rows ≥ 10 overrun the surface** (page
fails to open, dead links), so `help_wrap.check` fails the build above 10 rows.

### 4.5 arm9 strings (`names.csv`)
2,542 rows; `ref_type`: `table` (pointer in a table), `literal` (pointer in a literal pool), `data_ptr`, `fixed`
(fixed-size field written in place, e.g. cannon names 15 B), and combinations. `ref_sites` = file offsets of every
pointer, verified to hold `0x02000000 + offset` before rewriting. Rows owned by name entry (group `name_entry_kana`
and the two extra-row labels 0x0215515C / 0x02155188) are rewritten by the name-entry patch and their slots reclaimed.
Capacity measured with filler text: 1.5× the Japanese bytes in default mode (1.6× `--repack`, 1.7× `--repack --align 1`).

## 5. Control codes and tokens

F/I expander 0x02053914: `F` + `A/I/O/U`, `I` + one byte. Patched comparisons (always applied):

| Site (RAM) | File | Original | New |
|---|---|---|---|
| 0x0205397C | 0x5397C | `cmp r1, #0x46` ('F') | `cmp r1, #0x1C` |
| 0x02053A44 | 0x53A44 | `cmp r1, #0x49` ('I') | `cmp r1, #0x1D` |

CSV tokens: `[FI]` first, `[FA]` last, `[FU]` first + middle + last, `[FO]` company/faction, `[IC]` first-person
pronoun (`0x1D 'C'`; English rows just write "I"). Builders convert `[Fx]` → `0x1C x`, `[Ix]` → `0x1D x` (the Japanese
rows' bare `Fx`/`Ix` likewise). Defaults: SC0 Rafael/–/Castor/"Castor & Co.", SC1 Hoodlum/Joakim/Bergstrom/
"Bergstrom Navy", SC2 Lil/–/Argot/"Argot & Co.", SC3 Maria/Huamei/Li/"Li Family". Name-entry limits 16 bytes
(First/Middle/Last), 18 (Faction).

### Name decisions
Hero and companion names use Koei's own English name cards from the opening movie, exactly: Rafael Castor, Hoodlum
Joakim Bergstrom ("Bergstrom Navy"), Lil Argot, Maria Huamei Li, Camille Overijssel (observation credited to
damon-daemon's v0.6 analysis). Historical corrections only: Coen (modelled on J. P. Coen) and the Netherlands (not
Holland). `glossary.csv` is authoritative; `typeset_check` uses these as the default names.

## 6. Fonts and text drawing

- ASCII font 0x02125A60: 95 glyphs (0x21–0x7F) × 11 bytes, 1 bpp, MSB = left, 6 px cell. Fetch 0x020D1820 copies 11
  rows and zeroes row 12; DrawString's per-char routine 0x020D16B4 draws 11 rows into a 12 px pitch.
- KANJI.FNT: 3,340 glyphs 11 × 11, 22 bytes each, mapped by the SJIS code table at 0x02125EC4.
- DrawString 0x020D1604; measure 0x020CF348 (`r0` str, `r1` *count, `r2` *hasSJIS → half-width units);
  printer 0x020D5404 (writer 0x020D5160); printer newline 0x020D596C.
- Wrap rule (measured in Unicorn): before drawing a char the printer breaks if `right ≤ x + 2·6`; with the 228 px
  dialogue box a char may only **start** at x ≤ 215. Box 228 × 4 lines (more lines page). Menus ≤ 252 px.
- Mode-5 surfaces (dialogue; vtable 0x021603E4, derived 0x02152DB8) buffer single-byte chars in pairs:
  char-draw 0x020D4DA8 stores pending (obj+0x3C x, +0x40 y, +0x44 char); flush 0x020D4EC4 draws the pair.

## 7. arm9 code patches

ITCM layout after the build (all appended to the SDK ITCM autoload block, which originally ended at 0x01FF9B20;
overlay 0 is linked at 0x01FFA000; 0x01FF9F00 is kept free for the test kit's trampoline):

| Block | Address | Size | Module |
|---|---|---|---|
| `VWF1` | 0x01FF9B20 | 448 | vwf.py: width routine `vwf_w`, 96-byte table at +32, `ds_adv`, `pr_adv`, `help_acc`, `units0`, `measure` |
| `NLF1` | 0x01FF9CE0 | 64 | nlflush_patch.py |
| `IPW1` | 0x01FF9D20 | 64 | itempanel_patch.py (two 5-word helpers) |
| `BTW1` | 0x01FF9D60 | 96 | btnlabel_patch.py |
| `TPG1` | 0x01FF9DC0 | 192 | tilepanel_patch.py (41 words + 24-byte glyph buffer) |
| end | 0x01FF9E80 | | ITCM autoload size 0x1B20 → 0x1E80 |

Growing the block: insert at `file(ITCM data) + size`, add to the entry's size, shift the module-params autoload
list pointers if the list moved, and replace the single literal holding the old end (the `OS_GetInitArenaLo(ITCM)`
literal at 0x020E45E4) with the new end. Each module asserts exactly one such literal.

**ITCM pool** (`ne_patches`): a third autoload entry `{0x01FFB880, N, 0}`; 0x01FFB880–0x01FFFFC0 (18,240 B) is free
(overlay 0 occupies 0x01FFA000–0x01FFB860 + 0x20 BSS; no pointer into the range; the only allocator is the main-arena
heap). The pool data is appended after the DTCM data and the list moved behind it. crt0's copy loop (0x020009E0)
runs before BSS clearing.

### 7.1 VWF (`tools/vwf.py`)
| Site | Original | New |
|---|---|---|
| 0x020D169C | `add r5,r5,#6` (DrawString advance) | `bl ds_adv` |
| 0x020D57E4 | `ldr r2,[sp,#0x34]` (printer cell width) | `bl pr_adv` (width[c] only when cell = 6) |
| 0x020CF348 | measure entry | `b measure` (2·SJIS + ceil(asciiPx/6) units; never larger than the original) |
| 0x020D52F8 | `bl 0x020CED28` (strlen, centering) | `bl units0` |
| 0x0207CED4, CF0C, CF3C, CF40, CF50, CF54, CF74, CF84, CBF8, D00C | HELP layout | column counter in px, wrap at x ≥ 241, link width/hit-rect ×1 |
| 0x0207CFD0–0x0207D008 (15 words) | HELP pair copy | one byte at a time, advance by width |

Font data: glyphs left-aligned, advance = ink + 1, digits 6 px (tabular), space 4, `_` drawn, `I` with serifs.
`apply_help_fix` (`--no-vwf`) installs the same HELP changes with an all-6 table.

### 7.2 Descenders and punctuation (`tools/font_descender_patch.py`, data only)
All glyphs except `_` move up one row (row 0 was blank in all 95); baseline row 9; `g j p q y , ;` redrawn with
1-row descenders inside their original ink columns. Punctuation step: `~` (was an overline) → tilde on rows 4–6;
`"` and `'` → straight marks rows 1–3, VWF advance updated (`"` 5→4, `'` 3→2). Accepts the v0.1 VWF font or the
original font (`--no-vwf`), identified by SHA-1; idempotent.

### 7.3 Newline flush (`tools/nlflush_patch.py`)
Hook at 0x020D596C → NLF1: if `obj->vtable[3] == 0x020D4DA8` call `flush(obj, 0)`, then re-execute the original
`push {r4, lr}` and branch to 0x020D5970. Covers explicit `\n` and auto-wrap. 10,990 strings were affected in v0.1.

### 7.4 Numbers (`tools/numfmt_patch.py`)
`itoa_sjis` 0x020ABF50 (77 callers; digits `0x82, 0x4F+d`) first word → `b 0x020ABEE4` (`itoa_ascii`, same ring
buffer 0x022A44EC, same convention).

### 7.5 Button bar (`tools/btnlabel_patch.py`)
Bar 0x020CA890 → slot 0x020CA780; slot width was `(strlen >> 1) * 12` at 0x020CA7A4–0x020CA7B0. New: `bl BTW1`
(pixel width: ASCII via `vwf_w`, SJIS 12, rounded up to even), `mov r4,r0`, `mov r0,#0xc`, `nop`.

### 7.6 Sea-mode tile panels (`tools/tilepanel_patch.py`)
Overlay-0 renderer 0x01FFB4BC reads 2-byte codes, glyph lookup 0x020D198C (code → 22-byte 11 × 11 cell), draws
12 px apart into one 16 px strip cut into 32 × 16 OBJs. Hook at 0x020D198C → TPG1: a code with high byte
0x20–0x7F is two ASCII chars → cell with c1 at px 0–4 and c2 at 6–10 from the ASCII font; otherwise re-execute
`stmdb sp!,{lr}` and continue at 0x020D1990. The other caller (0x01FF83AC) passes only SJIS.
Visible slots (12 px each, 2 chars): Info/Explore rows start at slot 0, 16, 32, 56, 72, 96, 120, 144 with 13 | 16, 18,
16, 18, 18, 18, 5 visible; Attack 0, 16, 40, 56, 80, 104 with 16 | 21, 16, 21, 21, 21. Strings (even length) are
generated by `tilepanel_patch.names_rows()` for names rows 0x147540, 0x147674, 0x147778, 0x147828, 0x147F34
("No foes in range", padded to 32 chars because its sprite is not cleared) and the dead copies 0x15F72C, 0x15F870.

### 7.7 Item panel (`tools/itempanel_patch.py`)
Popup 0x0204E3F0 and list 0x0204D594 print line 2 at fixed x on a 144 px surface: category 0 | room 0x34 |
"Effect" 0x68 | value 0x84/0x86; each print clears to the right. v0.3: `mov r2,#0x68` → `#0x65` at 0x0204D6C4 and
0x0204E4C0. v0.3.1: `mov r2,#0x34` at 0x0204D698 / 0x0204E494 → `bl ipw_list` / `bl ipw_popup`:
`r2 = max(0x3B, [sp + 0x30 / 0x24] + 3)` (printer pen x on the caller's stack). Accepts original or v0.3 bytes.

### 7.8 Latin name entry (`tools/ne_patches.py`)
`CTextPadView` (vtable 0x021558CC; run 0x020AFBB0), keys from `char*` table 0x02155408 (49 keys), candidate rows
0x0215FE4C (50 × `{u16 lo, u16 hi, base*, variants*}`), extra rows 0x02155250. New layout A–Y | Z . , ' - 0–9 ! ? & / space |
alphabet page, symbol page, `(`, `)`; kanji ranges zeroed. With `KEEP_KANA` (`--keep-kana`, the
v0.1–v0.3.2 layout) the last two keys are hiragana (84) and katakana (87) pages instead; the flag changes only labels,
rows and pool data. Other user of the pad: village passwords (0x020AE960, called from 0x02078AF0; `strcmp` 0x020CECF0 with
the 24-entry table 0x021192A8, group `village_answers`, already English). Hooks (code in the pool):

| Site | Original | New |
|---|---|---|
| 0x020AFE60 | `str r1,[r4,#0xd8]` | limit = min(2·limit, 0x20) |
| 0x020AFE6C | `bl SetText` (0x020B0C4C) | widen ASCII of the default name to full width (36-byte pool buffer), tail-call SetText |
| 0x020AFC64 | `bl strcpy` (result handed back) | copy converting full-width ASCII look-alikes to 1 byte (never to `% \ { }`), truncated on a character boundary to the caller's limit (r7) |

### 7.9 Birthday calendar (`tools/bday_patch.py`)
0x020A04D4 creates a 240 × 72 off-screen surface and prints six strings into it (names rows 0x1502EC–0x150370 day
rows, 0x150378 month suffix, 0x15037C title); the screen blits cells out of it: day d from
(24·((d−1)%10), 12·((d−1)/10)) 24 × 12 (cursor grid 0x0209FC10), month header 0x020A014C = day cell month−1 drawn at
(0x72, 0x38) plus a 12 × 12 suffix cell from (0, 48). Patch: the five prints 0x020A05E8–0x020A0620 → `add r0,sp,#0x20;
bl bday_draw; nop…` (BDY1 in the pool): a table of (x, y, len, text) entries printed with the pen set per entry
(obj+0x24/+0x28 relative to obj+4/+8) and auto-wrap (obj+0x14) off; days right-aligned in their 24 px cell, months
"Jan".."Dec" centred in 20 px cells on y = 48; pen left at (0, 60) for the title print. Month blit: width 20
(0x020A0154), src x = 20·m (0x020A0188), src y 48 (0x020A018C), suffix src (0, 36) = blank (0x020A01E4); header
position 0x02119E74 x 0x72 → 0x80. The table is built with the build's real width table.

### 7.10 Cannon picker (`tools/cannonpick_patch.py`)
Picker cells (0x02019880…) print `"%-12s<power>%s"` (names 0x133140) into a 144 × 12 surface shown as two 72 px lines.
`bl 0x020D5200` at 0x020199BC → `bl cpk_print` (CPK1 in the pool): prints the name with `"%s"`, sets pen x = left + 72,
then prints the format remainder after its first `%…s` with the power value. "Long" stays at pen x 0x6C.

### 7.11 Boot fix (`tools/bootfix_patch.py`)
ARM9 bss 0x02170340–0x02387A20 (module params +0xB4C) covers the ARM7 load address 0x02380000 (0x271E8 B; crt0
0x02380000–0x02380198 and the source of its first autoload chunk 0x023801B0–0x0238FD1C). ARM9 crt0: 0x02000888
`bl 0x020009E0` (do_autoload), bss clear from 0x0200088C. ARM7 crt0 (autoload loop at 0x02380118) copies chunk 1 →
0x037F8000 (0xFB6C B) and chunk 2 0x0238FD1C → 0x027E0000 (0x174B4 B + 0x18B8 bss). If the ARM9 zeroes 0x02380000 first,
the ARM7 dies (melonDS: both screens white, ARM7 PC in BIOS, 0x027F6DD8 never written). Fix: 0x02000888 → `bl` to a
12-word stub (magic `BFX1` at 0x021730F4, code 0x021730F8, appended after the arm9 autoload table) that loops
`mcr p15,0,r1,c7,c6,1` (invalidate D-cache line) / `ldr` 0x023F6DD8 (4 MB mirror of 0x027F6DD8; MPU region 2 at
0x027E0000 is no-access for ARM9, region 1 is cached) until it reads 0x1AFFFFD4 (`bne 0x027F6D30`, written by ARM7
chunk 2, 0x6DC B before its end), at most 0x100000 tries, then `b 0x020009E0` (lr still 0x0200088C). The stub is in
the ARM9 bss and is zeroed only after it returned. Checked by SHA-1: the bl, the bss-clear loop, do_autoload, the ARM7
autoload table and the ARM7 marker word (arm7 +0x26AF4). DeSmuME: frame-identical after input (1 frame later before
input); a forced-timeout variant still boots (~10 frames late). melonDS core git 497aa6c, headless harness in
`tools/test/melonds/`: no-fix build white to frame 2862, fixed build reaches title, char select and the opening.
Diagnosis credit: damon-daemon's v0.6 analysis (MIT). The site is inside the secure-area range 0x02000000–0x02007FFF:
fine for decrypted dumps, emulators and flashcarts.

### 7.12 Banner title (`tools/banner_patch.py`)
Banner +0x240, six 0x100-byte UTF-16LE fields (JP EN FR DE IT ES; identical in the original, checked by SHA-1) → "Uncharted
Waters IV\nROTA NOVA\nKOEI"; CRC16 (init 0xFFFF, poly 0xA001) of +0x20..+0x83F at +0x02. Icon untouched.

### 7.13 Narrow-slot centring (`tools/center_patch.py`)
The game centres with x = slot/2 − 3·strlen; the printer draws nothing when x < 0. `bl strlen` (0x020CED28) → `bl units0` (VWF1) at
0x0201A2E8, 0x0204D5EC, 0x020BE808 (Prices category, 36 px of a 60 × 12 surface), 0x020BE9D0 (Prices region), 0x020EF4B8,
0x02108ED0, 0x0210927C (Sound test; this was the "21 bytes" limit). About 30 more sites centre in 256 px and were left alone.
0x020BE800 `bl 0x020C5BA0` (category name) → CTL1 helper in the pool: 18-entry table of short labels, 0 = full name.
Goods Info (0x020C3D7C, 0x020C3F10; 72 × 36 surface): names rows 0x15A058/0x15A074 put the rate on line 3; `mov r3,#0` at 0x020C3E38,
0x020C3E68, 0x020C3FB4, 0x020C3FE4 (pen x of the note on y = 24) → 33. Skipped with `--no-vwf`.

## 8. Graphics (`graphics/`)

51 files; `manifest.json` holds `orig`/`new` SHA-1 per file. The ASCII font for the button atlases is read from the
user's original arm9 (checked by SHA-1).

| Files | Format | Script |
|---|---|---|
| `_pxl/*info.pxl`, goldsearoute×3, mys_hunt_d | PXL | do_panels + spec_panels (Liberation Sans Bold 9; plate rows refilled from non-text pixels; plates followed by a value keep their original width via `gfxlib.label_fixed` + `FIT(pad, (font, size, tracking))`: Wtr 8 px, Durability 9 px −0.75, Fore-aft Sail −0.25, Expense −0.25, Defense pad 2) |
| `Iseki/dock.pxl` | PXL | do_dock (background from the 32 px period) |
| `_pxl/title/title02, title06` | PXL | do_title |
| haifuhin, senrihin, tempcargo, kakutei, slackimg12/20, charselect, deck04 | PXL | do_misc |
| `_pxl/__marker.pxl`, `__frame.pxl` | PXL atlases | do_atlas + spec_atlas (game ASCII font, text index 0xF + index-0 shadow, directional inpainting; dim labels DejaVu Bold 8; date glyphs → "/" and blank) |
| (same, v0.3.3) wood plates Sale … Spoils | `__marker.pxl` | do_atlas `wood()`: one tone per row (median of the text-free pixels), VWF font with descenders |
| `GRP/DSOBJ.DK4`, `GRP/DSOBJR.DK4` | raw 4bpp OBJ tiles, 1D | do_dsobj (ring buttons tiles 0–191, compass 368–383, date 384–391; prompt tiles 185–280) |
| `FLS/M20, M22, M24.fls` | FLS movie, LZ10 strips | do_fls + flscodec (entries 27; 1–2; 3–4) |
| `_pxl/online/Online50–62.pxl`, `Online00.pxl` | PXL 4bpp / 8bpp | do_online: captions in the game's VWF font (derived from the user's arm9 by `gfxlib.vwf_font()`: vwf + descender patches applied to a copy), white index 15 + index-1 outline, 14 px pitch, left x 40; ad page: two lines, DejaVu Bold 9 |
| `_pxl/online/Online24, 27, 31, 33.pxl`; `_pxl/kbj04, kbj08.pxl` | PXL 8bpp | do_onlineui: text mask = luminance above/below the calmer third of a 13 × 7 window, grown 1 px, refilled by 60 Gauss-Seidel passes; own 5 px font; nearest colour among indices the picture already uses; plates widened to 7 rows; chat 4 lines at 6 px pitch (JP 5 at 5). Lanterns: paper rebuilt from its rims / clean row pixels, 7 px letters |
| `FLS/logo.fls` entry 3 | FLS, 256×256 4bpp LZ10 frame | do_logo: "A REKOEITION GAME", DejaVu Sans Condensed 22, coverage → grey ramp indices 1–15 |

PXL: header `u32 type (low byte = bpp), half (row bytes / 2), h, palOff, dataOff`; BGR555 palette; pixels linear. FLS: header
`u32[4] (?, tableOff, count, dataStart)`, 24-byte entries `u16 type, a, b, c; u32 palOff, palSize, imgOff, imgSize`
(relative to dataStart, blobs 0x80-aligned). Type 0 = 4bpp subtitle strip 256 × 32, a = visible width (M20 168,
M22 176, M24 216). The LZ10 encoder avoids displacement 1 (VRAM-safe). `replace_blob` writes in place, extends the
last blob, or appends and repoints. M20.fls grows by 128 bytes.

Fonts: DejaVu Sans 2.37 (Bold, Condensed Bold, Book), Liberation Sans 2.1.5 Bold, rendered with Pillow 12.3.
`DK4_FONT_DIR` overrides the folder, `DK4_GFX_STRICT=1` turns a hash mismatch into an error.

## 9. Testing tools

- `tools/typeset_check.py <translation_dir> <arm9.bin|rom.nds> [-v] [--csv out]`: issues `overflow_default`,
  `overflow_worst`, `stranded`, `leading_space`, `span_break`, `menu_wide`, `slot_wide` (names rows of group
  `goods_categories` > 48 px, the column of Plaza > Trends). `tools/rebalance_typo.py` re-breaks
  flagged rows (DP over word breaks, protected spans, printer wrap as a hard constraint).
- `tools/validate.py` (ASCII, tokens, `%s` count, 42-unit lines, line count), `tools/validate_extra.py` (leading
  spaces, breaks between name tokens, orphans; whitelist of deliberate right-aligned layouts).
- `tools/playtest/dsh.py`: headless DeSmuME (py-desmume): `press`, `hold`, `touch`, `shot`, savestates, RAM.
  Useful RAM: Maria unlock on the select screen = write 4 to 0x02192E30; gold = company record 0x022D8E68 + 0x4C·i
  (+0x0C); fleet 0x022CFD70 + 0x84·hero (+0x34/+0x38 x, y; +0x3C port); ships 0x022D9E94 + 0x8C·i (+0x3E water,
  +0x40 food); clock 0x022CFD5C (half-hours); hero event flags 0x02276FBC. Event trigger checker 0x02021EAC, prep
  0x02021934, runner 0x02023E04.
- `tools/playtest/replay2/force.py` (v0.3.2): shows any script row on screen without reaching its story state.
  `kit.run_event` dispatches the row's block from a "stop at Ceuta?" prompt; the block runs normally until the
  walker (0x0202A510, current instruction at [r1+4]) reaches its first text-kind instruction; from then on, each time
  the walker is about to decode an instruction, [r1+4] is set to the next target row (block code start from the
  executor hook at 0x02023FFC, so address = code + pos − 8). For an 8-variant line (class 2 sub 1, op 0x41xx) the
  loaded copy is patched first: mask byte (low byte of the first halfword) = 0 and all 8 offsets = the wanted
  slot's, so whatever slot the game picks prints that variant. Boxes/menus get replay2's checks (ink per line vs
  the font model, width, ink outside the box, non-ASCII, blank glyphs; menu ink/width vs the highlight bar).
  `--early` jumps at the block's first instruction (SC0 b44 stalls before its first line from the Ceuta base).
  `force_report.py` adds text checks on the printed string (tokens left, control bytes, >4 lines, a wrapped
  sentence leaving one word on the last line, a doubled period) and recomputes row matching (`\x1c` + letter = name token).
  `selftest_force.py` blanks glyph 'e' and requires flags; `mkforcebase.py ROM DIR` makes the base state from a
  cold boot. Text is expanded with the base save's state (Rafael, Castor & Co.), not the branch's own.

## 10. Dead ends and lessons

- **Full-width text in the sea panels (v0.2):** stored as SJIS and wrapped every 16 slots; letters fell into hidden
  OBJ blocks ("scree", "Explore Mod"). Replaced by the ASCII-pair hook.
- **Item panel immediates (v0.3):** moving the room column to 0x3B still cut "Proof of Glory" (61 px); renaming was
  rejected; the pen-position helper (v0.3.1) fixes it without changing any other row.
- **"Governor" on the town sign:** the bubble holds 6 measure units (36 px); a 38 px label is not drawn at all.
- **Relabelling buttons** to dodge leftover pixels only moved the garbage; the slot-width code had to change.
- **Trailing spaces** hid the pair-buffer bug in RAM tests but would have touched 11,000 rows; the engine was fixed.
- **Shared strings:** "Wtr" (shipyard) and "Gov." (sign) were also `%s` arguments of messages. Check xrefs of a
  string before abbreviating it.
- **Help pages longer than 10 rows** looked like a buffer problem; it is the surface height. Truncating pages in
  `--no-vwf` would drop links, so those pages stay Japanese.
- **Savestates across builds:** loading a state with a ROM whose file layout changed crashes on the next file read
  (cached FAT); test code changes by injecting the arm9 diff into RAM, or boot fresh.
- **Input timing:** a 4-frame A tap is ignored by boxes that show an item panel; use 8 frames.
- **DSOBJ date slash:** the playtested v0.2/v0.3 image draws the "/" at x = 3; the script matches it.
- **"Battle-gated" events:** the first replay stopped 72 events at op 0x2000 and called it a battle start. It is a
  full-screen event picture that waits for A while an icon animates (the replay only pressed A on a stable screen).
  A timed press (A after 90 idle frames) ran all 72 to the end: 3,159 boxes, 0 flags.
- **Widened info plates (v0.1–v0.3):** the code draws the value right after the plate, so wider labels covered it
  ("Wate150"); plates now keep their width. A squeezed "Water" needs ~19–21 px in a 16 px plate, hence "Wtr".
- **Boot-fix stub in ITCM:** impossible, ITCM is filled by do_autoload, i.e. after the hook point.
- **Attack freeze at Hamburg (audit 2026-12-21):** not a bug of the patch. After "Yes", 0x0206ED34 → 0x02070B54 →
  0x0206966C → 0x02069504 looks for the nearest free sea cell in a spiral of up to 1,250 rings around the fleet, decoding map
  tiles as it goes. The test warp had put the fleet on forest, so the search ran on for good. The Japanese ROM does the
  same from the same offsets; from water both start the battle. Warp tests must land on water.
- **Which atlas labels are drawn:** blits are `0x020D3B34` / `0x020D3D30` (surface, atlas, sx, sy, [w, h, palette]). `__marker` =
  0x02313F74, `__frame` = 0x02313F60. Blit code exists for the six big buttons (0x020480DC, row pitch 24), Accounts/
  Delegate/Port Call/Attack/Patrol (0x02037254), the Sale/Local/Cargo column (0x02048098, trade screen 0x020C0FE4), and in
  `__frame` Equip/Use/Remove, TYPE, RATE% and Arrives. No blit was found for Redo, OK, Cancel, Orders, Storage, Handouts or
  Spoils.

## 11. Known issues

- Tested in DeSmuME and a headless melonDS (direct boot, FreeBIOS); real hardware, flashcarts, melonDS with real
  BIOS/firmware and DSi mode untested.
- Event replay covered one branch per event (first choice, one 8-variant line); v0.3.2 forced all 6,130 never-shown
  rows (2,590 flag-gated) on screen one by one (all shown; `tools/playtest/replay2/FORCE_REPORT.md`), but out of their story context: names and the speaker's portrait come from
  the base save, and the lines around them are not the branch's own.
- Coverage beyond the story: 46 menu screens (title, setup with sound test, extras, gallery, Great Race), all four
  endings to the title (no staff roll, as in Japanese), one story battle won and lost (sea battle, boarding, duel,
  spoils, Game Over). Not reachable: Great Race race (needs a 2nd DS), corrupt-save message (text only).
- `[FU]` with three 16-letter parts (296 px) can never fit a 228 px line (4 rows).
- Messages with a runtime `%s` (e.g. MESFILE entry 11, messages 905/906, "a terrible %s") cannot be grammatical for every value.
- Gallery: the CG title list in MESFILE and the arm9 gallery titles differ slightly in wording.
- Japanese on purpose: title logo (title03/05, logo, M28 #4–5), Uncharted Waters Online logo and CERO badge (Online00).
  Unused files keep Japanese art: evstill168–171/206–209, SLACKIMG [12] [13] [19] [20], CMMNIMG.DK4, WINFRAME.DK4,
  startmenu0, winframe00.
- Ship-info plate "Wtr" (16 px plate).
- `--no-vwf`: 34 HELP pages stay Japanese; ~2,959 dialogue lines auto-wrap.
