# file -> list of (approx rect at 1x (x0,y0,x1,y1), english[, fixed-width options])
# A 3rd element = the game draws a value right after this plate, so it must keep its ORIGINAL width
# (v0.1 widened these and covered the value, e.g. "Wate150"): label_fixed() tries fits=(font,size,tracking) in order.
def FIT(pad, *fits): return {'pad': pad, 'fits': list(fits)}
PANELS = {
 '_pxl/shipinfo.pxl': [
   ((6,42,26,61),'Wtr',FIT(1,('libb',8,0))), ((68,42,104,61),'Food'), ((132,42,168,61),'Crew'),
   ((6,62,66,81),'Supplies'), ((132,62,168,81),'Cargo'),
   ((6,82,66,101),'Fore-aft Sail',FIT(2,('libb',9,-0.25))), ((132,82,192,101),'Square Sail'),
   ((6,102,66,121),'Marines'), ((132,102,192,121),'Gun Decks'),
   ((6,122,42,140),'Guns'), ((6,145,52,162),'Durability',FIT(2,('libb',9,-0.75)))],
 '_pxl/dividecrewinfo.pxl': [
   ((6,17,90,36),'Fleet Crew'), ((132,17,216,36),'Unassigned'), ((6,39,90,58),'Days at Sea'),
   ((6,107,66,126),'Marines'), ((84,107,120,126),'Guns'),
   ((6,129,66,148),'Fore-aft Sail',FIT(2,('libb',9,-0.25))), ((132,129,192,148),'Square Sail')],
 '_pxl/towninfo.pxl': [
   ((6,18,50,37),'Type'), ((134,18,178,37),'Growth'), ((6,38,50,57),'Status'), ((134,38,178,57),'Defense',FIT(2,('libb',9,0))),
   ((0,59,126,77),'Share'), ((128,59,255,77),'Specialties')],
 '_pxl/personinfo.pxl': [
   ((6,102,50,121),'Body'), ((6,122,50,141),'Mind'), ((6,142,50,161),'Level'), ((6,162,50,181),'HP')],
 '_pxl/forceinfo.pxl': [
   ((82,74,126,93),'Level'), ((6,102,50,121),'Funds'), ((6,122,50,141),'Power'),
   ((6,142,50,161),'Base'), ((6,162,50,181),'Amity')],
 '_pxl/chihofleetinfo.pxl': [
   ((82,74,126,93),'Level'), ((6,98,50,117),'Income'), ((6,118,50,137),'Expense',FIT(2,('libb',9,-0.25))),
   ((6,138,50,157),'Invest'), ((6,158,50,177),'Mission')],
 '_pxl/fleetinfo.pxl': [((82,74,126,93),'Level')],
 '_pxl/saveloadinfo.pxl': [((94,38,138,57),'Level'), ((94,62,138,81),'Power')],
 '_pxl/goldsearoutediscovery.pxl': [((6,14,50,33),'Goods'), ((6,50,50,69),'Profit'), ((6,78,50,97),'Reward')],
 '_pxl/goldsearoutelog.pxl': [((0,0,166,16),'Trade Goods'), ((168,0,211,16),'Profit'), ((212,0,255,16),'Reward')],
 '_pxl/goldsearoutelog2.pxl': [((0,0,166,16),'Trade Goods'), ((168,0,255,16),'Total Reward')],
 '_pxl/mysterymap/mys_hunt_d.pxl': [((0,0,255,16),'Treasure')],
}
