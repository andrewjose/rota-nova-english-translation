#!/usr/bin/env python3
"""dk4.py - English translation pipeline for Daikoukai Jidai IV: Rota Nova (DS, ADKJ).

  dk4.py init  <original.nds> <project_dir>
      Dumps all translatable text into <project_dir>/translation/:
        script.csv    story/event dialogue, menus, 8-way lines (data/SC0-3.DK4)
        messages.csv  system messages + help pages (COMMON/MESFILE.DK4, HELP.DK4)
        names.csv     menus, ports, ships, items, characters... (arm9.bin)
      Fill in the `english` column; blank = keep Japanese.

  dk4.py build <original.nds> <project_dir> <out.nds> [--align N] [--arm9-repack]
      Rebuilds the ROM from the CSVs.

Translator tokens (script.csv and MESFILE rows of messages.csv):
  [FA] [FI] [FO] [FU]  inserted player / ship name (same codes as the Japanese F-codes)
  [IC]                 protagonist's first-person pronoun (in English just write "I")
  \\n                   line break (max ~42 half-width chars per line; originals <= 36)
  %s                   keep exactly as in the Japanese
  HELP rows: links are {label:N}, N = target page number.
Avoid: '%' other than %s, bytes >= 0x80 except real Japanese, '[' outside tokens.

Always-applied arm9 patches:
  * Boot fix: ARM9 waits for the ARM7 autoload copy before clearing its bss, which overlaps the
    ARM7 image at 0x02380000 (tools/bootfix_patch.py; white screens in melonDS without it).
  * F/I control codes moved to 0x1C/0x1D so English capital F and I print normally
    (arm9 0x0205397C cmp #0x46->#0x1C, 0x02053A44 cmp #0x49->#0x1D).
  * 8 KB MESFILE cache, only if the messages no longer fit 41 x 4 KB (mes_tool auto).
Every build ends the arm9 step with a typeset_check summary (tools/typeset_check.py): dialogue/MESFILE
lines that the printer would auto-wrap with default or worst-case (16-letter) names, etc.
--no-vwf: fixed 6 px font; VWF-only patches (btnlabel) are skipped, and HELP pages that do not fit
the HELP surface at 6 px are kept in Japanese (listed in a warning).
"""
import sys, os, csv, re, shutil, subprocess, tempfile, hashlib, argparse, struct
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, 'tools')
sys.path.insert(0, TOOLS)
import ndspy.rom

ORIG_SHA1 = None  # filled at init, stored in project
SC_FILES = ['data/SC0.DK4', 'data/SC1.DK4', 'data/SC2.DK4', 'data/SC3.DK4']
MES = 'COMMON/MESFILE.DK4'
HELP = 'COMMON/HELP.DK4'
# (arm9 file offset = RAM-0x02000000, SHA-1 of the original 4-byte cmp instruction, new immediate)
FI_PATCH = [(0x5397C, '156dcebac835f58c8a8b11685f5dfa14e590d4e2', 0x1C), (0x53A44, '53e93adcb0b3f5e966f7d4f6667c54c8724efb21', 0x1D)]

def run(*args):
    r = subprocess.run([sys.executable, '-I', *args], capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.returncode:
        sys.stderr.write(r.stderr); raise SystemExit(f'step failed: {" ".join(os.path.basename(a) for a in args[:2])}')
    return r.stdout

def extract(nds, out):
    rom = ndspy.rom.NintendoDSRom.fromFile(nds)
    for fid in range(len(rom.files)):
        p = rom.filenames.filenameOf(fid)
        if p is None: continue
        q = os.path.join(out, p); os.makedirs(os.path.dirname(q), exist_ok=True)
        open(q, 'wb').write(rom.files[fid])
    open(os.path.join(out, 'arm9.bin'), 'wb').write(rom.arm9)
    return rom

def sha1(p): return hashlib.sha1(open(p, 'rb').read()).hexdigest()

# ---------------- control-code conversion ----------------
TOK = re.compile(r'\[(F[AIOU]|I.)\]')
JPCODE = re.compile(r'F([AIOU])|I(.)')

def conv(text, is_english, esc):
    """esc(byte)->escape string for the target tool."""
    if is_english:
        def rep(m):
            t = m.group(1)
            return esc(0x1C if t[0] == 'F' else 0x1D) + t[1]
        out = TOK.sub(rep, text)
        if '[' in TOK.sub('', text):
            pass  # literal '[' is allowed, just not recommended
        return out
    def rep(m):
        if m.group(1): return esc(0x1C) + m.group(1)
        return esc(0x1D) + m.group(2)
    return JPCODE.sub(rep, text)

# ---------------- init ----------------
def cmd_init(a):
    proj = a.project; tr = os.path.join(proj, 'translation'); os.makedirs(tr, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        fs = os.path.join(td, 'fs'); rom = extract(a.rom, fs)
        # script
        rows = []
        for f in SC_FILES:
            tmp = os.path.join(td, os.path.basename(f) + '.csv')
            run(os.path.join(TOOLS, 'sc_tool.py'), 'dump', os.path.join(fs, f), tmp)
            with open(tmp, newline='', encoding='utf-8-sig') as fh:
                for r in csv.DictReader(fh):
                    rows.append({'file': f, **r})
        write_csv(os.path.join(tr, 'script.csv'), rows)
        run(os.path.join(TOOLS, 'mes_tool.py'), 'dump', fs, os.path.join(tr, 'messages.csv'))
        import repo_csv                                   # names: structure from translations/names_en.csv,
        repo_csv.write_names_template(rom.arm9, os.path.join(HERE, 'translations', 'names_en.csv'),
                                      os.path.join(tr, 'names.csv'))   # text from your arm9
    open(os.path.join(proj, 'original.sha1'), 'w').write(sha1(a.rom) + '\n')
    print('project ready:', tr)

def write_csv(p, rows):
    with open(p, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

def read_csv(p):
    with open(p, newline='', encoding='utf-8-sig') as fh:
        return list(csv.DictReader(fh))

# ---------------- build ----------------
def cmd_build(a):
    proj = a.project; tr = os.path.join(proj, 'translation')
    want = open(os.path.join(proj, 'original.sha1')).read().strip()
    if sha1(a.rom) != want:
        raise SystemExit('input ROM does not match the one this project was initialised from')
    with tempfile.TemporaryDirectory() as td:
        fs = os.path.join(td, 'fs'); rom = extract(a.rom, fs)
        arm9 = os.path.join(fs, 'arm9.bin')

        # 1. arm9 names/menus (+ ITCM string pool, + Latin name entry)
        print('== arm9 strings + name entry')
        import ne_patches
        ne_patches.KEEP_KANA = a.keep_kana
        newa = ne_patches.build_arm9(os.path.join(tr, 'names.csv'), open(arm9, 'rb').read(),
                                     align=a.align, repack=a.arm9_repack, name_entry=not a.no_name_entry)
        # 1b. birthday calendar grid at fixed cell positions (MO01; code + table in the ITCM pool)
        import bday_patch, typeset_check as _tc
        newa = bytearray(newa)
        bday_patch.apply(newa, bytes([6] * 96) if a.no_vwf else _tc.table_for_original(open(arm9, 'rb').read()))
        import cannonpick_patch                         # refit cannon picker: "Pow N" on line 2 (MO17)
        cannonpick_patch.apply(newa)
        if not a.no_vwf:                                # Prices buttons: short labels for categories > 36 px
            import center_patch
            used = center_patch.apply_pool(newa, _tc.table_for_original(rom.arm9))
            print('Prices buttons:', ', '.join('%s -> %s' % kv for kv in used.items() if kv[0] != kv[1]))
        open(arm9, 'wb').write(bytes(newa))

        # 2. messages + help (+ MESFILE tables, maybe 8 KB cache patch)
        print('== MESFILE / HELP')
        rows = read_csv(os.path.join(tr, 'messages.csv'))
        hx = lambda b: '\\x%02X' % b
        import help_wrap                                  # word wrap for English HELP pages
        help_wrap.set_fixed() if a.no_vwf else help_wrap.set_arm9(rom.arm9)
        help_jp = []                                      # --no-vwf: pages kept in Japanese
        for r in rows:
            if r['file'] == MES:
                eng = r['english'].strip() != ''
                r['english'] = conv(r['english'] if eng else r['japanese'], eng, hx)
            elif r['file'] == HELP and r['english'].strip():
                try: r['english'] = help_wrap.wrap_checked(r['english'], r['index'])
                except ValueError as e:
                    if not a.no_vwf: raise SystemExit(str(e) + ' -> shorten the page in messages.csv')
                    # English HELP is written for the VWF font; at a fixed 6 px some pages need > 10 rows,
                    # which would overrun the HELP surface. Keep those pages Japanese (links intact).
                    r['english'] = ''; help_jp.append(r['index'])
        if help_jp:
            print('WARNING --no-vwf: %d HELP pages do not fit at fixed width and stay Japanese: %s'
                  % (len(help_jp), ' '.join(help_jp)))
        tmpcsv = os.path.join(td, 'messages.csv'); write_csv(tmpcsv, rows)
        out = os.path.join(td, 'mes_out')
        run(os.path.join(TOOLS, 'mes_tool.py'), 'build', fs, tmpcsv, out)
        for f in (MES, HELP): shutil.copy(os.path.join(out, f), os.path.join(fs, f))
        shutil.copy(os.path.join(out, 'arm9.bin'), arm9)

        # 3. F/I control-code patch
        b = bytearray(open(arm9, 'rb').read())
        for off, orig_sha1, new in FI_PATCH:
            if hashlib.sha1(bytes(b[off:off + 4])).hexdigest() != orig_sha1:
                raise SystemExit('unexpected arm9 bytes at %#x (F/I patch)' % off)
            b[off] = new
        # 3b. font: variable-width (default) or fixed-width + HELP single-byte fix. Must be last
        #     arm9 patch: it grows the ITCM autoload block.
        import vwf
        (vwf.apply_help_fix if a.no_vwf else vwf.apply_vwf)(b)
        import font_descender_patch, nlflush_patch      # order: VWF -> font (descenders + ~ " ') -> newline flush
        font_descender_patch.apply(b); nlflush_patch.apply(b)
        import numfmt_patch, itempanel_patch, btnlabel_patch, tilepanel_patch
        if not a.no_vwf: center_patch.apply_code(b)     # narrow-slot centring in px (blank Prices buttons), Goods Info notes
        numfmt_patch.apply(b)                           # ASCII %s numbers
        itempanel_patch.apply(b)                        # item panel: room column follows the category (IPW1, ITCM), "Effect 34"
        if not a.no_vwf: btnlabel_patch.apply(b)        # button-bar label widths; needs VWF block; grows ITCM
        tilepanel_patch.apply(b)                        # ASCII pairs in the sea-mode tile panels; grows ITCM
        import bootfix_patch                            # boot race fix (melonDS white screen); appends to arm9 -> LAST
        bootfix_patch.apply(b, rom.arm7)
        print('== font:', 'fixed-width + HELP fix' if a.no_vwf else 'variable-width')
        open(arm9, 'wb').write(b)

        # 3d. typesetting report (real width table of THIS build; never fails the build)
        import typeset_check
        summ, iss = typeset_check.check(tr, typeset_check.table_from_arm9(b))
        print('== typeset_check:', typeset_check.summary_line(summ))
        bad = [i for i in iss if i['issue'].startswith('overflow') or i['issue'] in ('leading_space', 'menu_wide', 'slot_wide')]
        for i in bad[:20]: print('   %-16s %-30s %s' % (i['issue'], i['key'], i['detail']))
        if len(bad) > 20: print('   ... %d more (python3 -I tools/typeset_check.py <translation> <out.nds> -v)' % (len(bad) - 20))

        # 3c. graphics
        gstep = os.path.join(HERE, 'graphics', 'graphics_step.py')
        if os.path.exists(gstep) and not a.no_graphics:
            import importlib.util
            spec = importlib.util.spec_from_file_location('graphics_step', gstep)
            g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
            print('== graphics'); g.apply(fs, orig_arm9=rom.arm9)

        # 4. scenario scripts
        print('== scenario scripts')
        allrows = read_csv(os.path.join(tr, 'script.csv'))
        bx = lambda v: '{%02X}' % v
        for f in SC_FILES:
            rows = [dict(r) for r in allrows if r['file'] == f]
            for r in rows:
                del r['file']
                eng = r['english'].strip() != ''
                r['english'] = conv(r['english'] if eng else r['japanese'], eng, bx)
            tmpcsv = os.path.join(td, os.path.basename(f) + '.csv'); write_csv(tmpcsv, rows)
            dst = os.path.join(td, os.path.basename(f))
            run(os.path.join(TOOLS, 'sc_tool.py'), 'build', os.path.join(fs, f), tmpcsv, dst)
            run(os.path.join(TOOLS, 'sc_tool.py'), 'check', dst)
            shutil.copy(dst, os.path.join(fs, f))

        # 5. assemble ROM
        for fid in range(len(rom.files)):
            p = rom.filenames.filenameOf(fid)
            if p is None: continue
            new = open(os.path.join(fs, p), 'rb').read()
            if new != rom.files[fid]: rom.files[fid] = new
        rom.arm9 = open(arm9, 'rb').read()
        import banner_patch                             # DS menu title (6 language slots) + banner CRC
        rom.iconBanner = banner_patch.apply(rom.iconBanner)
        print('== banner:', ' / '.join(banner_patch.TITLE.split('\n')))
        rom.saveToFile(a.out)
        print('wrote', a.out)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    i = sp.add_parser('init'); i.add_argument('rom'); i.add_argument('project')
    b = sp.add_parser('build'); b.add_argument('rom'); b.add_argument('project'); b.add_argument('out')
    b.add_argument('--align', type=int, default=4); b.add_argument('--arm9-repack', action='store_true')
    b.add_argument('--no-vwf', action='store_true', help='fixed 6 px ASCII (HELP fix still applied)')
    b.add_argument('--no-name-entry', action='store_true', help='keep the kana name-entry grid')
    b.add_argument('--keep-kana', action='store_true', help='keep the hiragana/katakana pages in name entry (v0.3.2 layout)')
    b.add_argument('--no-graphics', action='store_true')
    a = ap.parse_args()
    {'init': cmd_init, 'build': cmd_build}[a.cmd](a)
