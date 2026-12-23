# Changelog

All versions were tested in DeSmuME (headless, scripted through py-desmume) unless noted. Issue IDs in brackets
(H.., D.., DR.., DRIL.., DH.., S2-..) refer to the internal playtest reports.

## v0.3.3
Finishes the leftovers found by the 2026-12-22 inventory. No story line changes; v0.3.2 save files work, v0.3.2
*savestates* do not (the program file changed).
- **DS menu title.** The name shown by the DS menu (and flashcart menus) is now "Uncharted Waters IV / ROTA NOVA / KOEI" in
  all six language slots; the banner checksum is recomputed (`tools/banner_patch.py`).
- **About Online screenshots.** The Japanese windows, speech balloons and chat logs inside four PC-game screenshots are
  redrawn in English (`graphics/scripts/do_onlineui.py`).
- **East Asian towns.** The tavern lantern reads ALE and the inn lantern INN.
- **Plaza > Trends.** Two goods categories were wider than their 48 px column and lost their first letters: "Indulgences" is
  now "Stimulants", "Precious Metal" is "Metals". `typeset_check` has a new `slot_wide` test for this column.
- **Blank buttons on Market > Prices.** 8 of the 18 category buttons had no label at all: the game centres by byte count, and
  names of 7+ letters got a negative position, which is not drawn. Labels in seven narrow slots are now centred by their real
  width (`tools/center_patch.py`). Five names too wide for the button are shortened there only (Season., Delicac., Stimul.,
  Aromat., Ornam.); the header shows the full name.
- **Trade > Goods Info.** The percent sign after long category names was cut off. The rate is now on its own line, with
  "Short" / "In Vogue" after it.
- **Seasonings and Spices.** Two of the 18 goods categories were both called "Spices"; the one with salt and sugar is now
  "Seasonings", as in the glossary. Two Extras messages now use "Uncharted Waters IV" like the rest of the game.
- **Town attacks.** "We'll attack the Hamburg." -> "We'll attack Hamburg." (7 messages; the code only ever puts a town there).
- **Name keyboard.** The hiragana and katakana pages are gone; their two keys now type "(" and ")". Build with
  `--keep-kana` to get them back; nothing else depends on it. The village passwords are English, so kana is never needed.
- **Wood plates** of the trade screen (Sale, Local, Cargo) and five more in the same picture: speckles removed, letters
  with proper tails.
- Checked, no change needed: the "Hamburg attack freeze" also happens in the untouched Japanese game, and only when a test
  script has put the fleet on land.
- Left as they are on purpose: title logo, Uncharted Waters Online logo, Koei copyright art, CERO rating badge.

## v0.3.2
- **Every flag-gated story line seen on screen.** The 2,590 script rows the v0.3 replay never reached because a branch
  needed story flags it hadn't set were each shown in a real dialogue box (new `tools/playtest/replay2/force.py`:
  the block runs to its first line, then the game's script walker is pointed at each unseen row; 8-variant lines are
  patched in RAM to print each variant). Checked for overflow, wrong breaks, missing glyphs, leftover Japanese,
  control bytes, single-word last lines and double periods: one real problem, below. Report:
  `tools/playtest/replay2/FORCE_REPORT.md`.
- **Company name + period.** Rafael's and Lil's companies are "Castor & Co." and "Argot & Co.", so 16 lines that put
  a full stop after the company name printed "Castor & Co.." (e.g. "I'm with Castor & Co.."). The extra period is
  gone (SC0 9 lines, SC2 7; "Co...." ellipses kept). All 16 re-checked on screen.
- **The other 3,540 never-shown rows** (behind unreached menus, other 8-variant wordings, stalled scenes, post-battle
  branches) were forced the same way: all shown. One more fix: a Maria line that left "gambling?" alone on the last
  line is re-broken (SC3 block 136). In total all 6,130 rows the replay never reached have now been on screen.
- Only `data/SC0.DK4`, `data/SC2.DK4` and `data/SC3.DK4` change; arm9 is identical to v0.3.1, so v0.3.1 savestates still load.

## v0.3.1
- **melonDS boot fix.** melonDS showed two white screens: the ARM9's start-up code clears its bss, which overlaps the
  ARM7 program at 0x02380000 while the ARM7 is still copying itself out of it. The ARM9 now waits for the ARM7's copy
  to finish (one hooked call at 0x02000888 plus a 52-byte stub). Verified in a headless melonDS built from source and
  in DeSmuME (unchanged behaviour). Diagnosis credit: damon-daemon's v0.6 analysis (MIT).
- **Birthday calendar** on the character-select screen: days right-aligned in their cells and "Jan".."Dec" months, so
  the grid and cursor line up (it showed "3  4Mo" and split numbers). (MO01)
- **Cannon picker** (Shipyard > Refit > Equip): name on line 1, "Pow N" at the start of line 2, as in Japanese. (MO17)
- **Pictures, 45 in total:** the About Online slideshow captions (13 slides + the ad page) and the third boot slide
  ("A REKOEITION GAME") are now English. Info-panel plates keep their original width, because the game prints the
  value right after them (v0.1-v0.3 widened them and covered values: "Wate150"); "Water" on the ship-info plate is
  therefore "Wtr".
- **Names:** Koei's English spellings from the opening movie's name cards: Hoodlum Joakim Bergstrom (Bergstrom Navy),
  Lil Argot, Camille Overijssel. Coen (after J. P. Coen) and the Netherlands (not Holland).
- **Mode and battle coverage:** 46 screens of the title, setup, extras, gallery and Great Race menus; all four endings
  played to the title; a story battle won and lost (sea battle, boarding, duel, spoils, Game Over). The 72 events the
  first replay stopped in were not battles: their op 0x2000 shows a picture and waits for A; all 72 were replayed to
  the end (3,159 more boxes, 0 problems).
- Text fixes from the mode tests: name keyboard titles, sound-test names (21-byte limit), gallery titles, Great Race
  host/guest, ruins maps "X Map", the corrupt-save message.
- **Item panel: long categories fit.** The room column of the item-get popup and the Items list now starts 3 px after
  the category text (a small ITCM helper reads the printer's pen position) instead of at a fixed x, so
  "Proof of Glory" is shown whole. Categories up to 56 px are placed exactly as in v0.3. (DH09)
- **Governor's Office.** The Market message for trading without a contract now reads "...sign a contract at the
  Governor's Office." (or "...at the Palace."); v0.3 printed "at the Gov.." because the abbreviated sign label was
  shared with that message. The town sign keeps "Gov." (it holds 36 px).
- **Typesetting pass.** New `tools/typeset_check.py` measures every dialogue and system line with the real font
  widths and the printer's exact wrap rule, with each hero's default names and with worst-case 16-letter names, and
  runs on every build. 624 rows were re-broken (wording unchanged) by
  `tools/rebalance_typo.py`: no line overflows with default or worst-case names, no stranded one-word last lines, no
  breaks inside names or short titles.
- Text: "Our Power rose by %s!"; the duel "Sword ... HP ..." stat line re-spaced.
- `--no-vwf` builds work again (34 help pages that need more than 10 rows at 6 px stay Japanese, with a warning).
- Public repository: tools, English-only CSVs with per-row source hashes, hash-verified code patches, pictures
  regenerated from the user's ROM, three-level docs.

## v0.3
- **Font:** a real tilde "~" (it was an overline bar) and straight `"` and `'` (they were slanted closing marks, so
  opening quotes looked wrong). (DH02, DH08, DRIL-011)
- **Sea-mode Info / Explore / Attack panels and "No foes in range"** (DR11): the overlay tile renderer only knew
  2-byte Japanese codes. A hook in its glyph lookup now draws a pair of ASCII letters in each 12 px cell, so these
  panels are normal half-width English laid out on the slots that are actually visible.
- **Item panel:** "Effect" moved left so the value no longer touches it ("Effect 34"), room column moved right.
  (D10, DRIL-014)
- **Out of water message:** "We've run out of Water!" (was "Wtr", a label shared with the shipyard). (D01, DH06)
- **Text, 486 rows:** company-name lines rewritten so `[FO]` reads right with any company name ("the [FO] fleet");
  109 leading spaces removed (39 deliberate right-aligned layouts kept); 136 bare "?"/"!" reactions rewritten;
  10 name tokens split across lines fixed; 126 one-word last lines rebalanced; rumor and goods templates made
  grammatical for any inserted word; wording fixes. New `validate_extra.py` rules.
- Event replay: every text-bearing event block of all four scenario files was run in the emulator (15,718 dialogue
  boxes checked pixel by pixel against the font; 0 problems; SC0/SC1 on v0.2, SC2/SC3 partly on v0.3).

## v0.2
- **Line-break bug fixed** (original engine bug exposed by English): the dialogue printer drew single-byte letters
  in pairs and did not flush the pending letter at a newline, so after a line with an odd number of letters the
  first letter of the next line appeared at the end of the previous one ("sail.R / ecommended"). Hook on the newline
  routine (NLF1). Verified on all 10,990 affected strings.
- **Descenders:** g j p q y , ; get real descenders (the font had its baseline on the last row).
- **Help pages:** pages 22, 25, 38, 39, 87 and 150 shortened to the 10 visible rows (longer pages broke their links);
  build-time word wrap with the exact layout model, so no word is split.
- **Numbers** in messages print as ASCII digits ("1300 gold", not spaced full-width digits).
- **Button bars:** each label slot is sized to its real pixel width, so no leftover pixels ("Back d") and no cut
  labels ("Ma"). (H27, S2-18)
- **30 pictures in English:** info-panel labels, dock, title prompts, Distribution / Spoils of War / Temporary
  Storage bars, OK button, name-entry labels, the minigame W/L, the button atlases (~50 labels), the Common ring
  menu, compass, date glyphs, the "Press START" prompt and the subtitles of the three opening movies.
- **Text, 105 fixes** from the v0.1 playtests: name separator, port/at-sea labels, fleet-spotted and rumor word
  order, bios, sea-panel text, coordinates, "%d guns" spacing and more.

## v0.1
- First complete translation: all event scripts (SC0–SC3), MESFILE system messages, HELP pages and arm9 strings
  (menus, items, ports, ships, characters, gallery).
- Engine: F/I name codes moved to control bytes so capital F and I print; variable-width ASCII font (VWF1 block in
  ITCM) for dialogue, menus, measuring/centering and the help layout; MESFILE offset tables rebuilt and an 8 KB
  message cache when the English outgrows 41 × 4 KB; arm9 strings relocated into free space and an 18 KB ITCM string
  pool (third autoload entry); Latin name-entry keyboard with 16-letter names stored as ASCII.
- Tested: all four openings, every port building, all 202 help pages, save/load and info screens; every string was
  also run through the game's own text code in an emulated harness (Unicorn) with no crash or overrun.
