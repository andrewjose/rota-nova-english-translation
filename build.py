#!/usr/bin/env python3
"""build.py - build the English Daikoukai Jidai IV: Rota Nova from your own ROM, in one command.

  python3 build.py --rom "Daikoukai Jidai IV - Rota Nova (Japan).nds" [--workdir work] [--out FILE]
                   [--project-only] [dk4.py build options: --no-vwf --no-name-entry --keep-kana --no-graphics --align N]

Steps:
  1. checks the ROM (SHA-1 57000b53914b27e20598fe35d6ed2abbb5905cdd);
  2. rebuilds the full working CSVs in <workdir>/project/translation/ from the source text in your ROM plus the
     English in translations/*_en.csv, verifying each row's src_sha1 (tools/repo_csv.py);
  3. runs `dk4.py build` on that project -> <workdir>/out/DK4_RotaNova_English_v<VERSION>.nds
     (all text, code patches, font and the 30 regenerated images).
--project-only stops after step 2 (to edit the working CSVs, then `python3 dk4.py build ...` yourself, and
`python3 tools/repo_csv.py export <workdir>/project translations` to turn your edits back into public CSVs).
Everything game-derived stays in <workdir> (git-ignored).
"""
import argparse, hashlib, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import repo_csv

VERSION = open(os.path.join(HERE, 'VERSION')).read().strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--rom', required=True, help='your Japanese ROM (ADKJ)')
    ap.add_argument('--workdir', default=os.path.join(HERE, 'work'))
    ap.add_argument('--out', help='output .nds (default <workdir>/out/DK4_RotaNova_English_v<VERSION>.nds)')
    ap.add_argument('--project-only', action='store_true')
    ap.add_argument('--no-vwf', action='store_true'); ap.add_argument('--no-name-entry', action='store_true')
    ap.add_argument('--keep-kana', action='store_true')
    ap.add_argument('--no-graphics', action='store_true'); ap.add_argument('--align', type=int)
    a = ap.parse_args()
    proj = os.path.join(a.workdir, 'project')
    print('== checking ROM and joining translations/*_en.csv with the source text of your ROM')
    repo_csv.make_project(a.rom, os.path.join(HERE, 'translations'), proj, os.path.join(HERE, 'glossary.csv'))
    if a.project_only:
        print('project ready:', proj); return
    out = a.out or os.path.join(a.workdir, 'out', 'DK4_RotaNova_English_v%s.nds' % VERSION)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    cmd = [sys.executable, '-I', os.path.join(HERE, 'dk4.py'), 'build', a.rom, proj, out]
    for f in ('no_vwf', 'no_name_entry', 'keep_kana', 'no_graphics'):
        if getattr(a, f): cmd.append('--' + f.replace('_', '-'))
    if a.align is not None: cmd += ['--align', str(a.align)]
    print('== dk4.py build'); sys.stdout.flush()
    r = subprocess.run(cmd)
    if r.returncode: sys.exit(r.returncode)
    h = hashlib.md5(open(out, 'rb').read()).hexdigest()
    print('== done: %s (MD5 %s)' % (out, h))


if __name__ == '__main__':
    main()
