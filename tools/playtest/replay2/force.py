"""force.py - show never-shown script rows in the real game by redirecting the script walker (v0.3.2 pass).

  python3 -I force.py --keys never_shown_keys.csv --reason flag-gated --base st/raf_prompt_ceuta.dst --out out_force

For every block that holds target rows (file, block, ins, slot from the keys CSV):
  1. load the base savestate (a "stop at <port>?" prompt), arm kit.run_event(block, file), press A;
  2. let the block run normally until the walker reaches its first text-kind instruction (so the scene,
     portraits and speaker set-up run as in play);
  3. from then on, each time the walker is about to decode an instruction, point it at the next target
     row instead (write the instruction pointer at [r1+4] in the walker hook at 0x0202A510);
     for an 8-variant line (op 0x41xx) the loaded copy of the instruction is patched first so every slot
     offset points at the wanted variant (mask byte cleared), so the game prints exactly that variant;
  4. capture each box / menu with the same checks as replay2.py (ink count per line vs the font, text wider
     than the box, ink outside the box, non-ASCII bytes, blank glyphs; menus: ink per option, width vs the
     highlight bar).
The text goes through the game's own expansion (names, numbers) and printer, so what is checked is what a
player would see, except that the surrounding story state (who is speaking, which names are filled in) is
the base save's, not the branch's own.
Writes <out>/rows.csv (one row per captured box, with target key), <out>/targets.csv (status per target),
<out>/shots/*.png. Resumable: targets already in targets.csv are skipped.
"""
import sys, os, csv, json, time, argparse, hashlib, collections, struct
HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
sys.path[:0] = [HERE, PLAY, os.path.join(PLAY, 'kit'), os.path.dirname(PLAY)]
import kit
from replay import Replayer, load_sc, bottom, icon_on, check_box, PRINT_DLG, PRINTER
from replay2 import check_menu, cyan_box, tok_re, PITCH

TEXTK = ('text', 'textref', 'choice', 'choice1')


class Forcer(Replayer):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        k = self.k; m = k.m; R = k.R
        self.plan = None; self.early = False
        m.register_exec(kit.A_WALK, self.h_walk2)
        m.register_exec(PRINTER, self.h_print2)
        m.register_exec(kit.A_LOADBLK, self.h_load2)
        m.register_exec(kit.A_EXEC, self.h_exec2)

    # ---- hooks (run synchronously inside the emulated CPU) ----
    def h_load2(self, a, s): self.pend_load = self.k.R.r1
    def h_exec2(self, a, s):
        self.cur_code = self.k.r32(self.k.R.r1 + 4); self.cur_blk = self.pend_load

    def h_print2(self, a, s):
        k = self.k; R = k.R
        if R.r14 == PRINT_DLG: self.ev.append(('print', k.rbytes(R.r1, 1200).split(b'\0')[0]))
        else: self.ev.append(('printx', R.r14, k.rbytes(R.r1, 300).split(b'\0')[0]))

    def h_walk2(self, a, s):
        k = self.k; R = k.R; P = self.plan
        ptr = k.r32(R.r1 + 4)
        self.ev.append(('walk', ptr))
        if P is None or self.cur_code is None or self.cur_blk != P['block']: return
        pos = ptr - self.cur_code + 8
        i, x = self.ins_of(P['block'], pos)
        T = P['targets']
        if P['phase'] == 'seek':
            if not self.early and (x is None or x.kind not in TEXTK + ('end',)): return
            P['i'] = 0; self._goto(R, T[0]); return
        if P['phase'] == 'at':
            cur = T[P['i']]
            if pos == cur['pos']: return
            # walker moved past the current target: next one
            P['i'] += 1
            if P['i'] < len(T): self._goto(R, T[P['i']])
            else: P['phase'] = 'free'

    def _goto(self, R, t):
        k = self.k; P = self.plan
        addr = self.cur_code + t['pos'] - 8
        if t['kind'] == 'choice' and t['slot'] is not None:      # 8-variant: make every slot print variant <slot>
            x = t['x']; offs = x.meta['offs']; o = offs[t['slot']]
            hw = k.r16(addr); k.w16(addr, hw & 0xFF00)                 # mask byte 0: all slots inline
            for j in range(8): k.w16(addr + 2 + 2 * j, o)
        k.w32(R.r1 + 4, addr)
        P['phase'] = 'at'; t['reached'] = True

    # ---- one job = one block, a chain of targets ----
    def run_plan(self, file, blk, targets, rows):
        ds, k = self.ds, self.k
        ds.load(self.base); ds.wait(1)
        self.ev.clear(); self.cur_code = None; self.cur_blk = None; self.pend_load = None
        for t in targets: t['reached'] = False; t['boxes'] = 0; t['flags'] = []
        self.plan = P = dict(block=blk, targets=targets, phase='seek', i=-1)
        self.file = file
        st = k.run_event(blk, file)
        ds.hold('A', 6)
        frames = 0; last_prog = 0; pending = False; cur_text = None; print_frame = 0; print_hash = None
        prev_hash = None; stable = 0; status = 'ok'; printx = []; nbox = 0
        while True:
            step = 2 if pending else 12
            for _ in range(step - 1): ds.e.skip_next_frame(); ds.e.cycle(with_joystick=False)
            ds.e.cycle(with_joystick=False); frames += step
            for e in self.ev:
                if e[0] == 'walk': last_prog = frames
                elif e[0] == 'print':
                    cur_text = e[1]; pending = True; last_prog = frames; print_frame = frames; print_hash = prev_hash
                elif e[0] == 'printx': printx.append(e[2])
            self.ev.clear()
            if st['done']: break
            pc = k.R.r15 & 0xFFFFFFFF
            if not (0x01FF8000 <= pc < 0x02400000 or 0x0B000000 <= pc < 0x0B004000 or 0xFFFF0000 <= pc):
                status = 'crash:pc=%08x' % pc; break
            im = ds.e.screenshot(); b = bottom(im)
            h = hashlib.md5(b.tobytes()).digest()
            stable = stable + 1 if h == prev_hash else 0
            prev_hash = h
            cur = targets[P['i']] if P['phase'] == 'at' else None
            # menus: the target is a 0x21/0x22 choice and the highlight bar is up
            if cur is not None and cur['kind'] == 'choice1' and stable >= 3 and cur['boxes'] == 0:
                x = cur['x']; n = x.meta['n']; stat = dict(x.texts)
                opts = [stat.get(j) for j in range(n)]
                pr = [t for t in printx if t][-n:]
                if len(pr) == n and all(o is None or tok_re(o).match(p) for o, p in zip(opts, pr)): opts = pr
                flags, hb = check_menu(b, opts, self.font)
                if hb is None and frames - last_prog < 200: continue
                nbox += 1; cur['boxes'] += 1; cur['flags'] += flags
                name = 'F%d_b%03d_i%03d_menu' % (file, blk, cur['ins'])
                im.save(os.path.join(self.out, 'shots', name + '.png'))
                for j in range(n):
                    rows.append(dict(file=file, block=blk, ins=cur['ins'], slot=j, kind='choice1', shot=name + '.png',
                                     flags=';'.join(flags), text=(opts[j] or b'').decode('latin-1')))
                pending = False; printx = []
                ds.hold('A', 8); frames += 10; stable = 0; last_prog = frames
                continue
            ic = icon_on(b)
            fresh = frames - print_frame >= 6 and (h != print_hash or frames - print_frame > 40)
            if pending and stable >= 2 and fresh and ic:
                flags = check_box(b, cur_text, 0, self.font) if cur_text else []
                if any(f.startswith(('ink_', 'empty')) for f in flags) and frames - print_frame < 90:
                    stable = 0; continue
                nbox += 1
                tid = cur['ins'] if cur is not None else -1
                slot = cur['slot'] if cur is not None and cur['slot'] is not None else 0
                name = 'F%d_b%03d_i%03d_s%s_n%03d' % (file, blk, tid, slot, nbox)
                im.save(os.path.join(self.out, 'shots', name + '.png'))
                if cur is not None:
                    cur['boxes'] += 1; cur['flags'] += flags
                    exp = None
                    if cur['kind'] == 'choice':
                        exp = dict(cur['x'].texts).get(cur['slot'])
                    elif cur['kind'] == 'text':
                        exp = cur['x'].texts[0][1]
                    match = ''
                    if exp is not None and cur['boxes'] == 1:
                        ok = tok_re(exp).match(cur_text) is not None
                        if not ok:      # long texts print in pages: compare the start, tokens aside
                            head = exp.split(b'[')[0][:16]
                            ok = cur_text.startswith(head) if head else True
                        match = 'match' if ok else 'nomatch'
                    rows.append(dict(file=file, block=blk, ins=cur['ins'], slot=slot, kind=cur['kind'], shot=name + '.png',
                                     flags=';'.join(flags + ([match] if match == 'nomatch' else [])),
                                     text=cur_text.decode('latin-1').replace('\n', '\\n')))
                pending = False
                ds.hold('A', 8); frames += 10; stable = 0; last_prog = frames
                continue
            if P['phase'] == 'free' and not pending:
                break                                   # all targets shown: stop this job
            idle0 = frames - last_prog
            if not pending and (stable >= 4 or (idle0 > 90 and idle0 % 48 < step)):
                idle = frames - last_prog
                if idle > 500 and (idle // 48) % 3 == 1: ds.touch(128, 140, 4, 2)
                elif idle > 250 and (idle // 48) % 2 == 1: ds.hold('B', 8)
                else: ds.hold('A', 8)
                frames += 6; stable = 0
            if frames - last_prog > self.hang_frames: status = 'hang'; break
            if frames > self.max_frames: status = 'timeout'; break
        self.plan = None
        if status != 'ok':
            ds.e.screenshot().save(os.path.join(self.out, 'shots', 'F%d_b%03d_END_%s.png' % (file, blk, status.split(':')[0])))
        return status, P


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keys', required=True); ap.add_argument('--reason', default='flag-gated')
    ap.add_argument('--base', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--rom', default=None); ap.add_argument('--files', default='0,1,2,3')
    ap.add_argument('--blocks', default=''); ap.add_argument('--max-frames', type=int, default=9000)
    ap.add_argument('--hang-frames', type=int, default=720); ap.add_argument('--time-limit', type=float, default=0)
    ap.add_argument('--chain', type=int, default=12, help='max targets per job')
    ap.add_argument('--early', action='store_true', help='jump at the block\'s first instruction (for blocks that stall before their first text)')
    a = ap.parse_args()
    files = [int(x) for x in a.files.split(',')]
    keys = [r for r in csv.DictReader(open(a.keys)) if r['reason'].strip('"').startswith(a.reason)]
    os.makedirs(os.path.join(a.out, 'shots'), exist_ok=True)
    tpath = os.path.join(a.out, 'targets.csv'); rpath = os.path.join(a.out, 'rows.csv')
    done = set()
    if os.path.exists(tpath):
        for r in csv.DictReader(open(tpath)): done.add((r['file'], r['block'], r['ins'], r['slot']))
    TF = ['file', 'block', 'ins', 'slot', 'kind', 'status', 'boxes', 'flags', 'job_status']
    RF = ['file', 'block', 'ins', 'slot', 'kind', 'shot', 'flags', 'text']
    nt = not os.path.exists(tpath); nr = not os.path.exists(rpath)
    ft = open(tpath, 'a', newline=''); fr = open(rpath, 'a', newline='')
    wt = csv.DictWriter(ft, TF); wr = csv.DictWriter(fr, RF)
    if nt: wt.writeheader()
    if nr: wr.writeheader()
    t0 = time.time()
    F = None
    for file in files:
        mine = [r for r in keys if r['file'] == 'data/SC%d.DK4' % file]
        if not mine: continue
        if F is None: F = Forcer(file, a.base, a.out, 'A', a.max_frames, a.hang_frames, a.rom)
        else:                       # one emulator per process (a second DeSmuME instance kills the process)
            F.file = file; F.blocks = load_sc(file, F.rom); F.parsed = {}
        F.early = a.early
        byblk = collections.defaultdict(list)
        for r in mine:
            key = (str(file), r['block'], r['ins'], r['slot'])
            if key in done: continue
            byblk[int(r['block'])].append(r)
        wanted = set(int(x) for x in a.blocks.split(',') if x) if a.blocks else None
        for blk in sorted(byblk):
            if wanted is not None and blk not in wanted: continue
            if a.time_limit and time.time() - t0 > a.time_limit: print('time limit', flush=True); return
            F.ins_of(blk, -1); parsed = F.parsed.get(blk, {})
            byidx = {i: x for (i, x) in parsed.values()}
            # targets in script order; menus: one target per menu ins (all its option rows)
            ts = []; seen_menu = set()
            for r in sorted(byblk[blk], key=lambda r: (int(r['ins']), int(r['slot']) if r['slot'].isdigit() else 0)):
                i = int(r['ins']); x = byidx.get(i)
                if x is None: continue
                if r['kind'] == 'choice1':
                    if i in seen_menu: continue
                    seen_menu.add(i)
                slot = int(r['slot']) if r['kind'] == 'choice' and r['slot'].isdigit() else None
                ts.append(dict(ins=i, pos=x.pos, kind=r['kind'], slot=slot, x=x,
                               rows=[rr for rr in byblk[blk] if rr['ins'] == r['ins'] and (r['kind'] == 'choice1' or rr['slot'] == r['slot'])]))
            queue = [ts[j:j + a.chain] for j in range(0, len(ts), a.chain)]
            retry = 0
            while queue:
                chain = queue.pop(0); rows = []; t1 = time.time()
                status, P = F.run_plan(file, blk, chain, rows)
                for x in rows: wr.writerow(x)
                left = []
                for j, t in enumerate(chain):
                    if t['boxes'] > 0: s = 'shown'
                    elif t['reached']: s = 'reached_no_box'
                    elif status != 'ok' and j > P['i']: left.append(t); continue
                    else: s = 'not_reached'
                    for rr in t['rows']:
                        wt.writerow(dict(file=file, block=blk, ins=rr['ins'], slot=rr['slot'], kind=rr['kind'], status=s,
                                         boxes=t['boxes'], flags=';'.join(sorted(set(t['flags']))), job_status=status))
                ft.flush(); fr.flush()
                print('SC%d b%d chain %d: %s %.1fs shown %d/%d' % (file, blk, len(chain), status, time.time() - t1,
                      sum(1 for t in chain if t['boxes']), len(chain)), flush=True)
                if left:
                    retry += 1
                    if retry <= 6: queue.insert(0, left)
                    else:
                        for t in left:
                            for rr in t['rows']:
                                wt.writerow(dict(file=file, block=blk, ins=rr['ins'], slot=rr['slot'], kind=rr['kind'],
                                                 status='gave_up', boxes=0, flags='', job_status=status))
    print('ALL DONE', flush=True)


if __name__ == '__main__':
    main()
