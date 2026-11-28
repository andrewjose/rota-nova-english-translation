# Forced-row coverage (v0.3.2 pass, 2026-11-27)

The v0.3 event replay (`REPORT.txt`) never showed 6,130 script rows (`never_shown_keys.csv`). `force.py` showed
every one of them in a real dialogue box or menu, headlessly in DeSmuME (py-desmume 0.0.9), and checked each one.

## Coverage

| Reason the replay missed it | Rows | Shown by force.py |
|---|---|---|
| flag-gated (branch needs story flags) | 2,590 | 2,590 |
| menu-gated (behind a menu never reached) | 2,051 | 2,051 |
| variant-gated (other wording of an 8-variant line) | 841 | 841 |
| op-0x2000 block (other branches) | 347 | 347 |
| context-gated (replay stalled on a scene op) | 268 | 268 |
| battle/CG-gated | 33 | 33 |
| **Total** | **6,130** | **6,130** |

Flag-gated by file: SC0 692, SC1 591, SC2 893, SC3 414. By kind: 1,791 text lines, 696 8-variant slots,
103 menu option rows. SC0 block 44 (117 rows) stalls before its first line from the Ceuta base and was run with
`--early`; every other block ran with the default mode. No crashes.

## Checks

Screen (force.py, as replay2.py): ink per line against the font model, text wider than the 228 px box, ink outside
the text area, non-ASCII bytes, blank glyphs; menus: ink per option and width against the highlight bar.
Text (force_report.py, on the printed, expanded string): name tokens left unexpanded, control bytes, more than 4
lines on a page, a wrapped sentence leaving one word alone on the last line, doubled periods, and whether the
printed text is the target row. Self-test: `selftest_force.py` blanks glyph 'e'; both test boxes are flagged.

## Problems found and fixed in v0.3.2

| Rows | Problem | Fix |
|---|---|---|
| 16 (SC0 9, SC2 7) | "[FO]." with the player company "Castor & Co." / "Argot & Co." printed "Co.." | period after [FO] removed ("[FO]..." ellipses kept) |
| 1 (SC3 b136 i37) | "...really that confident in your" + "gambling?" alone on the last line | re-broken: "...really that confident" / "in your gambling?" |

All 17 were re-shown on the v0.3.2 build with 0 flags; `typeset_check` (default and worst-case names), `validate.py`
and `validate_extra.py` report 0 issues.

## Limits (not verified)

- Rows are shown out of their story context: the base save is Rafael's (Castor & Co., Rafael's names) for all four
  scenario files, the speaker portrait and scene are whatever the block had set up when the jump happened, and the
  surrounding lines are not the branch's own. Widths with each hero's real and worst-case names are covered by
  `typeset_check`, not on screen.
- The order and sense of each branch in play (does the line follow on from what came before?) still needs a human.
- Real hardware, flashcarts and melonDS with real BIOS/firmware are untested.

## Files

`force.py`, `force_report.py`, `selftest_force.py`, `mkforcebase.py`; `force_issues.csv` (every flagged row before
the fixes). Per-row results (rows.csv, targets.csv for every run) and the screenshots of the flagged and re-checked
rows are kept outside the repo, in the project's `tests\force_v032\` folder (screenshots are game graphics); boxes
named `i-01` are lines the block printed before the first jump. The other ~6,000 screenshots were not kept: rerun
`force.py` to regenerate any of them.
