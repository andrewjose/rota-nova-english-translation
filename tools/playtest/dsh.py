"""dsh.py - headless DeSmuME helper for DK4 Rota Nova playtesting.

    from dsh import DS
    ds = DS('DK4_RotaNova_English.nds')   # boots
    ds.wait(120)                 # run N frames (60 = 1 s)
    ds.press('START')            # tap a button (A B X Y L R START SELECT UP DOWN LEFT RIGHT)
    ds.hold('RIGHT', 30)         # hold for N frames
    ds.touch(128, 96)            # tap bottom screen at (x, y), 0..255 x 0..191
    ds.shot('name')              # saves <outdir>/name.png (both screens stacked, 256x384); returns path
    ds.save('slot.dst'); ds.load('slot.dst')   # savestates
    ds.mem.unsigned.read_long(0x02000000)       # RAM access (py-desmume memory API)
Run with:  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 -I yourscript.py
"""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy'); os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
from desmume.emulator import DeSmuME
from desmume.controls import keymask, Keys

KEY = {n: getattr(Keys, 'KEY_' + n) for n in
       ('A', 'B', 'X', 'Y', 'L', 'R', 'START', 'SELECT', 'UP', 'DOWN', 'LEFT', 'RIGHT')}

class DS:
    def __init__(self, rom, outdir='.', boot_frames=0):
        self.e = DeSmuME(); self.e.open(rom); self.out = outdir; os.makedirs(outdir, exist_ok=True)
        self.mem = self.e.memory
        if boot_frames: self.wait(boot_frames)
    def wait(self, frames=1):
        for _ in range(frames): self.e.cycle(with_joystick=False)
    def hold(self, key, frames=6):
        m = keymask(KEY[key]); self.e.input.keypad_add_key(m); self.wait(frames)
        self.e.input.keypad_rm_key(m); self.wait(2)
    def press(self, key, after=20):
        self.hold(key, 6); self.wait(after)
    def touch(self, x, y, frames=6, after=20):
        self.e.input.touch_set_pos(x, y); self.wait(frames); self.e.input.touch_release(); self.wait(after)
    def shot(self, name):
        p = os.path.join(self.out, name + '.png'); self.e.screenshot().save(p); return p
    def save(self, p): self.e.savestate.save_file(p)
    def load(self, p): self.e.savestate.load_file(p)
