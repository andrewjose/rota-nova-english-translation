#!/usr/bin/env python3
"""English graphics for Daikoukai Jidai IV: Rota Nova (DS).

No game art is stored in this repository. The 51 English images are regenerated from the original
files of YOUR ROM on every build by the scripts in scripts/ (label text, positions, fonts and
clean-up rules), and every result is checked against manifest.json, which holds only SHA-1 hashes:
  orig = the untouched file from the Japanese ROM, new = the image that was playtested in v0.3.x.

  apply(fs_dir, orig_arm9=None)   pipeline hook (dk4.py build). fs_dir = extracted ROM filesystem whose
                                  graphics files are still the originals; orig_arm9 = the ORIGINAL arm9
                                  (source of the game's 5 px ASCII font used for the button atlases).
CLI:
  graphics_step.py build <orig_fs_dir> <out_dir> [--preview <dir>]   generate the images (+ before/after PNGs)
  graphics_step.py rom <orig.nds> <out.nds>                          test ROM with only the graphics changes
  graphics_step.py manifest <orig_fs_dir> <out_dir>                  (developers) rewrite manifest.json

The renders use system fonts (DejaVu Sans 2.37, DejaVu Sans Condensed, Liberation Sans 2.1.5; Debian/Ubuntu:
fonts-dejavu-core fonts-dejavu-extra fonts-liberation). Set DK4_FONT_DIR to a folder holding the same .ttf files
if they live elsewhere. Other font versions can shift a few anti-aliased pixels: the build then warns and uses the
images anyway; set DK4_GFX_STRICT=1 to make that an error.
"""
import sys, os, hashlib, shutil, json, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, 'manifest.json')
sys.path.insert(0, os.path.join(HERE, 'scripts'))


def sha1(b): return hashlib.sha1(b).hexdigest()


def _font(fs, orig_arm9):
    import gfxlib
    if orig_arm9 is None: orig_arm9 = open(os.path.join(fs, 'arm9.bin'), 'rb').read()
    gfxlib.set_ascii_font(orig_arm9)


def generate(fs, out, prev=None, orig_arm9=None, log=print):
    """run every per-image script: original files in fs -> English files in out"""
    import do_panels, do_dock, do_title, do_misc, do_atlas, do_fls, do_dsobj, do_online, do_onlineui, do_logo
    _font(fs, orig_arm9)
    os.makedirs(out, exist_ok=True)
    if prev: os.makedirs(prev, exist_ok=True)
    for m in (do_panels, do_dock, do_title, do_misc, do_atlas, do_fls, do_dsobj, do_online, do_onlineui, do_logo): m.run(fs, out, prev, log=log)
    files = []
    for root, _, fl in os.walk(out):
        files += [os.path.relpath(os.path.join(root, f), out).replace(os.sep, '/') for f in fl]
    return sorted(files)


def check(fs, out, log=print):
    """compare a generated set with manifest.json -> list of files whose result differs from the release"""
    man = json.load(open(MANIFEST)); bad = []
    for rel, h in sorted(man.items()):
        if sha1(open(os.path.join(fs, rel), 'rb').read()) != h['orig']:
            raise SystemExit(f'graphics: {rel} in your ROM is not the original file')
        if sha1(open(os.path.join(out, rel), 'rb').read()) != h['new']: bad.append(rel)
    return bad


def apply(fs_dir, log=print, orig_arm9=None):
    man = json.load(open(MANIFEST))
    todo = []
    for rel, h in sorted(man.items()):
        cur = sha1(open(os.path.join(fs_dir, rel), 'rb').read())
        if cur == h['new']: continue
        if cur != h['orig']: raise SystemExit(f'graphics: {rel} is neither the original nor the English version')
        todo.append(rel)
    if not todo:
        log(f'graphics: all {len(man)} files already English'); return sorted(man)
    with tempfile.TemporaryDirectory() as td:
        made = generate(fs_dir, td, None, orig_arm9, log=lambda *a: None)
        missing = sorted(set(man) - set(made))
        if missing: raise SystemExit('graphics: not generated: ' + ', '.join(missing))
        bad = [r for r in todo if sha1(open(os.path.join(td, r), 'rb').read()) != man[r]['new']]
        if bad:
            msg = (f'graphics: {len(bad)} file(s) differ from the tested release (font versions?): ' + ', '.join(bad))
            if os.environ.get('DK4_GFX_STRICT') == '1': raise SystemExit(msg)
            log('WARNING ' + msg)
        for rel in todo: shutil.copyfile(os.path.join(td, rel), os.path.join(fs_dir, rel))
    log(f'graphics: replaced {len(todo)} of {len(man)} files ({len(man) - len(bad)} identical to the release)')
    return sorted(man)


def rom(src, dst, log=print):
    import ndspy.rom
    r = ndspy.rom.NintendoDSRom.fromFile(src)
    man = json.load(open(MANIFEST))
    with tempfile.TemporaryDirectory() as td:
        fs = os.path.join(td, 'fs')
        for rel in man:
            q = os.path.join(fs, rel); os.makedirs(os.path.dirname(q), exist_ok=True)
            open(q, 'wb').write(r.files[r.filenames.idOf(rel)])
        apply(fs, log, orig_arm9=r.arm9)
        for rel in man: r.files[r.filenames.idOf(rel)] = open(os.path.join(fs, rel), 'rb').read()
    r.saveToFile(dst); log(f'wrote {dst} ({len(man)} files replaced)')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['build'] and len(a) >= 3:
        prev = a[a.index('--preview') + 1] if '--preview' in a else None
        generate(a[1], a[2], prev)
        bad = check(a[1], a[2])
        print('%d files; %s' % (len(json.load(open(MANIFEST))),
                                'all identical to the release' if not bad else 'differ from the release: ' + ', '.join(bad)))
    elif a[:1] == ['rom'] and len(a) == 3: rom(a[1], a[2])
    elif a[:1] == ['manifest'] and len(a) == 3:
        made = generate(a[1], a[2])
        man = {rel: {'orig': sha1(open(os.path.join(a[1], rel), 'rb').read()),
                     'new': sha1(open(os.path.join(a[2], rel), 'rb').read())} for rel in made}
        json.dump(man, open(MANIFEST, 'w'), indent=1, sort_keys=True); print(f'{len(man)} files -> {MANIFEST}')
    else: print(__doc__)
