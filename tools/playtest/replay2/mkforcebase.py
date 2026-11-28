"""mkforcebase.py ROM OUTDIR: make the base savestate force.py needs, from a cold boot (no other states needed).

  python3 -I mkforcebase.py "DK4_RotaNova_English_v0.3.2.nds" st

Cold boot -> title -> new game with Rafael -> A through the opening until the fleet is at sea -> refill supplies,
warp onto Ceuta's approach point and wait for the "stop at Ceuta?" prompt -> OUTDIR/raf_prompt_ceuta.dst.
Pressing A on that prompt dispatches an event, which is where force.py / kit.run_event swap in their block.
Takes a few minutes in DeSmuME. Savestates only work with builds whose arm9 matches the one they were made on.
"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); PLAY = os.path.dirname(HERE)
sys.path[:0] = [PLAY, os.path.join(PLAY, 'kit')]
from dsh import DS
import kit

rom, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
ds = DS(rom, out); k = kit.Kit(ds)
ds.wait(900)
for _ in range(6): ds.press('START', 60); ds.press('A', 90)      # title -> new game -> Rafael -> start
sea = 0; lastxy = None
for i in range(600):
    ds.press('A', 30)
    if i % 10 == 9:
        L = k.location(); xy = (L['x'], L['y'])
        if L['at_sea'] and xy != lastxy and k.r32(kit.EVOBJ + 0x246c) == 0: sea += 1
        else: sea = 0
        lastxy = xy
        if sea >= 2: break
else:
    ds.shot('mkforcebase_fail')
    sys.exit('never reached the sea; see %s/mkforcebase_fail.png' % out)
if k.hero() != 0: sys.exit('hero is %d, expected Rafael (0)' % k.hero())
k.supply(); k.warp_near('Ceuta'); ds.wait(150)
p = os.path.join(out, 'raf_prompt_ceuta.dst'); ds.save(p); ds.shot('raf_prompt_ceuta')
print('saved', p, k.location())
