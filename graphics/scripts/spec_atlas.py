# (area x0,y0,x1,y1 inclusive — the button interior that may be rewritten), english, text index (None=0xF)
MARKER = [
 ((6,4,57,19),'System',None), ((6,28,57,43),'Crew',None), ((6,52,57,67),'Deck',None),
 ((6,76,57,91),'Info',None), ((6,100,57,115),'Chart',None), ((6,124,57,139),'Items',None),
 ((67,2,108,13),'Redo',None), ((67,18,108,29),'OK',None), ((67,34,108,45),'Cancel',None),
 ((67,50,108,61),'Accounts',None), ((67,66,108,77),'Delegate',None), ((67,82,108,93),'Port Call',None),
 ((67,98,108,109),'Attack',None), ((67,114,108,125),'Patrol',None), ((67,130,108,141),'Orders',None),
 ((113,1,143,13),'Sale',None), ((113,17,143,29),'Local',None), ((113,33,143,45),'Cargo',None),
 ((113,49,143,57),'Sell',None), ((113,61,143,69),'Buy',None),
 ((184,1,247,14),'Storage',None), ((172,65,215,78),'Handouts',None), ((172,81,215,94),'Spoils',None),
 ((236,99,250,110),'\u2642',None), ((242,115,254,126),'\u2640',None),
]
FRAME = [
 ((3,115,37,133),'Equip',None), ((3,135,37,151),'Advice',None),
 ((44,163,84,173),'Crew',None), ((92,163,136,173),'Flagship',None), ((140,163,180,173),'Minimum',None),
 ((44,179,84,189),'Average',None), ((92,179,136,189),'Equalize',None),
 ((140,195,180,205),'Done',None),
 ((3,195,37,205),'Yes',None), ((43,195,77,205),'No',None),
 ((3,211,37,221),'Remove',None), ((43,211,77,221),'Use',None),
 ((128,17,160,30),'Arrives',None),
]
# dim gray labels (index 9, AA index 6) on black; drawn with a small crisp font, uppercase
FRAME_DIM = [
 ((192,1,221,13),'TYPE'), ((184,17,221,29),'RATE%'),
 ((208,32,255,38),'CARGO'), ((208,39,235,47),'SHIP'), ((236,39,255,47),'END'),
 ((184,48,207,55),'RANK'), ((208,48,255,55),'CANCEL'),
]
