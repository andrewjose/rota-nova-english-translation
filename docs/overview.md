# Rota Nova in English — overview

*Plain-language summary. For how it works, see [engineering.md](engineering.md); for exact details,
[technical.md](technical.md).*

## What this is

*Daikoukai Jidai IV: Rota Nova* is the Nintendo DS version of Koei's Age-of-Discovery sailing game: you pick one of
its captains (Rafael, Hoodlum and Lil; the fourth, Maria, is locked on a new save, as in the original), trade between real ports, recruit officers, fight fleets and hunt for
the legendary "Proofs of Glory". It was only ever released in Japanese.

This project turns the whole game into English: the story of all four captains, every menu, item, port and ship
name, the system messages, the in-game help, the name-entry keyboard and the pictures that had Japanese written in
them.

## What you will notice

- **Everything is in English**, including the conversations of all four story routes, the tutorials, the 202 help
  pages and the opening movie subtitles.
- **The text looks like English text.** The game's built-in letters were all the same width, like a typewriter.
  The patch makes narrow letters (i, l) narrow and wide letters (m, w) wide, gives g, j, p, q and y proper tails
  below the line, and fixes the quote marks and the tilde. More words fit in each box.
- **You can type English names.** The name keyboard now shows A–Z (upper and lower case), digits and punctuation,
  and names can be up to 16 letters instead of 8.
- **Numbers read normally** ("1300 gold" instead of widely spaced digits).
- **Menus and panels fit.** Labels were redrawn or moved so they are not cut off: the ring menu, info panels, the
  sea-mode Explore/Attack/Info panels, the item pop-up, the button bars, the birthday calendar and the cannon list.
- **The names are Koei's own.** The opening movie shows English name cards; the patch uses those spellings exactly
  (Hoodlum Joakim Bergstrom, Lil Argot, Camille Overijssel). Two names follow real history: Coen and the Netherlands.
- **Nothing is left in Japanese except logos.** Since v0.3.3 the game's name in the DS menu, the lanterns in East Asian
  towns (ALE, INN) and the PC-game screenshots under Extras > About Online are in English too, and the name keyboard has
  no Japanese pages. The title logo, the Koei and Uncharted Waters Online logos and the age-rating badge stay as they were.
- **It starts in melonDS.** The original game showed two white screens in the melonDS emulator because of a timing
  problem at start-up; the patch fixes it.

## Things that were broken and are now fixed

Some problems only appeared because English is written with single-width letters, which the Japanese game rarely
used. For example, the original game had a hidden bug that moved the first letter of a line to the end of the line
above ("sail.R / ecommended"); it never showed up in Japanese. The patch fixes the game itself, not just the text.

## How it was tested

The game was played in an emulator along all four story routes (from the opening for six or more chapters on
Rafael's route, through several ports on the others), every port building and every help page was opened, saving
and loading was checked, all four endings were played to the end, a battle was both won and lost, and the title,
setup, extras and gallery menus were gone through screen by screen. In addition, every story event in the game was
replayed automatically and each of more than 18,000 dialogue boxes was checked for cut-off or garbled letters. No
crashes or freezes were found. The start-up fix was checked in melonDS. For v0.3.2, the 6,130 lines the replay never reached
(lines that only appear after particular story choices, menus or alternative wordings) were each shown on screen and
checked too; the problems were a doubled full stop after the company name ("Castor & Co..") and one word left alone
on a line, both fixed. For v0.3.3, every help page and all but seven
leftover, unused system messages were opened on screen as well.

## What is not done yet

- It has not been tested on a real DS or a flashcart, only in emulators.
- Some story branches (other choices, events after battles) were only partly played. Their lines have all been
  shown and checked one by one, but not in the order and situation a player meets them.
- Very long names (three parts of 16 letters each) can spill over the line in the four places where the full name is
  printed.

## How to get it

There is no ready-made patched game to download: the game's files are copyrighted, so this project only shares its
own work (the English text and the tools). You run one command with your own copy of the Japanese game and it builds
the English version on your computer. See the [README](../README.md).

If something looks wrong, please report it (README, "Help wanted").
