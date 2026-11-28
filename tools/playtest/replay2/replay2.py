"""replay2.py - v0.3 event replay with branch coverage (copy/extension of kit/replay.py).

  python3 -I replay2.py --file 0 --base st/v03_raf_prompt_ceuta.dst --out out/SC0 [--time-limit S]

Phase 1 (job 'base'): every block, first choice everywhere (as kit/replay.py).
Phase 2 (BFS over choice menus, ops 0x21/0x22): for every menu first met in a run, and every option N>=1 not yet
taken anywhere, a new job = same trigger block + same earlier choices + {menu: N}. The choice is applied at the
FIRST occurrence of that menu in the run (later occurrences: option 0, so 'ask again' loops end).
Extras vs replay.py: 8-variant lines (op 0x41xx) are ink-checked too (slot = the variant printed); every menu is
screenshotted and checked (per-option ink count vs the font, option wider than the highlight bar, highlight moved
to option N after DOWN x N). Every walked instruction is logged to walks.jsonl for coverage/never-shown reasons.
Resumable: jobs already in walks.jsonl are skipped.
"""
import sys, os, csv, json, re, time, argparse, hashlib, collections
_H = os.path.dirname(os.path.abspath(__file__)); _P = os.path.dirname(_H)
sys.path[:0] = [_H, _P, os.path.join(_P, 'kit'), os.path.dirname(_P)]
import kit
import replay as R0
from replay import Replayer, bottom, icon_on, check_box, PRINT_DLG, PRINTER

MTXT = (8, 8, 8)            # menu option text colour
CYAN = (0, 160, 168)        # menu highlight bar
PITCH = 20                  # menu option pitch (px)

def tok_re(t):
    parts = re.split(rb'(\[[A-Z0-9]{1,4}\])', t)
    return re.compile(b''.join(b'.*?' if re.fullmatch(rb'\[[A-Z0-9]{1,4}\]', p) else re.escape(p) for p in parts) + b'$', re.S)

def cyan_box(b):
    px = b.load(); xs = []; ys = []
    for y in range(0, 192):
        for x in range(0, 256, 1):
            if px[x, y] == CYAN: xs.append(x); ys.append(y)
    if not xs: return None
    return min(xs), min(ys), max(xs), max(ys)

def check_menu(b, opts, font):
    """opts = list of expected option strings (bytes or None if unknown). Returns flags, highlight box."""
    flags = []; hb = cyan_box(b)
    if hb is None: return ['menu_nohl'], None
    x0, y0, x1, y1 = hb; px = b.load()
    hw = x1 - x0 + 1
    for i, t in enumerate(opts):
        ya = y0 + PITCH * i
        n = 0; xs = []
        for y in range(ya, min(192, ya + PITCH)):
            for x in range(0, 256):
                if px[x, y] == MTXT: n += 1; xs.append(x)
        if t is None: continue
        exp = font.inkc(t); w = font.width(t)
        if n != exp: flags.append('menu_ink_o%d:%d/%d' % (i, n, exp))
        if w > hw + 1: flags.append('menu_wide_o%d:%d>%d' % (i, w, hw))
        if xs and (min(xs) < x0 - 1 or max(xs) > x1 + 1): flags.append('menu_out_o%d' % i)
        if any(c >= 0x80 for c in t): flags.append('menu_nonascii_o%d' % i)
    return flags, hb

class R2(Replayer):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        k = self.k; Rg = k.R
        self.k.m.register_exec(PRINTER, lambda a, s: (self.h_print2(a, s)))

    def h_print2(self, a, s):
        k = self.k; Rg = k.R
        if Rg.r14 == PRINT_DLG: self.ev.append(('print', k.rbytes(Rg.r1, 1200).split(b'\0')[0]))
        else: self.ev.append(('printx', Rg.r14, k.rbytes(Rg.r1, 300).split(b'\0')[0]))

    def variant_slot(self, x, text):
        for slot, t in x.texts:
            if t == text: return slot
        for slot, t in x.texts:
            if tok_re(t).match(text): return slot
        return None

    def run_job(self, blk, choices, rows, menus):
        """choices: {(blk, ins): N}. menus: list to append (blk, ins, n, chosen, flags, shot) per menu met."""
        ds, k = self.ds, self.k
        ds.load(self.base); ds.wait(1)
        self.ev.clear()
        tag = '' if not choices else '_x' + hashlib.md5(repr(sorted(choices.items())).encode()).hexdigest()[:6]
        st = k.run_event(blk, self.file)
        ds.hold(self.key, 6)
        frames = 0; last_prog = 0; cur_blk = None; cur_code = None
        cur_ins = None; cur_kind = None; cur_x = None; cur_text = None; page = 0; pending = False
        prev_hash = None; stable = 0; status = 'ok'; nbox = 0; seen_walk = 0
        pend_load = None; last_walk = 0; print_frame = 0; print_hash = None
        walked = collections.defaultdict(set); met = set(); printx = []; trace = []
        while True:
            step = 2 if pending else 12
            for _ in range(step - 1): ds.e.skip_next_frame(); ds.e.cycle(with_joystick=False)
            ds.e.cycle(with_joystick=False); frames += step
            for e in self.ev:
                if e[0] == 'load': pend_load = e[1]
                elif e[0] == 'exec':
                    cur_code = e[1]; cur_blk = pend_load if pend_load is not None else cur_blk
                elif e[0] == 'walk':
                    seen_walk += 1; last_prog = frames; last_walk = e[1]
                    if cur_code is not None and cur_blk is not None:
                        pos = e[1] - cur_code + 8
                        i, x = self.ins_of(cur_blk, pos)
                        if i is not None:
                            walked[cur_blk].add(i)
                            if not trace or trace[-1] != (cur_blk, i): trace.append((cur_blk, i))
                        if x is not None and x.kind in ('text', 'textref', 'choice', 'choice1'):
                            cur_ins, cur_kind, cur_x = i, x.kind, x; page = 0
                            if x.kind == 'choice1': pending = True; cur_text = b''; printx = []
                elif e[0] == 'print':
                    cur_text = e[1]; pending = True; page = 0; last_prog = frames
                    print_frame = frames; print_hash = prev_hash
                elif e[0] == 'printx':
                    printx.append(e[2])
            self.ev.clear()
            if st['done']: break
            pc = k.R.r15 & 0xFFFFFFFF
            if not (0x01FF8000 <= pc < 0x02400000 or 0x0B000000 <= pc < 0x0B004000 or 0xFFFF0000 <= pc):
                status = 'crash:pc=%08x' % pc; break
            im = ds.e.screenshot(); b = bottom(im)
            h = hashlib.md5(b.tobytes()).digest()
            stable = stable + 1 if h == prev_hash else 0
            prev_hash = h
            ic = icon_on(b)
            fresh = frames - print_frame >= 6 and (h != print_hash or frames - print_frame > 40)
            if pending and cur_kind == 'choice1' and stable >= 3:
                nbox += 1
                n = cur_x.meta['n']; mkey = (cur_blk, cur_ins)
                stat = dict(cur_x.texts)
                opts = [stat.get(j) for j in range(n)]
                pr = [t for t in printx if t][-n:]
                if len(pr) == n and all(o is None or tok_re(o).match(p) for o, p in zip(opts, pr)): opts = pr
                flags, hb = check_menu(b, opts, self.font)
                if hb is None and frames - print_frame < 200 and stable < 30:
                    nbox -= 1; continue             # menu not drawn yet
                name = 'SC%d_t%03d_b%03d_i%03d_n%03d_menu%s' % (self.file, blk, cur_blk, cur_ins, nbox, tag)
                choose = choices.get(mkey, 0) if mkey not in met else 0
                first = mkey not in met; met.add(mkey)
                if choose and hb:
                    for _ in range(choose): ds.hold('DOWN', 8); ds.wait(8)
                    ds.wait(16); hb2 = cyan_box(bottom(ds.e.screenshot()))
                    if not hb2 or hb2[1] != hb[1] + PITCH * choose: flags.append('sel_fail:%s' % (hb2,))
                    frames += choose * 18 + 16
                im.save(os.path.join(self.out, 'shots', name + '.png'))
                for j in range(n):
                    rows.append(dict(file='data/SC%d.DK4' % self.file, block=cur_blk, ins=cur_ins, slot=j, kind='choice1',
                                     page=0, trigger_block=blk, frame=frames, shot=name + '.png', flags=';'.join(flags),
                                     text=(opts[j] or b'').decode('latin-1')))
                menus.append(dict(block=cur_blk, ins=cur_ins, n=n, chosen=choose, first=first, flags=';'.join(flags),
                                  shot=name + '.png', trace_len=len(trace)))
                pending = False
                ds.hold('A', 8); frames += 10; stable = 0; last_prog = frames
                continue
            if pending and cur_kind != 'choice1' and stable >= 2 and fresh and ic:
                kind = cur_kind; slot = '0'
                flags = check_box(b, cur_text, page, self.font) if cur_text else []
                if kind == 'choice' and cur_x is not None and cur_text:
                    s = self.variant_slot(cur_x, cur_text); slot = str(s) if s is not None else '?'
                if any(f.startswith(('ink_', 'empty')) for f in flags) and frames - print_frame < 90:
                    stable = 0; continue
                nbox += 1
                name = 'SC%d_t%03d_b%03d_i%03d_n%03d' % (self.file, blk, cur_blk if cur_blk is not None else blk,
                                                        cur_ins if cur_ins is not None else -1, nbox) + tag
                im.save(os.path.join(self.out, 'shots', name + '.png'))
                rows.append(dict(file='data/SC%d.DK4' % self.file, block=cur_blk, ins=cur_ins, slot=slot, kind=kind,
                                 page=0, trigger_block=blk, frame=frames, shot=name + '.png', flags=';'.join(flags),
                                 text=(cur_text or b'').decode('latin-1').replace('\n', '\\n')))
                pending = False
                ds.hold('A', 8); frames += 10; stable = 0; last_prog = frames
                continue
            idle0 = frames - last_prog          # op 0x2000 (event CG + animated icon) never gets a still screen:
            if not pending and (stable >= 4 or (idle0 > 90 and idle0 % 48 < step)):   # A after ~90 idle frames
                idle = frames - last_prog
                if idle > 500 and (idle // 48) % 3 == 1: ds.touch(128, 140, 4, 2)
                elif idle > 250 and (idle // 48) % 2 == 1: ds.hold('B', 8)
                else: ds.hold('A', 8)
                frames += 6; stable = 0
            if frames - last_prog > self.hang_frames: status = 'hang'; break
            if frames > self.max_frames: status = 'timeout'; break
        if status != 'ok':
            ds.e.screenshot().save(os.path.join(self.out, 'shots', 'SC%d_t%03d_END_%s_%d%s.png' % (self.file, blk, status.split(':')[0], nbox, tag)))
        last = ''
        if status != 'ok' and last_walk and cur_code:
            i, x = self.ins_of(cur_blk if cur_blk is not None else blk, last_walk - cur_code + 8)
            last = '%s:%s:%s' % (cur_blk, i, x.raw[:2][::-1].hex() if x is not None else '?')
        return dict(block=blk, status=status, frames=frames, boxes=nbox, walks=seen_walk, last=last,
                    walked={str(b_): sorted(v) for b_, v in walked.items()})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', type=int, required=True); ap.add_argument('--base', required=True)
    ap.add_argument('--blocks', default='all'); ap.add_argument('--out', required=True)
    ap.add_argument('--max-frames', type=int, default=6000); ap.add_argument('--hang-frames', type=int, default=720)
    ap.add_argument('--rom', default=None); ap.add_argument('--time-limit', type=float, default=0)
    ap.add_argument('--no-branches', action='store_true'); ap.add_argument('--skip72', default='')
    a = ap.parse_args()
    r = R2(a.file, a.base, a.out, 'A', a.max_frames, a.hang_frames, a.rom)
    blocks = range(len(r.blocks)) if a.blocks == 'all' else R0.parse_range(a.blocks, len(r.blocks))
    # only blocks with text
    def has_text(b_):
        r.ins_of(b_, -1)
        return any(v[1].kind in ('text', 'choice', 'choice1') for v in r.parsed.get(b_, {}).values())
    blocks = [b_ for b_ in blocks if has_text(b_)]
    if a.skip72:   # op-0x2000 blocks already covered by the battles agent (first choice); rerun only if they have menus
        s72 = {int(x['block']) for x in csv.DictReader(open(a.skip72)) if int(x['file']) == a.file}
        has_menu = lambda b_: any(v[1].kind == 'choice1' for v in r.parsed.get(b_, {}).values())
        blocks = [b_ for b_ in blocks if b_ not in s72 or has_menu(b_)]
    RF = ['job', 'file', 'block', 'ins', 'slot', 'kind', 'page', 'trigger_block', 'frame', 'shot', 'flags', 'text']
    rows_path = os.path.join(a.out, 'rows.csv'); wpath = os.path.join(a.out, 'walks.jsonl'); mpath = os.path.join(a.out, 'menus.jsonl')
    done = {}; jobs_seen = set()
    if os.path.exists(wpath):
        for l in open(wpath):
            j = json.loads(l); done[j['job']] = j
    newr = not os.path.exists(rows_path)
    fr = open(rows_path, 'a', newline=''); wr = csv.DictWriter(fr, RF)
    if newr: wr.writeheader()
    fw = open(wpath, 'a'); fm = open(mpath, 'a')
    t0 = time.time()
    def jid(trig, ch): return '%d|%s' % (trig, ','.join('%d.%d=%d' % (b_, i, n) for (b_, i), n in sorted(ch.items())))
    taken = set()          # (blk, ins, N) queued or done
    queue = collections.deque((b_, {}) for b_ in blocks)
    # replay done jobs' menus to rebuild the queue state
    menus_by_job = collections.defaultdict(list)
    if os.path.exists(mpath):
        for l in open(mpath):
            m = json.loads(l); menus_by_job[m['job']].append(m)
    def spawn(trig, ch, menus):
        if a.no_branches: return
        for m in menus:
            key = (m['block'], m['ins'])
            if not m['first']: continue
            if key in ch: continue
            for N in range(1, m['n']):
                if (key[0], key[1], N) in taken: continue
                taken.add((key[0], key[1], N))
                c2 = dict(ch); c2[key] = N; queue.append((trig, c2))
    for j in done.values():
        for (b_, i), n in [((int(x.split('=')[0].split('.')[0]), int(x.split('=')[0].split('.')[1])), int(x.split('=')[1]))
                           for x in j['job'].split('|')[1].split(',') if x]:
            taken.add((b_, i, n))
    while queue:
        if a.time_limit and time.time() - t0 > a.time_limit: print('time limit reached', flush=True); break
        trig, ch = queue.popleft(); J = jid(trig, ch)
        if J in jobs_seen: continue
        jobs_seen.add(J)
        if J in done:
            spawn(trig, ch, menus_by_job[J]); continue
        t = time.time(); rows = []; menus = []
        res = r.run_job(trig, ch, rows, menus)
        res['secs'] = round(time.time() - t, 1); res['job'] = J
        for x in rows: x['job'] = J; wr.writerow(x)
        for m in menus: m['job'] = J; fm.write(json.dumps(m) + '\n')
        fw.write(json.dumps(res) + '\n'); fr.flush(); fw.flush(); fm.flush()
        print(J, res['status'], res['boxes'], res['secs'], res['last'], flush=True)
        spawn(trig, ch, menus)
    print('ALL DONE' if not queue else 'STOPPED', flush=True)

if __name__ == '__main__':
    main()
