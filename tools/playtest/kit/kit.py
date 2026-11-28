"""kit.py - RAM / warp / event helpers for DK4 Rota Nova (v0.2 EN) playtesting.

    import sys; sys.path[:0] = ['tools/playtest', 'tools/playtest/kit']   # run from the repo root
    from dsh import DS
    import kit
    ds = DS(kit.ROM, 'shots'); ds.load('some.dst'); ds.wait(2)
    k = kit.Kit(ds)
    k.gold(); k.set_gold(999999)
    k.location()                 # dict: port_id, port, at_sea, x, y, hero
    k.warp_near('Ceuta')         # at sea only: teleports the fleet onto the port; the "stop at X?" prompt appears
    k.enter_port('Ceuta')        # at sea only: warp_near + answer Yes -> you are in the port
    k.supply()                   # water/food/durability/crew of every player ship to safe values
    k.date(); k.set_date(month=3, day=1)
    k.story(); k.set_done(event_id, True/False)
    k.run_event(file=0, block=44)   # see README: arms a one-shot hook; the event runs at the next dispatch

All addresses are static (BSS) and were verified on v0.2 (and v0.1) savestates of all four heroes.
Run Python with -I and SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy.
"""
import struct, os

ROM = os.environ.get('DK4_ROM', 'work/out/DK4_RotaNova_English_v0.3.2.nds')   # set DK4_ROM to your build
ROM_JP = os.environ.get('DK4_ROM_JP', '')

# ---- addresses (main RAM) ----
GAME = 0x02279668            # global game object
HERO = GAME + 0x48           # u32 hero index: 0 Rafael (SC0/EV0), 1 Hodram (SC1), 2 Ril (SC2), 3 Maria (SC3)
EV_GATE = GAME + 0x54        # u32 must be 1 for the script runner to run
FLEETS = 0x022CFD70          # fleet records, stride 0x84; player fleet index == hero index
FLEET_STRIDE = 0x84          #   +0x08 u32 fleet idx, +0x0C..+0x30 5x(vt, ship_ref 0x1500+i / 0x159B=none)
                             #   +0x34 u32 x, +0x38 u32 y (world units), +0x3C u8 current/last port id (1-based)
SEA_POS = (0x022D1ED4, 0x022D20F8)   # sea-scene copies of the player position, fine units = x*128 (x,y pairs)
COMPANIES = 0x022D8E68       # company records, stride 0x4C, 20 of them
COMP_STRIDE = 0x4C           #   +0x04 name ptr, +0x08 u8 leader char (0-3 = the heroes), +0x0B u8 home port, +0x0C u32 gold
SHIPS = 0x022D9E94           # ship records, stride 0x8C; ship_ref 0x1500+i -> record i
SHIP_STRIDE = 0x8C           #   +0x08 name (ASCII), +0x1B u8 ship type, +0x3E u16 water, +0x40 u16 food,
                             #   +0x42 u16 durability, +0x44 u16 crew
SHIPTYPES = 0x0211C7A8       # ship type table, stride 0x38: +0 name ptr, +6 u16 max durability
PORTS = 0x02122560           # port table, stride 0x74, 114 ports, id = index (London = 0, Bristol 1, Lisbon 11)
PORT_STRIDE = 0x74           #   +0 name ptr, +4/+8 u32 x,y (approach point), +0x0C/+0x10 u32 x,y (berth = fleet pos in port)
N_PORTS = 114
DATE = 0x022CFD34            # derived calendar copy: +4 year offset, +8 month-1, +0xC day-1, +0x10 half-hour (0-47),
                             #   +0x14 elapsed half-hours; recomputed by 0x020CB240 from CLOCK on every tick
CLOCK = 0x022CFD5C           # MASTER clock: u32 half-hours since game start (48/day, 365-day years, Jan 1 = 0)
EVOBJ = 0x02276F88           # event manager; the hero's EVn.DK4 is loaded at EVOBJ+0x34 = 0x02276FBC
EVDATA = 0x02276FBC
SCNAMES = 0x02134580         # table of 4 pointers to "\\DATA\\SCn.DK4"

# code addresses (arm9, same in v0.1 and v0.2)
A_DISPATCH = 0x02021D0C      # event dispatch(result*, evobj, params*, msg*); params[0] = kind
A_CHECK = 0x02021EAC         # trigger checker (called by dispatch); r0 = evobj
A_PREP = 0x02021934          # event prep (called before the runner)
A_RUNNER = 0x02023E04        # runner(evobj, event_id, entry*, cond)
A_RUN_TYPE = 0x02023EC4      # in runner: r1 = u16 table value (0x2000|block) -> we override here
A_OPENSC = 0x02024170        # in block loader: bl FS_Open(r0=file, r1=path) -> we override r1 for other heroes' SC files
A_LOADBLK = 0x02024134       # block loader(obj, block)
A_EXEC = 0x02023FFC          # script executor
A_WALK = 0x0202A510          # instruction walker; [r1+4] = current instruction address
TRAMP = 0x01FF9F00           # free ITCM (zeros) used for a 64-byte trampoline

SEAFLAG = 0x0217034C          # u8 1 at sea, 0 in port/town (same value in 15 port and sea states, all heroes)

MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


class Kit:
    def __init__(self, ds):
        self.ds = ds; self.m = ds.mem; self.U = ds.mem.unsigned; self.R = ds.mem.register_arm9
        self._ev = None

    # ---------- raw memory ----------
    def r8(self, a): return self.U.read_byte(a)
    def r16(self, a): return self.U.read_short(a)
    def r32(self, a): return self.U.read_long(a)
    def w8(self, a, v): self.m.write_byte(a, v & 0xff)
    def w16(self, a, v): self.m.write_short(a, v & 0xffff)
    def w32(self, a, v): self.m.write_long(a, v & 0xffffffff)
    def rbytes(self, a, n): return bytes(self.U[a:a + n])
    def cstr(self, a, n=64):
        b = self.rbytes(a, n); return b.split(b'\0')[0].decode('latin-1')

    # ---------- who / where ----------
    def hero(self): return self.r32(HERO)
    def fleet(self, idx=None): return FLEETS + FLEET_STRIDE * (self.hero() if idx is None else idx)
    def company(self):
        h = self.hero()
        for i in range(20):
            b = COMPANIES + COMP_STRIDE * i
            if self.r8(b + 8) == h: return b
        raise RuntimeError('player company not found')
    def company_name(self): return self.cstr(self.r32(self.company() + 4))

    def port_name(self, pid):
        if not 0 <= pid < N_PORTS: return '?'
        return self.cstr(self.r32(PORTS + PORT_STRIDE * pid), 24)
    def ports(self):
        return {self.port_name(i): i for i in range(N_PORTS)}
    def port_id(self, name_or_id):
        if isinstance(name_or_id, int): return name_or_id
        p = self.ports()
        for k, v in p.items():
            if k.lower() == name_or_id.lower(): return v
        for k, v in p.items():
            if k.lower().startswith(name_or_id.lower()): return v
        raise KeyError(name_or_id)
    def port_xy(self, pid, berth=True):
        b = PORTS + PORT_STRIDE * pid + (0x0C if berth else 0x04)
        return self.r32(b), self.r32(b + 4)

    def location(self):
        f = self.fleet(); pid = self.r8(f + 0x3C); x, y = self.r32(f + 0x34), self.r32(f + 0x38)
        at_sea = self.r8(SEAFLAG) == 1
        return dict(hero=self.hero(), port_id=pid, port=self.port_name(pid), at_sea=at_sea, x=x, y=y)

    # ---------- money ----------
    def gold(self): return self.r32(self.company() + 0x0C)
    def set_gold(self, v): self.w32(self.company() + 0x0C, v)

    # ---------- ships / supplies ----------
    def ships(self):
        f = self.fleet(); out = []
        for i in range(5):
            ref = self.r32(f + 0x10 + 8 * i)       # 0x1500+i in port, i at sea, 0x159B = empty slot
            if ref != 0x159B and (ref < 0x90 or 0x1500 <= ref < 0x1590):
                out.append(SHIPS + SHIP_STRIDE * (ref & 0xFF))
        return out
    def ship_info(self):
        res = []
        for s in self.ships():
            t = self.r8(s + 0x1B)
            res.append(dict(addr=hex(s), name=self.cstr(s + 8, 20), type=t,
                            water=self.r16(s + 0x3E), food=self.r16(s + 0x40),
                            dur=self.r16(s + 0x42), dur_max=self.r16(SHIPTYPES + 0x38 * t + 6),
                            crew=self.r16(s + 0x44)))
        return res
    def supply(self, water=150, food=150, crew=None):
        """Refill every player ship: water/food (u16), durability to the type max, crew (if given, else >= 20)."""
        for s in self.ships():
            t = self.r8(s + 0x1B)
            self.w16(s + 0x3E, water); self.w16(s + 0x40, food)
            self.w16(s + 0x42, self.r16(SHIPTYPES + 0x38 * t + 6))
            c = self.r16(s + 0x44)
            self.w16(s + 0x44, crew if crew is not None else max(c, 20))

    # ---------- warp ----------
    def _setpos(self, x, y):
        f = self.fleet()
        self.w32(f + 0x34, x); self.w32(f + 0x38, y)
        for a in SEA_POS:
            self.w32(a, x * 128 + 64); self.w32(a + 4, y * 128 + 64)
    def warp_xy(self, x, y): self._setpos(x, y)
    def warp_near(self, port, berth=False):
        """At sea: move the fleet onto the port's approach point. The game then asks 'stop at <port>?'."""
        pid = self.port_id(port); x, y = self.port_xy(pid, berth)
        self._setpos(x, y); return pid
    def enter_port(self, port, max_presses=8):
        """At sea: warp onto the port and press A until the fleet is in port (dismisses 'Discovered X.' too).
        Stops as soon as location() says in port, so it never presses A inside the town menu."""
        pid = self.warp_near(port)
        self.ds.wait(60)
        for _ in range(max_presses):
            if not self.location()['at_sea']: break
            self._setpos(*self.port_xy(pid, False))
            self.ds.press('A', 90)
        self.ds.wait(120)
        return self.location()

    # ---------- date ----------
    def date(self):
        return dict(year_off=self.r32(DATE + 4), month=self.r32(DATE + 8) + 1, day=self.r32(DATE + 0xC) + 1,
                    halfhour=self.r32(DATE + 0x10), clock=self.r32(CLOCK))
    def set_date(self, month, day, halfhour=None, year_off=None):
        """Set the master clock (CLOCK) and the derived copy. year_off = years after the start year (default: keep)."""
        d = self.date(); hh = d['halfhour'] if halfhour is None else halfhour
        y = (self.r32(CLOCK) // (365 * 48)) if year_off is None else year_off
        el = y * 365 * 48 + (sum(MONTH_DAYS[:month - 1]) + day - 1) * 48 + hh
        self.w32(CLOCK, el)
        self.w32(DATE + 4, y); self.w32(DATE + 8, month - 1); self.w32(DATE + 0xC, day - 1)
        self.w32(DATE + 0x10, hh); self.w32(DATE + 0x14, el)
        return el

    # ---------- story / event trigger tables (EVn.DK4 at EVDATA) ----------
    def ev_header(self):
        h = self.rbytes(EVDATA, 0x60)
        counts = struct.unpack_from('<9H', h, 0x0A)
        offs = struct.unpack_from('<14I', h, 0x28)
        return counts, offs
    def ev_entries(self):
        """Yield dicts for every trigger entry: kind, addr, id_true, id_false, done, raw words."""
        counts, offs = self.ev_header(); out = []
        for kind in range(9):
            p = EVDATA + 0x60 + offs[kind]
            for i in range(counts[kind]):
                w0 = self.r32(p); w1 = self.r32(p + 4); n = w1 & 0xFF
                if n == 0: break
                out.append(dict(kind=kind, addr=p, id_true=(w0 >> 16) & 0xFFF, id_false=w0 & 0xFFF,
                                done=bool(w0 & 0x80008000) , w0=w0, w1=w1))
                p += 4 * n
        return out
    def story(self):
        """Entries whose 'done' bits are set = events already seen on this save. block = id-1 in SC<hero>."""
        return [dict(kind=e['kind'], addr=hex(e['addr']), event_id=e['id_true'], block=e['id_true'] - 1,
                     port=self.port_name((e['w1'] >> 8) & 0xFF) if (e['w1'] >> 8) & 0xFF < N_PORTS else 'any')
                for e in self.ev_entries() if e['done']]
    def pending_story(self, kinds=(5, 7)):
        """Not-yet-done trigger entries of the given kinds (5 = town/arrival, 7 = port arrival) with their port
        (byte 1 of w1, 0xFF/0x6F = any port; per deep_hodram). Conditions beyond the port are not decoded."""
        return [dict(kind=e['kind'], event_id=e['id_true'], block=e['id_true'] - 1,
                     port=self.port_name((e['w1'] >> 8) & 0xFF) if (e['w1'] >> 8) & 0xFF < N_PORTS else 'any')
                for e in self.ev_entries() if not e['done'] and e['kind'] in kinds]
    def set_done(self, event_id, done=True):
        """Mark every trigger entry with this event id as done (bits 15,30,31 set, as the game does) or not done."""
        n = 0
        for e in self.ev_entries():
            if e['id_true'] == event_id:
                w = e['w0'] | 0xC0008000 if done else e['w0'] & ~0xC0008000
                self.w32(e['addr'], w); n += 1
        return n

    # ---------- event trigger ----------
    def _tramp_code(self):
        """ARM code at TRAMP: prep(evobj,0); evobj[0x2450]=1; runner(evobj, 1, fake_entry, 1); return to dispatch."""
        # Entered from the checker's first instruction, whose push {r4-fp,lr} has ALREADY executed when the exec
        # hook redirects (DeSmuME runs the hooked instruction), so we end with the checker's own pop {r4-fp,pc}.
        # nop; mov r4,r0; mov r1,#0; ldr ip,=PREP; blx ip; add r0,r4,#0x2000; mov r1,#1; str r1,[r0,#0x450]
        # mov r0,r4; mov r1,#1; ldr r2,=TRAMP+0x80; mov r3,#1; ldr ip,=RUNNER; blx ip; pop {r4-fp,pc}; .word ...
        code = bytes.fromhex('0000a0e10040a0e10010a0e328c09fe53cff2fe1020a84e20110a0e3501480e5'
                             '0400a0e10110a0e310209fe50130a0e30cc09fe53cff2fe1f08fbde8')
        return code + struct.pack('<III', A_PREP, TRAMP + 0x80, A_RUNNER)
    TRAMP_POP = TRAMP + 56             # 'pop {r4, pc}' = runner returned

    def run_event(self, block, file=None, on_start=None):
        """Arm a one-shot hook: at the next event dispatch (enter/leave a building or port, etc.) the game runs
        SC<file> block <block> instead of its own trigger check. file defaults to the current hero's SC file.
        Returns a state dict; state['started'] / state['done'] flip when the runner starts / returns."""
        st = dict(started=False, done=False, block=block, file=self.hero() if file is None else file)
        code = self._tramp_code()
        for i, b in enumerate(code): self.w8(TRAMP + i, b)
        for i in range(0x40): self.w8(TRAMP + 0x80 + i, 0)        # fake trigger entry (all zero)
        m, R = self.m, self.R
        ret = {}
        def h_check(a, s):
            if st['started']: return
            st['started'] = True; ret['lr'] = R.r14
            if self.r32(EV_GATE) != 1: self.w32(EV_GATE, 1)
            R.r15 = TRAMP + 8; m.set_next_instruction(TRAMP)
            m.register_exec(A_CHECK, None)
            if on_start: on_start(st)
        def h_type(a, s):
            if st['started'] and not st.get('typed'):
                st['typed'] = True; R.r1 = 0x2000 | (block & 0xFFF)
                m.register_exec(A_RUN_TYPE, None)
        def h_open(a, s):
            if st['started'] and not st.get('opened'):
                st['opened'] = True
                if st['file'] != self.hero(): R.r1 = self.r32(SCNAMES + 4 * st['file'])
                m.register_exec(A_OPENSC, None)
        def h_ret(a, s):
            if st['started'] and not st['done']:
                st['done'] = True; m.register_exec(self.TRAMP_POP, None)
        m.register_exec(A_CHECK, h_check); m.register_exec(A_RUN_TYPE, h_type)
        m.register_exec(A_OPENSC, h_open); m.register_exec(self.TRAMP_POP, h_ret)
        return st
