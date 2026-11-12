#!/usr/bin/env python3
"""repo_csv.py - convert between the public English-only CSVs (translations/*_en.csv) and the
working CSVs that dk4.py uses (translation/{script,messages,names}.csv with a `japanese` column).

The public repository may not contain any Japanese text, so every public row carries only
  * its key (where the text lives in the ROM),
  * `src_sha1` = SHA-1 of the source text as dk4.py dumps it (the `japanese` cell, UTF-8),
  * the English text.
The source text is re-read from YOUR ROM at build time and checked against `src_sha1` row by row,
so a wrong ROM, a different revision or a misaligned row is reported instead of silently
inserting text in the wrong place.

  repo_csv.py project <original.nds> <translations_dir> <project_dir>
        dump the source text from the ROM, join the English by key, verify every hash and write
        <project_dir>/translation/{script,messages,names}.csv + original.sha1 (+ glossary.csv)
  repo_csv.py export <project_dir> <translations_dir>
        the reverse: write the public *_en.csv files from an edited working project

Keys:  script   file, block, ins, slot          (data/SC0-3.DK4 event scripts)
       messages file, entry, index              (COMMON/MESFILE.DK4 and COMMON/HELP.DK4)
(script rows are split into script_SC0_en.csv .. script_SC3_en.csv)
       names    offset                          (arm9 file offset of the original string)
In names_en.csv, characters outside ASCII (the few UI strings that keep a full-width percent sign or
the circle/cross marks) are written as \\uXXXX escapes; every other cell is plain ASCII.
"""
import csv, hashlib, os, re, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ROM_SHA1 = '57000b53914b27e20598fe35d6ed2abbb5905cdd'
SC_FILES = ['data/SC0.DK4', 'data/SC1.DK4', 'data/SC2.DK4', 'data/SC3.DK4']
MES, HELP = 'COMMON/MESFILE.DK4', 'COMMON/HELP.DK4'

# working CSV columns (exactly as dk4.py init writes them) and public columns
WORK = {
    'script': ['file', 'block', 'ins', 'slot', 'kind', 'speaker', 'pos', 'japanese', 'english'],
    'messages': ['file', 'entry', 'index', 'japanese', 'english'],
    'names': ['offset', 'ram_addr', 'group', 'ref_type', 'max_bytes', 'japanese', 'english', 'ref_sites',
              'table(base/stride)'],
}
KEY = {'script': ['file', 'block', 'ins', 'slot'], 'messages': ['file', 'entry', 'index'], 'names': ['offset']}
PUBLIC = {k: [c for c in v if c not in ('japanese', 'english')] + ['src_sha1', 'english'] for k, v in WORK.items()}
NAMES_EN = {'messages': 'messages_en.csv', 'names': 'names_en.csv',
            'script': 'script_SC*_en.csv'}       # script: one file per scenario file (keeps each < 1 MB)


def public_files(kind):
    if kind != 'script': return [(None, NAMES_EN[kind])]
    return [(f, 'script_%s_en.csv' % os.path.basename(f).split('.')[0]) for f in SC_FILES]


def read_public(tr_dir, kind):
    rows = []
    for _, name in public_files(kind): rows += read_csv(os.path.join(tr_dir, name))
    return rows


def write_public(tr_dir, kind, pub):
    os.makedirs(tr_dir, exist_ok=True)
    for f, name in public_files(kind):
        part = [r for r in pub if f is None or r['file'] == f]
        write_csv(os.path.join(tr_dir, name), PUBLIC[kind], part, bom=False)
    if kind == 'script' and sum(1 for r in pub if r['file'] not in SC_FILES):
        raise SystemExit('script rows outside SC0-3')


def src_sha1(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()


def esc(s):
    return ''.join(c if ord(c) < 0x80 else '\\u%04X' % ord(c) for c in s)


def unesc(s):
    return re.sub(r'\\u([0-9A-Fa-f]{4})', lambda m: chr(int(m.group(1), 16)), s)


def read_csv(p):
    with open(p, newline='', encoding='utf-8-sig') as fh:
        return list(csv.DictReader(fh))


def write_csv(p, cols, rows, bom=True):
    """bom=True: working CSV (as dk4.py writes it); bom=False: public CSV (UTF-8, LF)"""
    with open(p, 'w', newline='', encoding='utf-8-sig' if bom else 'utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\r\n' if bom else '\n')
        w.writeheader()
        for r in rows: w.writerow({c: r[c] for c in cols})


def sha1_file(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ source text from the ROM
def names_japanese(arm9, offset):
    """the original string at an arm9 file offset, written the way names.csv writes it"""
    o = int(offset, 16)
    e = arm9.index(0, o)
    return bytes(arm9[o:e]).decode('cp932').replace('\n', '\\n')


def dump_source(rom_path):
    """-> (rom, {'script': rows, 'messages': rows}) with the `japanese` column filled from the ROM"""
    import ndspy.rom
    import sc_tool, mes_tool
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    out = {}
    with tempfile.TemporaryDirectory() as td:
        fs = os.path.join(td, 'fs')
        for f in SC_FILES + [MES, HELP]:
            q = os.path.join(fs, f); os.makedirs(os.path.dirname(q), exist_ok=True)
            open(q, 'wb').write(rom.files[rom.filenames.idOf(f)])
        open(os.path.join(fs, 'arm9.bin'), 'wb').write(rom.arm9)
        rows = []
        for f in SC_FILES:
            tmp = os.path.join(td, os.path.basename(f) + '.csv')
            _quiet(sc_tool.dump, os.path.join(fs, f), tmp)
            rows += [{'file': f, **r} for r in read_csv(tmp)]
        out['script'] = rows
        tmp = os.path.join(td, 'messages.csv')
        _quiet(mes_tool.dump, fs, tmp)
        out['messages'] = read_csv(tmp)
    return rom, out


def _quiet(fn, *a):
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


# ------------------------------------------------------------------ public -> working
def _key(kind, r): return tuple(r[k] for k in KEY[kind])


def join(kind, src_rows, pub_rows):
    """working rows (source order) = source rows + English from the public rows; verifies src_sha1."""
    pub = {}
    for r in pub_rows:
        k = _key(kind, r)
        if k in pub: raise SystemExit('%s: duplicate key %s in the public CSV' % (kind, '/'.join(k)))
        pub[k] = r
    errs = []; out = []
    for s in src_rows:
        k = _key(kind, s); p = pub.pop(k, None)
        if p is None:
            errs.append('%s %s: row missing from %s' % (kind, '/'.join(k), NAMES_EN[kind])); continue
        if src_sha1(s['japanese']) != p['src_sha1']:
            errs.append('%s %s: source text in your ROM does not match src_sha1' % (kind, '/'.join(k))); continue
        for c in PUBLIC[kind]:
            if c in ('src_sha1', 'english') or c in KEY[kind]: continue
            if c in s and s[c] != p[c]:
                errs.append('%s %s: column %s is %r in your ROM, %r in the CSV' % (kind, '/'.join(k), c, s[c], p[c]))
        r = dict(s); r['english'] = unesc(p['english'])
        out.append(r)
    for k in pub: errs.append('%s %s: row not found in your ROM' % (kind, '/'.join(k)))
    if errs:
        raise SystemExit('\n'.join(errs[:30]) + ('\n... %d more' % (len(errs) - 30) if len(errs) > 30 else '')
                         + '\n-> is this the right ROM (SHA-1 %s)?' % ROM_SHA1)
    return out


def names_source(arm9, pub_rows):
    """names.csv source rows: the structure columns come from names_en.csv, the text from arm9"""
    rows = []
    for p in pub_rows:
        r = {c: p[c] for c in WORK['names'] if c not in ('japanese', 'english')}
        r['japanese'] = names_japanese(arm9, p['offset'])
        rows.append(r)
    return rows


def write_names_template(arm9, names_en, out_csv):
    """dk4.py init: names.csv with the original text and an empty english column"""
    rows = names_source(arm9, read_csv(names_en))
    for r in rows: r['english'] = ''
    write_csv(out_csv, WORK['names'], rows)


def make_project(rom_path, tr_dir, proj, glossary=None, log=print):
    if sha1_file(rom_path) != ROM_SHA1:
        raise SystemExit('%s is not the expected ROM (SHA-1 %s). See README.md.' % (rom_path, ROM_SHA1))
    rom, src = dump_source(rom_path)
    pub = {k: read_public(tr_dir, k) for k in WORK}
    src['names'] = names_source(rom.arm9, pub['names'])
    os.makedirs(os.path.join(proj, 'translation'), exist_ok=True)
    for kind in ('script', 'messages', 'names'):
        rows = join(kind, src[kind], pub[kind])
        write_csv(os.path.join(proj, 'translation', kind + '.csv'), WORK[kind], rows)
        log('%-8s %6d rows verified (%d with English)' % (kind, len(rows), sum(1 for r in rows if r['english'].strip())))
    open(os.path.join(proj, 'original.sha1'), 'w').write(ROM_SHA1 + '\n')
    if glossary and os.path.exists(glossary):
        shutil.copyfile(glossary, os.path.join(proj, 'glossary.csv'))
    return proj


# ------------------------------------------------------------------ working -> public
def public_rows(kind, work_rows):
    out = []
    for r in work_rows:
        p = {c: r[c] for c in PUBLIC[kind] if c not in ('src_sha1', 'english')}
        p['src_sha1'] = src_sha1(r['japanese'])
        p['english'] = esc(r['english']) if kind == 'names' else r['english']
        if kind != 'names' and any(ord(c) >= 0x80 for c in r['english']):
            raise SystemExit('%s %s: English must be plain ASCII' % (kind, '/'.join(_key(kind, r))))
        out.append(p)
    return out


def export(proj, tr_dir):
    for kind in WORK:
        rows = read_csv(os.path.join(proj, 'translation', kind + '.csv'))
        write_public(tr_dir, kind, public_rows(kind, rows))
        print('%s: %d rows -> %s' % (kind, len(rows), os.path.join(tr_dir, NAMES_EN[kind])))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['project'] and len(a) == 4: make_project(a[1], a[2], a[3])
    elif a[:1] == ['export'] and len(a) == 3: export(a[1], a[2])
    else: print(__doc__); sys.exit(1)
