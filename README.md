# Daikoukai Jidai IV: Rota Nova — English fan translation (v0.3.3)

An English translation patch for the Japanese Nintendo DS game **Daikoukai Jidai IV: Rota Nova**
(Uncharted Waters IV: Rota Nova, Koei; game code **ADKJ**), built from your own copy of the game.

This repository contains **only** tools, English text and our own patch code. It contains no game data: no ROM,
no extracted files, no original bytes, no Japanese script and no images derived from the game's art. Every
game-derived file is produced on your machine from your own legally obtained copy and stays in the git-ignored
`work/` folder.

| | |
|---|---|
| Status | v0.3.3 — complete translation, deep-playtested in **DeSmuME** on all four story routes, all four endings and the extra modes; boots and plays in **melonDS** (boot fix); not yet tested on real hardware |
| Translated | 24,619 event-script lines (all four heroes), 3,668 system messages, 202 help pages, ~2,400 menu/item/port/ship/character strings, 51 pictures (info panels, ring menu, title prompts, movie subtitles, About Online slides and screenshots, two shop lanterns, a boot slide), the DS menu title |
| Engine work | variable-width font, real descenders and punctuation glyphs, Latin name entry with 16-letter names, ASCII numbers, fixes for line breaks, help-page layout, button bars, sea-mode panels, item panel, birthday calendar and cannon picker; a boot fix for the melonDS white screen |

> **Help wanted: playtesting.** If you find a crash, untranslated text, cut-off or garbled text, please
> [open an issue](https://github.com/andrewjose/rota-nova-english-translation/issues) with the patch version, your
> emulator (and version) or flashcart, which hero you play and where it happened, and a screenshot.

## How to install and play

There is no ready-made patch to download yet: you build the English game yourself from your own copy, with one
command.

1. Get your own copy of the Japanese ROM (details in [What you need](#what-you-need)).
2. Install [Python](https://www.python.org/) 3.10 or newer, then run `pip install -r requirements.txt` in this folder.
   On Debian/Ubuntu also install the fonts used to redraw the pictures:
   `sudo apt install fonts-dejavu-core fonts-dejavu-extra fonts-liberation`.
3. Run `python3 build.py --rom "Daikoukai Jidai IV - Rota Nova (Japan).nds"`.
4. Load `work/out/DK4_RotaNova_English_v0.3.3.nds` in your emulator (tested with DeSmuME and melonDS; flashcarts and real hardware are untested).

Documentation comes in three levels:

- [docs/overview.md](docs/overview.md) — what the patch does, in plain language
- [docs/engineering.md](docs/engineering.md) — for software engineers new to ROM hacking: how the game stores
  things and how each problem was solved
- [docs/technical.md](docs/technical.md) — for ROM hackers: addresses, formats, routines, patches, build steps,
  dead ends, known issues
- [CHANGELOG.md](CHANGELOG.md) — version history
- [glossary.csv](glossary.csv) — canonical English names and terms

## What you need

- Python 3.10+ and `pip install -r requirements.txt` (ndspy, keystone-engine, Pillow).
- Your own dump of the retail Japanese cartridge. It must be exactly this file (the build refuses anything else):

  | | |
  |---|---|
  | Game code | ADKJ (Japan) |
  | Size | 67,108,864 bytes (64 MiB) |
  | SHA-1 | `57000b53914b27e20598fe35d6ed2abbb5905cdd` |
  | MD5 | `1bed97424d9f9f50401d80a0afdd0444` |
  | CRC32 | `446D516B` |

- Fonts for the picture step: DejaVu Sans 2.37 (Bold and Condensed Bold) and Liberation Sans 2.1.5 Bold, at the usual
  Linux paths. If yours live elsewhere, put the same `.ttf` files in one folder and set `DK4_FONT_DIR` to it.
  With other font versions a few pictures may differ by some anti-aliased pixels; the build warns and goes on.
  (`--no-graphics` skips the pictures entirely.)

## Building

```sh
python3 build.py --rom /path/to/ADKJ.nds [--workdir work] [--out FILE] [--no-vwf] [--no-name-entry] [--keep-kana] [--no-graphics]
```

What it does, in order (about 10 seconds):

1. checks the ROM's SHA-1;
2. reads the Japanese source text from **your** ROM and joins it with the English in `translations/`, row by row.
   Each English row carries `src_sha1`, the SHA-1 of the source line it translates, so a wrong ROM or a misaligned
   row stops the build instead of putting text in the wrong place. The result is a normal working project in
   `work/project/` (the same CSVs the translators edit);
3. runs `dk4.py build` on it: arm9 strings and code patches, message and help files, font, the 51 pictures
   (regenerated from your ROM's originals and checked against `graphics/manifest.json`) and the event scripts.

The build prints the output's MD5. Built from the same ROM with the same font versions, the result is byte-identical
to the tested v0.3.3 build.

| Option | Effect |
|---|---|
| `--no-vwf` | fixed 6 px font instead of the variable-width one (34 help pages then stay Japanese, and many dialogue lines auto-wrap; text is sized for the VWF) |
| `--no-name-entry` | keep the original kana name-entry keyboard |
| `--keep-kana` | keep the hiragana/katakana pages on the last two keys of the English name keyboard (v0.3.2 layout) |
| `--no-graphics` | keep the Japanese pictures |
| `--project-only` | stop after step 2 (for editing, below) |

### Editing the translation

```sh
python3 build.py --rom ADKJ.nds --project-only          # -> work/project/translation/{script,messages,names}.csv
# edit the `english` column (the Japanese is right next to it), then:
python3 dk4.py build ADKJ.nds work/project work/test.nds
python3 tools/validate.py work/project/translation/script.csv work/project/translation/messages.csv
python3 tools/validate_extra.py work/project/translation/script.csv work/project/translation/messages.csv
python3 tools/repo_csv.py export work/project translations   # back to the public, English-only CSVs
```

Text rules (details in docs/technical.md): plain ASCII; `\n` = line break; dialogue box 228 px × 4 lines;
`[FI] [FA] [FU] [FO]` = the player's first name, last name, full name and company, inserted by the game;
keep every `%s`; help-page links are `{label:N}`. `dk4.py build` prints a typesetting report
(`tools/typeset_check.py`) that measures every line with the real font widths, including worst-case 16-letter names.

## Repository layout

```
build.py                 one-command build: your ROM + translations/ -> work/out/*.nds
dk4.py                   the pipeline: init (dump text from a ROM) and build
translations/            English only, keyed by location, with src_sha1 per row
  script_SC0..3_en.csv   event scripts (file, block, ins, slot)
  messages_en.csv        system messages + help pages (file, entry, index)
  names_en.csv           arm9 strings (file offset, size, pointer sites)
glossary.csv             canonical names and terms
tools/                   text dumpers/inserters, arm9 code patches (hash-verified), typesetting checker
tools/playtest/dsh.py    headless DeSmuME helper (py-desmume)
tools/test/melonds/      headless melonDS harness (C++, build notes) used to verify the boot fix
graphics/                picture regeneration scripts + manifest.json (SHA-1 only)
scripts/scrub_check.sh   pre-publish check (no Japanese, no game data, no private paths)
docs/                    three-level documentation
```

## Known issues (v0.3.3)

- Tested in DeSmuME (headless, scripted) and booted/played in a headless melonDS build. Not yet tested on real DS
  hardware, flashcarts or melonDS with real BIOS/firmware dumps.
- The automated event replay ran one branch of every event (first choice, one of the 8 officer variants); other
  branches were only partly played by hand.
- A full name of three 16-letter parts cannot fit on one line where the game prints the full name (4 lines); normal
  names fit everywhere.
- Maria Huamei Li is locked on a new save, as in the original game.
- The town sign shows "Gov." (the sign holds 36 px); the message that names the building says "Governor's Office".
- Left in Japanese on purpose: the title logo (also in the attract movie), the Uncharted Waters Online logo and the CERO
  rating badge on the About Online page.
- The ship-info plate says "Wtr": the game prints the value right after the 16 px plate.
- Dates are shown as month/day numbers with a slash ("1/ 6"); a "Jan 6" style would need a code change.

## Names

The four heroes and their companions use Koei's own English spellings, taken exactly from the name cards in the
opening movie: Rafael Castor, **Hoodlum Joakim Bergstrom** (Bergstrom Navy), **Lil Argot**, Maria Huamei Li and
**Camille Overijssel**. Two historical names follow the real history instead of a literal reading: **Coen** (modelled
on Jan Pieterszoon Coen) and **the Netherlands** (not Holland).

## Credits

- Translation, reverse engineering and tooling: andrewjose, with Claude (Anthropic) doing the translation,
  analysis and code.
- damon-daemon's MIT-licensed v0.6 analysis of this game: the source of the melonDS boot-fix diagnosis (ARM9 bss
  clear racing the ARM7 boot copy) and of the observation that the opening movie's name cards give Koei's English
  names. Our patch and text are independent implementations.
- Fonts used to draw the pictures: DejaVu (Bitstream Vera licence), Liberation Sans (SIL OFL 1.1). They are not
  included; the build uses your installed copies.
- Libraries: ndspy, Keystone, Pillow; py-desmume and the melonDS core for testing.
- Licence for the code in this repository: to be decided by the author (none granted yet).

## Disclaimer

This is an unofficial fan project, not affiliated with Koei Tecmo or Nintendo. No game data is included or
distributed. Please support the official release; build the patch only from a copy you own.
