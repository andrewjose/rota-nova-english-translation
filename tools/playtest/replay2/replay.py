"""replay.py - run SC event blocks in the real game (v0.2) and check every text box.

  python3 -I replay.py --file 0 --base st/raf_prompt_ceuta.dst --blocks 0-342 --out replay/SC0 [--key A]

For each block: load the base savestate, arm kit.run_event(block, file), press --key (the base state must be one
where that key causes an event dispatch: e.g. the "stop at <port>?" prompt at sea), then auto-advance:
A on every completed box (first choice on menus), screenshot each box when complete (A icon shown + stable),
run checks, and stop when the runner returns, on a hang (no script/screen progress) or a crash.

Writes <out>/rows.csv (one row per captured box), <out>/shots/*.png, <out>/blocks.csv (per-block status).
"""
import sys, os, csv, struct, time, argparse, hashlib
_H = os.path.dirname(os.path.abspath(__file__)); _P = os.path.dirname(_H)
sys.path[:0] = [_P, os.path.join(_P, 'kit'), os.path.dirname(_P)]
from dsh import DS
import kit
from scfmt import parse_block
import ndspy.rom

# ---- dialogue box geometry (bottom screen, y relative to bottom screen) ----
TX0, TY0, TW, LH = 16, 104, 228, 16       # text surface origin, width, line height (4 lines)
INK = (0, 8, 0)
ICON = (222, 168, 242, 186)               # 'A' wait icon
PRINT_DLG = 0x02054928                    # lr of the dialogue printer call
PRINTER = 0x020D5404

def load_sc(file, romp=None):
    rom = ndspy.rom.NintendoDSRom.fromFile(romp or kit.ROM)
    raw = rom.getFileByName('data/SC%d.DK4' % file)
    n = struct.unpack_from('<I', raw, 4)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), raw, 8)
    blocks = [raw[offs[i]:offs[i + 1]] for i in range(n)]
    return blocks

class Font:
    def __init__(self, k):
        self.g = k.rbytes(0x02125A60, 0x464)
        base = 0x01FF9B40      # VWF width table for 0x20..0x7F (ITCM, VWF1 block + 0x20)
        self.w = k.rbytes(base, 96)
        self.ink = {}
        for c in range(0x21, 0x7F):
            self.ink[c] = sum(bin(b).count('1') for b in self.g[(c - 0x21) * 11:(c - 0x21) * 11 + 11])
        self.ink[0x20] = 0
    def blank(self, c): return 0x21 <= c < 0x7F and self.ink[c] == 0
    def width(self, s): return sum(self.w[c - 0x20] if 0x20 <= c < 0x80 else 6 for c in s)
    def inkc(self, s): return sum(self.ink.get(c, 0) for c in s)

def bottom(im): return im.crop((0, 192, 256, 384))

def icon_on(b):
    n = 0
    for x in range(ICON[0], ICON[2], 2):
        for y in range(ICON[1], ICON[3], 2):
            if b.getpixel((x, y)) in ((64, 64, 64), (208, 208, 208)): n += 1
    return n >= 20

def line_ink(b, i):
    y0 = TY0 + LH * i; n = 0; xmax = -1
    px = b.load()
    for y in range(y0, y0 + LH):
        for x in range(0, 256):
            if px[x, y] == INK: n += 1; xmax = max(xmax, x)
    return n, xmax

def check_box(b, text, page, font):
    """Return list of flag strings for a dialogue box screenshot vs the expected (expanded) text."""
    flags = []
    raw = text
    nonascii = [c for c in raw if c >= 0x80 or (c < 0x20 and c not in (0x0A,))]
    if nonascii: flags.append('nonascii:' + ' '.join('%02X' % c for c in nonascii[:8]))
    lines = raw.split(b'\n')
    for c in raw:
        if font.blank(c): flags.append('blankglyph:%r' % chr(c))
    wide = [l for l in lines if font.width(l) > TW]
    if wide: flags.append('overwide:%dpx' % max(font.width(l) for l in wide))
    pl = lines[page * 4:page * 4 + 4]
    px = b.load()
    # text outside the interior: ink in the box region but outside the 4-line text rect (icon excluded)
    out = 0
    for y in range(96, 192):
        for x in range(0, 256):
            if px[x, y] == INK:
                inside = TX0 - 2 <= x < TX0 + TW and TY0 <= y < TY0 + 4 * LH
                inicon = ICON[0] <= x < ICON[2] and ICON[1] <= y < ICON[3]
                if not inside and not inicon: out += 1
    if out: flags.append('outside:%dpx' % out)
    tot = 0
    for i in range(4):
        n, xmax = line_ink(b, i); tot += n
        exp = font.inkc(pl[i]) if i < len(pl) else 0
        if n != exp:
            flags.append('ink_l%d:%d/%d' % (i + 1, n, exp))
        if xmax >= TX0 + TW - 1: flags.append('edge_l%d' % (i + 1))
    if tot == 0 and any(font.inkc(l) for l in pl): flags.append('empty')
    return flags

class Replayer:
    def __init__(self, file, base, outdir, key='A', max_frames=7200, hang_frames=1800, rom=None):
        self.file, self.base, self.out, self.key = file, base, outdir, key
        self.max_frames, self.hang_frames = max_frames, hang_frames
        os.makedirs(outdir + '/shots', exist_ok=True)
        self.rom = rom or kit.ROM
        self.ds = DS(self.rom, outdir + '/shots'); self.ds.load(base); self.ds.wait(2)
        self.k = kit.Kit(self.ds); self.font = Font(self.k)
        self.blocks = load_sc(file, self.rom)
        self.parsed = {}
        m = self.k.m; R = self.k.R; k = self.k
        self.ev = []           # events from hooks: ('walk', ptr) ('print', bytes) ('load', blk) ('exec', codestart)
        def h_walk(a, s): self.ev.append(('walk', k.r32(R.r1 + 4)))
        def h_print(a, s):
            if R.r14 == PRINT_DLG: self.ev.append(('print', k.rbytes(R.r1, 1200).split(b'\0')[0]))
        def h_load(a, s): self.ev.append(('load', R.r1))
        def h_exec(a, s): self.ev.append(('exec', k.r32(R.r1 + 4)))
        m.register_exec(kit.A_WALK, h_walk); m.register_exec(PRINTER, h_print)
        m.register_exec(kit.A_LOADBLK, h_load); m.register_exec(kit.A_EXEC, h_exec)

    def ins_of(self, blk, pos):
        if blk not in self.parsed:
            try: self.parsed[blk] = {x.pos: (i, x) for i, x in enumerate(parse_block(self.blocks[blk])[1])}
            except Exception: self.parsed[blk] = {}
        return self.parsed[blk].get(pos, (None, None))

    def run_block(self, blk, rows):
        ds, k = self.ds, self.k
        ds.load(self.base); ds.wait(1)
        self.ev.clear()
        st = k.run_event(blk, self.file)
        ds.hold(self.key, 6)
        frames = 0; last_prog = 0; cur_blk = None; cur_code = None
        cur_ins = None; cur_kind = None; cur_text = None; page = 0; pending = False
        prev_hash = None; stable = 0; status = 'ok'; nbox = 0; seen_walk = 0
        pend_load = None; last_walk = 0; print_frame = 0; print_hash = None
        while True:
            step = 2 if pending else 12
            for _ in range(step - 1): ds.e.skip_next_frame(); ds.e.cycle(with_joystick=False)
            ds.e.cycle(with_joystick=False); frames += step
            # consume hook events
            for e in self.ev:
                if e[0] == 'load': pend_load = e[1]
                elif e[0] == 'exec':
                    cur_code = e[1]; cur_blk = pend_load if pend_load is not None else cur_blk
                elif e[0] == 'walk':
                    seen_walk += 1; last_prog = frames; last_walk = e[1]
                    if cur_code is not None and cur_blk is not None:
                        pos = e[1] - cur_code + 8
                        i, x = self.ins_of(cur_blk, pos)
                        if x is not None and x.kind in ('text', 'textref', 'choice', 'choice1'):
                            if pending and cur_text is not None:
                                pass   # previous box never captured (instant skip); keep going
                            cur_ins, cur_kind = i, x.kind; page = 0
                            if x.kind in ('choice', 'choice1'): pending = True; cur_text = b''
                elif e[0] == 'print':
                    cur_text = e[1]; pending = True; page = 0; last_prog = frames
                    print_frame = frames; print_hash = prev_hash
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
            if pending and stable >= 2 and fresh and (ic or cur_kind in ('choice', 'choice1')):
                flags = check_box(b, cur_text, page, self.font) if cur_kind in ('text', 'textref') and cur_text else []
                if any(f.startswith(('ink_', 'empty')) for f in flags) and frames - print_frame < 90:
                    stable = 0; continue        # old box still on screen (new text not drawn yet): wait, re-check
                nbox += 1
                name = 'SC%d_t%03d_b%03d_i%03d_n%03d' % (self.file, blk, cur_blk if cur_blk is not None else blk,
                                                        cur_ins if cur_ins is not None else -1, nbox)
                im.save(os.path.join(self.out, 'shots', name + '.png'))
                rows.append(dict(file='data/SC%d.DK4' % self.file, block=cur_blk, ins=cur_ins,
                                 slot='0' if cur_kind in ('text', 'textref') else 'all', kind=cur_kind, page=0,
                                 trigger_block=blk, frame=frames, shot=name + '.png', flags=';'.join(flags),
                                 text=(cur_text or b'').decode('latin-1').replace('\n', '\\n')))
                pending = False      # texts > 4 lines: the game prints the rest as a new string (new 'print')
                ds.hold('A', 8); frames += 10; stable = 0; last_prog = frames
                continue
            if not pending and stable >= 4:
                idle = frames - last_prog                       # generic advance (messages, waits); escalate
                if idle > 500 and (idle // 48) % 3 == 1: ds.touch(128, 140, 4, 2)
                elif idle > 250 and (idle // 48) % 2 == 1: ds.hold('B', 8)
                else: ds.hold('A', 8)
                frames += 6; stable = 0
            if frames - last_prog > self.hang_frames:
                status = 'hang'; break
            if frames > self.max_frames:
                status = 'timeout'; break
        if status != 'ok':
            ds.e.screenshot().save(os.path.join(self.out, 'shots', 'SC%d_t%03d_END_%s.png' % (self.file, blk, status.split(':')[0])))
        last = ''
        if status != 'ok' and last_walk and cur_code:
            i, x = self.ins_of(cur_blk if cur_blk is not None else blk, last_walk - cur_code + 8)
            last = '%s:%s' % (i, x.raw[:4].hex() if x is not None else '?')
        return dict(block=blk, status=status, frames=frames, boxes=nbox, walks=seen_walk,
                    started=st['started'], done=st['done'], last=last)

def parse_range(s, n):
    out = []
    for part in s.split(','):
        if '-' in part: a, b = part.split('-'); out += range(int(a), min(int(b), n - 1) + 1)
        elif part: out.append(int(part))
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', type=int, required=True); ap.add_argument('--base', required=True)
    ap.add_argument('--blocks', default='all'); ap.add_argument('--out', required=True)
    ap.add_argument('--key', default='A'); ap.add_argument('--max-frames', type=int, default=6000)
    ap.add_argument('--hang-frames', type=int, default=720); ap.add_argument('--rom', default=None)
    ap.add_argument('--time-limit', type=float, default=0, help='stop after N seconds (coverage run)')
    a = ap.parse_args()
    r = Replayer(a.file, a.base, a.out, a.key, a.max_frames, a.hang_frames, a.rom)
    blocks = range(len(r.blocks)) if a.blocks == 'all' else parse_range(a.blocks, len(r.blocks))
    rows_path = os.path.join(a.out, 'rows.csv'); blk_path = os.path.join(a.out, 'blocks.csv')
    done = set()
    if os.path.exists(blk_path):
        done = {int(x['block']) for x in csv.DictReader(open(blk_path))}
    RF = ['file', 'block', 'ins', 'slot', 'kind', 'page', 'trigger_block', 'frame', 'shot', 'flags', 'text']
    BF = ['block', 'status', 'frames', 'boxes', 'walks', 'started', 'done', 'secs', 'last']
    newr = not os.path.exists(rows_path); newb = not os.path.exists(blk_path)
    fr = open(rows_path, 'a', newline=''); fb = open(blk_path, 'a', newline='')
    wr = csv.DictWriter(fr, RF); wb = csv.DictWriter(fb, BF, extrasaction='ignore')
    if newr: wr.writeheader()
    if newb: wb.writeheader()
    t0 = time.time()
    for blk in blocks:
        if a.time_limit and time.time() - t0 > a.time_limit: print('time limit reached', flush=True); break
        if blk in done: continue
        t = time.time(); rows = []
        res = r.run_block(blk, rows)
        res['secs'] = round(time.time() - t, 1)
        for x in rows: wr.writerow(x)
        wb.writerow(res); fr.flush(); fb.flush()
        print(res, flush=True)
