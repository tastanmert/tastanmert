#!/usr/bin/env python3
"""Pixel-art street. Draws one 424 x 306 scene, slices it into 8 linked tiles
and 2 full-width road strips, writes light and dark SVGs plus the profile README.md.
Standard library only. Run: python3 build.py"""
import math, os
HERE = os.path.dirname(os.path.abspath(__file__))
TW, TH, S1, S2 = 106, 132, 26, 16      # tile w/h, strip heights, in art pixels
W, H = TW * 4, TH * 2 + S1 + S2
ROW2 = TH + S1
CUT = 124                              # upper tiles stop here; the strip below needs headroom for the rider
B = 122                                # shop base line inside a tile

# ---------- colour: "#hex" is dimmed at night, L("#hex") glows, (day, night) is explicit
def rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]
def hx(c): return '#%02x%02x%02x' % tuple(max(0, min(255, round(v))) for v in c)
def mix(a, b, t): return hx([x + (y - x) * t for x, y in zip(rgb(a), rgb(b))])
def night(h):
    r, g, b = rgb(h)
    return mix(hx((r * .60, g * .64, b * .78)), '#202638', .22)
def L(h): return (h, h)
def pair(c): return c if isinstance(c, tuple) else (c, night(c))
def dk(c, t=.25): return mix(c, '#1a2036', t)
def lt(c, t=.25): return mix(c, '#fff6e0', t)

GLASS = ('#7ea6b8', '#f4d98a')         # lit window at night
GLASS2 = ('#94b9c6', '#efd19a')
DIM = ('#6c93a6', '#27334f')           # unlit window
INK = ('#26303a', '#141a2b')
CREAM = L('#f6ecd2')

base = {}                              # (x, y) -> (day, night)
anim = {}                              # part name -> [(css class, extra svg attrs, pixels)]
class Pen:
    def __init__(s, ox, oy, px=None): s.ox, s.oy, s.px = ox, oy, base if px is None else px
    def R(s, x, y, w, h, c):
        c = pair(c)
        for j in range(y, y + h):
            for i in range(x, x + w): s.px[(s.ox + i, s.oy + j)] = c
    def rows(s, x, y, rows, pal):
        for j, r in enumerate(rows):
            for i, ch in enumerate(r):
                if ch in pal: s.R(x + i, y + j, 1, 1, pal[ch])
    def box(s, x, y, w, h, c, edge):   # filled, 1px edge, clipped corners
        s.R(x + 1, y, w - 2, h, edge); s.R(x, y + 1, w, h - 2, edge); s.R(x + 1, y + 1, w - 2, h - 2, c)
    def cap(s, x, y, w, h, c):         # capsule
        for j in range(h):
            d = min(j, h - 1 - j); ins = max(0, h // 4 - d) if h > 6 else (1 if d == 0 else 0)
            s.R(x + ins, y + j, w - 2 * ins, 1, c)
    def disc(s, cx, cy, r, c):
        for j in range(-r, r + 1):
            k = int(math.sqrt((r + .35) ** 2 - j * j)); s.R(cx - k, cy + j, 2 * k + 1, 1, c)
    def text(s, cx, y, t, c, shadow=None):
        w = twidth(t); x = cx - w // 2
        for dx, col in ([(1, shadow)] if shadow else []) + [(0, c)]:
            xx = x
            for ch in t:
                g = FONT[ch]; s.rows(xx + dx, y + dx, g, {'#': col}); xx += len(g[0]) + 1
    def bricks(s, x, y, w, h, c):
        for j in range(0, h, 4):
            for i in range((j // 4 % 2) * 5, w - 3, 10):
                if (i * 7 + j * 13) % 5 < 2: s.R(x + i, y + j + 1, 3, 1, c)
    def window(s, x, y, w, h, g=GLASS, f=INK, bar=True):
        s.R(x, y, w, h, f); s.R(x + 1, y + 1, w - 2, h - 2, g)
        s.R(x + 1, y + 1, w - 2, 1, (lt(g[0]), lt(g[1], .35)))
        if bar and w >= 7: s.R(x + w // 2, y + 1, 1, h - 2, f)
        s.R(x - 1, y + h, w + 2, 1, '#cbb88d')
    def door(s, x, y, w, c, knob='r', glass=GLASS):
        h = B - y
        s.R(x - 1, y - 1, w + 2, h + 1, INK); s.R(x, y, w, h, c)
        s.R(x + 2, y + 2, w - 4, h // 2, glass); s.R(x + 2, y + 2, w - 4, 1, (lt(glass[0]), lt(glass[1])))
        s.R(x + (w - 2 if knob == 'r' else 1), y + h // 2 + 4, 1, 2, L('#ebc66d'))
        s.R(x - 2, B - 1, w + 4, 1, '#a7a1a1')
        s.R(x - 1, B, w + 2, 2, ('#d9ceb4', '#a08c66'))      # light falling on the pavement
    def lamp(s, x):
        P = ('#39514a', '#39475c')
        s.R(x + 2, 84, 2, 38, P); s.R(x + 1, 116, 4, 6, P); s.R(x, 121, 6, 1, P); s.R(x + 1, 96, 4, 1, P)
        s.R(x, 74, 6, 8, INK); s.R(x + 1, 75, 4, 6, ('#e8e2c8', '#f4d98a')); s.R(x + 2, 76, 2, 4, ('#f6efd8', '#fff2c4'))
        s.R(x + 1, 82, 4, 2, P); s.R(x - 1, 73, 8, 1, P); s.R(x + 1, 72, 4, 1, P)
        s.R(x - 2, 123, 10, 1, ('#d0c5ad', '#a08c66')); s.R(x - 4, 124, 14, 2, ('#d0c5ad', '#857659'))
    def tree(s, cx, y, r, trunk=True):
        g = '#71977b'
        if trunk: s.R(cx - 1, y, 3, B - y, '#785d4e')
        s.disc(cx, y, r, dk(g, .25)); s.disc(cx - 1, y - 1, r - 2, g); s.disc(cx - 2, y - 3, max(1, r - 6), '#8ead87')
        for i in range(-r + 3, r - 2, 5): s.R(cx + i, y + (i * 3) % 7 - 2, 2, 1, dk(g, .4)); s.R(cx + i + 2, y - (i * 5) % 8 + 1, 2, 1, lt('#8ead87'))
    def pot(s, x, c='#be8068'):
        s.R(x, B - 5, 7, 1, lt(c)); s.R(x + 1, B - 4, 5, 4, c); s.R(x + 5, B - 4, 1, 4, dk(c))
        s.R(x + 1, B - 10, 2, 5, '#71977b'); s.R(x + 3, B - 12, 2, 7, '#8ead87'); s.R(x + 5, B - 9, 2, 3, '#71977b'); s.R(x, B - 8, 1, 2, '#8ead87')

def v(top, mid, n, bot): return [top] + [mid] * n + [bot]
FONT = {
 'U': ['##...##'] * 9 + ['.#####.'],
 'B': ['######.'] + ['##...##'] * 3 + ['######.'] + ['##...##'] * 4 + ['######.'],
 'S': ['.######'] + ['##.....'] * 3 + ['.#####.'] + ['.....##'] * 4 + ['######.'],
 'A': ['.#####.'] + ['##...##'] * 4 + ['#######'] + ['##...##'] * 4,
 'W': ['##..##..##'] * 8 + ['.########.', '..##..##..'],
 'P': ['######.'] + ['##...##'] * 4 + ['######.'] + ['##.....'] * 4,
 'D': ['######.'] + ['##...##'] * 8 + ['######.'],
 'M': ['##.....##', '###...###', '####.####', '#########', '##.###.##', '##..#..##'] + ['##.....##'] * 4,
 'C': ['.######'] + ['##.....'] * 8 + ['.######'],
 'R': ['######.'] + ['##...##'] * 4 + ['######.', '##.##..', '##..##.', '##...##', '##...##'],
 'T': ['########'] + ['...##...'] * 9,
 'a': ['......'] * 3 + ['.####.', '....##', '....##', '.#####', '##..##', '##..##', '.#####'],
 's': ['......'] * 3 + ['.#####', '##....', '##....', '.####.', '....##', '....##', '#####.'],
 'g': ['......'] * 3 + v('.#####', '##..##', 5, '.#####') + ['....##', '....##', '.####.'],
 'e': ['......'] * 3 + ['.####.', '##..##', '##..##', '######', '##....', '##....', '.#####'],
 'r': ['.....'] * 3 + ['##.##', '#####', '###..'] + ['##...'] * 4,
 't': ['.....', '.##..', '.##..', '#####'] + ['.##..'] * 5 + ['..###'],
 'o': ['......'] * 3 + v('.####.', '##..##', 5, '.####.'),
 'p': ['......'] * 3 + v('#####.', '##..##', 5, '#####.') + ['##....'] * 3,
 'v': ['......'] * 3 + ['##..##'] * 5 + ['.####.', '..##..'],
 'w': ['........'] * 3 + ['##.##.##'] * 5 + ['########', '.##..##.'],
 'k': ['##....'] * 3 + ['##..##', '##.##.', '####..', '####..', '##.##.', '##..##', '##..##'],
 'n': ['......'] * 3 + ['#####.'] + ['##..##'] * 6,
 'y': ['......'] * 3 + ['##..##'] * 6 + ['.#####', '....##', '....##', '.####.'],
 'b': ['##....'] * 3 + v('#####.', '##..##', 5, '#####.'),
 'd': ['....##'] * 3 + v('.#####', '##..##', 5, '.#####'),
 'i': ['##', '##', '..'] + ['##'] * 7, 'l': ['##'] * 10,
 'c': ['......'] * 3 + v('.#####', '##....', 5, '.#####'),
 'u': ['......'] * 3 + ['##..##'] * 6 + ['.#####'],
 'z': ['......'] * 3 + ['######', '....##', '...##.', '..##..', '.##...', '##....', '######'],
 'h': ['##....'] * 3 + ['#####.'] + ['##..##'] * 6,
}
def twidth(t): return sum(len(FONT[c][0]) + 1 for c in t) - 1

# ---------- backdrop, drawn once across the whole width so every seam lines up
G = Pen(0, 0)
SKY = [(0, '#8db9cd', '#1b2138'), (18, '#9cc4d2', '#202741'), (38, '#aed0d8', '#26304d'), (60, '#c3dcdb', '#2c3a5c'), (82, '#d9e5d8', '#33466b')]
for i, (y, d, n) in enumerate(SKY):
    G.R(0, y, W, TH - y, (d, n))
    if i:                              # one dithered row between bands
        for x in range(0, W, 2): G.R(x, y - 1, 1, 1, (d, n)); 
        for x in range(1, W, 4): G.R(x, y - 3, 1, 1, (d, n))
for k in range(60):                    # stars, night only
    x, y = (k * 97 + 13) % W, (k * 41 + 5) % 62
    d = base[(x, y)][0]; G.R(x, y, 1, 1, (d, ['#d8cfb5', '#7197ad', '#a9c6d4'][k % 3]))
for x in range(W):                     # far hills
    h = 88 + round(5 * math.sin(x / 31) + 3 * math.sin(x / 13 + 1)); G.R(x, h, 1, TH - h, ('#a9c5bd', '#25304e'))
sky_b = [(0, 13, 84), (13, 9, 72), (24, 14, 90), (98, 11, 66), (109, 13, 80), (190, 16, 78), (206, 9, 60), (216, 13, 74), (300, 12, 66), (312, 15, 82), (404, 9, 62), (413, 11, 76), (130, 18, 86), (160, 12, 78)]
for x, w, y in sky_b:                  # far houses
    G.R(x, y, w, TH - y, ('#8fafb4', '#192239')); G.R(x, y, w, 1, ('#a5c0c2', '#2a3657'))
    for j in range(y + 4, B, 8):
        for i in range(x + 2, x + w - 2, 5):
            if (i * 3 + j * 5) % 7 < 3: G.R(i, j, 2, 3, ('#b9d0ce', '#b39268'))
def pavement(y):
    G.R(0, y, W, 10, ('#d0c5ad', '#4a5066')); G.R(0, y, W, 1, ('#b8b09b', '#363c52'))
    G.R(0, y + 5, W, 1, ('#bfb49c', '#414760'))
    for x in range(0, W, 20): G.R(x + 5, y + 1, 1, 4, ('#bfb49c', '#414760')); G.R(x + 15, y + 6, 1, 2, ('#bfb49c', '#414760'))
    G.R(0, y + 8, W, 1, ('#e6dcc3', '#69708a')); G.R(0, y + 9, W, 1, ('#9a907c', '#2f3448'))
pavement(B)
def road(y, h):
    G.R(0, y, W, h, ('#77828a', '#292d3f')); G.R(0, y, W, 1, ('#5f6a73', '#1f2333'))
    for k in range(120):
        x, j = (k * 53 + 7) % (W - 3), (k * 29) % (h - 2) + 1; G.R(x, y + j, 2, 1, ('#828d94', '#32374b'))
    for x in range(4, W, 24): G.R(x, y + h // 2, 12, 1, ('#d8cfb5', '#7d8493'))
road(TH, 19)
G.R(0, TH + 19, W, 2, ('#e3d6bb', '#79809a')); G.R(0, TH + 21, W, 2, ('#c9b999', '#565d78')); G.R(0, TH + 23, W, 1, ('#8f8069', '#1f2436'))
G.R(0, TH + 24, W, 2, ('#b8a68a', '#333a54'))
for x in range(0, W, 16): G.R(x + 9, TH + 19, 1, 4, ('#b3a386', '#454c66'))
G.R(0, ROW2, W, TH, ('#b8a68a', '#333a54'))         # retaining wall under the upper street
for j in range(0, B, 7):
    G.R(0, ROW2 + j + 6, W, 1, ('#a99779', '#2c3249'))
    for x in range((j // 7 % 2) * 9, W, 18): G.R(x, ROW2 + j, 1, 6, ('#a99779', '#2c3249'))
    for x in range(0, W, 18):
        if (x * 5 + j * 11) % 13 < 3: G.R(x + (j // 7 % 2) * 9 + 1, ROW2 + j, 17, 6, ('#c2b195', '#3a425e')) if x < W - 27 else None
for x, n in [(0, 26), (4, 40), (9, 18), (101, 30), (106, 46), (110, 22), (208, 34), (213, 20), (309, 24), (316, 48), (321, 30), (416, 44), (421, 26)]:
    for j in range(0, n, 3):           # ivy hanging from the parapet
        c = [('#71977b', '#3c5a55'), ('#8ead87', '#4d6f64'), ('#5d8169', '#324c4c')][(x + j) % 3]
        G.R(x + (j // 3 % 2), ROW2 + j, 3 if x < W - 4 else 2, 3, c)
pavement(ROW2 + B)
road(ROW2 + TH, S2); G.R(0, H - 3, W, 1, ('#e6dcc3', '#69708a')); G.R(0, H - 2, W, 2, ('#bfb49c', '#414760'))

def part(name, cls, ox, oy, attrs=''):  # a moving layer that lives in one file
    px = {}; anim.setdefault(name, []).append((cls, attrs, px)); return Pen(ox, oy, px)
def cloud(p, x, y):
    c, n = '#e6eee6', '#2b3655'
    p.R(x + 5, y, 9, 2, (c, n)); p.R(x + 2, y + 2, 17, 2, (c, n)); p.R(x, y + 4, 24, 2, (c, n)); p.R(x + 3, y + 6, 15, 1, ('#cfdfdd', '#253050'))

# ---------- marks sampled from the shipped logos (Dec 24, 2026)
STOP_MARK = ['................................', '................................', '.........##################.....', '.......#####################....', '......######################....', '......######################....', '.....######################.....', '.....######.....................', '....######......................', '....#####.......................', '....#####......##...............', '....######...######.............', '.....#####.#########............', '.....#########wwww###...........', '......#######wwwwww####.........', '......#######wwwwww######.......', '.......######wwwwww#######......', '.........####wwwwww#######......', '...........###wwww#########.....', '............#########.#####.....', '.............######...######....', '...............##......#####....', '.......................#####....', '......................######....', '.....................######.....', '.....######################.....', '....######################......', '....######################......', '....#####################.......', '.....##################.........', '................................', '................................']
PIC_MARK = ['.############.....', '###############...', '################..', '###.........#####.', '###...........###.', '###............###', '###............###', '###............###', '###............###', '###............###', '###...........###.', '###.........#####.', '###..###########..', '###..##########...', '###...#######.....', '###............##.', '###............##.', '###............##.', '###....##########.', '.#.....##########.']
MAC_MARK = ['....................w.............', '........rrrrr.......wwwwwww.......', '......rrrrrrrrr.....wwwwwwwwww....', '.....rrrrrrrrrrrr....wwwwwwwwww...', '....rrrrrrrrrrrrdr.wwwwwwwwwwwww..', '...rrrrrrrrrrrrddrwwwwwwwwwwwwwww.', '...rrrrrrrrrrrrdddwwwwwwwwwwwwwww.', '..rrrrrrrrrrrrdddwwwwwwwwwwwwwwww.', '..rrrrrrrrrrrddddwwwwwwwwwwwwwwwww', '..rrrrrrrrdddddddwwwwwwwwwwwwwwwww', '..rrrrdddddd..dddwwww..wwwwwwwwwww', '..rrrddddddd..dddwwww..wwwwwwwwwww', '..rrrddddddddddddwwwwwwwwwwwwwwww.', '.rrrrddddddddddddwwwwwwwwwwwwwwww.', '.rrrrddddddddddddwwwwwwwwwwwwwwww.', 'rrrrdddddddddddd..wwwwwwwwwwwww...', '.rrrddddddddddd.....wwwwwwwwwww...', '..ddddddddddd.........wwwwwww.....', '.........ddd...........wwww.......', '.........dd.............ww........', '.........d..............w.........']
REZ_MARK = ['........pppp.', '....pppppppp.', '.ww.ppppppppp', 'www.ppppppppp', 'www.ppppppppp', 'www.ppppppppp', 'www.pppppp...', 'wwww.........', 'wwwwww.......', 'wwwwww.......', 'wwwwww.......', 'wwwwww.......', 'wwwwww.......', 'wwwwww.......', '.wwww........']

# ---------- 1 UsageBar: a meter house whose window columns are usage bars
def usagebar(p, n):
    C, CY = ('#3f434d', '#30364a'), L('#4fc3df')
    CYl, TR = L('#8ee0ef'), ('#5a5f6b', '#4a5064')
    p.tree(5, 104, 9); p.tree(102, 100, 8)
    p.R(12, 50, 82, 72, C); p.R(18, 46, 70, 4, C); p.R(18, 45, 70, 1, ('#737c91', '#5b6480'))
    p.R(10, 49, 86, 2, ('#5c6270', '#49506a')); p.R(12, 51, 3, 71, ('#505562', '#3b425a')); p.R(91, 51, 3, 71, ('#31343d', '#232839'))
    for x in (28, 38, 66, 76): p.R(x, 41, 2, 5, ('#5c6270', '#49506a'))
    p.box(18, 10, 70, 32, ('#24262c', '#1a1d28'), ('#5c6270', '#69708a'))
    p.cap(25, 15, 56, 12, TR); p.cap(25, 15, 38, 12, CY); p.R(57, 15, 6, 12, CY); p.R(28, 16, 34, 2, CYl)
    p.cap(25, 31, 56, 6, TR); p.cap(25, 31, 20, 6, CY); p.R(40, 31, 5, 6, CY); p.R(27, 32, 17, 1, CYl)
    a = part(n, 'fill', p.ox, p.oy); a.R(45, 31, 7, 6, CY); a.R(45, 32, 6, 1, CYl)
    for i, lv in enumerate((4, 2, 3, 1, 4)):
        x = 20 + i * 14; p.R(x, 54, 10, 22, ('#1d1f26', '#12151f'))
        for k in range(4): p.R(x + 1, 71 - k * 5, 8, 4, CY if k < lv else ('#4a4e5a', '#262c3f'))
        for k in range(lv): p.R(x + 1, 71 - k * 5, 8, 1, CYl)
    b = part(n, 'blink', p.ox, p.oy); b.R(49, 56, 8, 4, CY); b.R(49, 56, 8, 1, CYl)
    p.R(10, 79, 86, 19, ('#1b1d23', '#10131c')); p.R(10, 98, 86, 1, CY); p.R(10, 78, 86, 1, ('#737c91', '#5b6480'))
    p.text(53, 82, 'UsageBar', L('#f4f7f8'))
    p.window(19, 102, 40, 15, GLASS, ('#1b1d23', '#10131c'), False)
    for i, w in enumerate((8, 4, 10)):
        p.R(22 + i * 12, 106, 11, 7, ('#2c313b', '#2c313b')); p.R(23 + i * 12, 108, 9, 1, L('#5a5f6b')); p.R(23 + i * 12, 108, w - 1, 1, CY); p.R(23 + i * 12, 110, 9, 1, L('#5a5f6b')); p.R(23 + i * 12, 110, 11 - w, 1, CY)
        p.R(26 + i * 12, 113, 3, 3, ('#2c313b', '#5d4d3c'))
    p.door(68, 102, 8, ('#5c6270', '#49506a')); p.door(77, 102, 8, ('#5c6270', '#49506a'), 'l')

# ---------- 2 Stopover: a little railway halt, the S sign on the ridge, luggage lockers by the door
def stopover(p, n):
    Y, D = '#f2c230', ('#1e2b2b', '#18222a')
    YL = ('#f2c230', '#f0c13a')
    p.tree(12, 62, 13); p.tree(94, 70, 12)
    for j in range(13): p.R(24 - j * 3 // 2, 49 + j, 58 + j * 3, 1, ('#4c6b62', '#2f4a50') if j % 4 else ('#3b564f', '#263d45'))
    p.R(24, 48, 58, 1, '#8ead87'); p.R(72, 40, 6, 12, '#ad7d5d'); p.R(71, 39, 8, 2, '#d29978')
    p.R(43, 45, 2, 4, D); p.R(61, 45, 2, 4, D)
    p.box(35, 10, 36, 36, YL, D); p.R(36, 11, 34, 1, L('#ffe08a'))
    p.rows(37, 12, STOP_MARK, {'#': L('#13231f'), 'w': L('#ffffff')})
    p.R(14, 80, 78, 42, ('#ead9b4', '#8f7d69')); p.R(14, 80, 78, 3, '#a99779'); p.R(14, 112, 78, 10, '#39514a'); p.R(14, 111, 78, 1, '#8ead87')
    p.R(2, 62, 102, 18, YL); p.R(2, 62, 102, 1, L('#ffe08a')); p.R(2, 79, 102, 2, ('#c4951c', '#a87f1e'))
    for x in range(2, 104, 6): p.R(x + 1, 81, 4, 2, ('#c4951c', '#a87f1e')); p.R(x + 2, 83, 2, 1, ('#c4951c', '#a87f1e'))
    p.text(53, 65, 'Stopover', ('#1e2b2b', '#1e2b2b'))
    for x in (7, 96): p.R(x, 81, 3, 41, ('#39514a', '#2d4247')); p.R(x - 1, 119, 5, 3, ('#39514a', '#2d4247')); p.R(x - 2, 84, 7, 1, ('#39514a', '#2d4247'))
    p.window(20, 90, 24, 18, GLASS, '#39514a'); p.R(21, 98, 22, 1, '#39514a')
    p.door(52, 91, 12, '#4c6b62')
    LK, LE = ('#4c6b62', '#35565a'), ('#8ead87', '#5b807a')          # lockers: left here, picked up later
    p.R(70, 91, 22, 31, INK)
    for r in range(4):
        for c in range(3):
            x, y = 71 + c * 7, 92 + r * 7; o = (r, c) == (1, 1); yl = (r, c) in ((0, 2), (2, 0), (3, 1))
            p.R(x, y, 6, 6, ('#1e2b2b', '#f4d98a') if o else YL if yl else LK)
            if o: p.R(x + 1, y + 1, 4, 5, L('#fdf8e8')); p.R(x + 2, y + 2, 2, 1, L('#77828a')); p.R(x + 2, y + 4, 2, 1, L('#77828a'))
            else: p.R(x, y, 6, 1, L('#ffe08a') if yl else LE); p.R(x + 4, y + 3, 1, 1, D if yl else L('#ebc66d'))
    p.R(18, 114, 28, 2, '#ad7d5d'); p.R(18, 117, 28, 1, '#97735e'); p.R(20, 118, 2, 4, D); p.R(42, 118, 2, 4, D)
    p.R(34, 108, 9, 6, '#be8068'); p.R(34, 110, 9, 1, '#e6bc85'); p.R(37, 107, 3, 1, D)

# ---------- 3 Awake Anyway: the tall corner coffee shop that never closes
def awake(p, n):
    N, O = ('#34466d', '#2f3f66'), L('#e08a4e')
    OD, CR = L('#c06f38'), L('#f6ecd9')
    p.R(18, 46, 70, 76, N); p.R(18, 46, 3, 76, ('#465a85', '#40527c')); p.R(85, 46, 3, 76, ('#28375a', '#233152'))
    p.R(15, 43, 76, 4, ('#28375a', '#4a5b85')); p.R(15, 43, 76, 1, ('#5d719c', '#7384ad')); p.R(17, 47, 72, 1, ('#28375a', '#1f2a47'))
    p.bricks(22, 50, 62, 32, ('#2c3c60', '#293858'))
    for j in range(24):                # cup on the roof
        ins = j // 6; c = O if 6 <= j <= 15 else CR
        p.R(41 + ins, 19 + j, 25 - 2 * ins, 1, c); p.R(63 - ins, 19 + j, 3, 1, OD if c is O else L('#dccfb4'))
    p.R(38, 14, 31, 5, O); p.R(38, 18, 31, 1, OD); p.R(41, 9, 25, 5, O); p.R(42, 9, 23, 1, L('#f0a86c')); p.R(57, 10, 5, 2, L('#2d3a58'))
    for k, (x, y) in enumerate(((46, 5), (53, 3), (60, 6))):
        a = part(n, 'steam s%d' % k, p.ox, p.oy); c = ('#f7f7ef', '#a9b3c8'); a.R(x, y, 2, 3, c); a.R(x + 1, y - 3, 2, 3, c)
    p.text(53, 51, 'Awake', L('#fbf3df'), ('#28375a', '#1f2a47')); p.text(53, 66, 'Anyway', L('#fbf3df'), ('#28375a', '#1f2a47'))
    for x in (22, 78):
        p.window(x, 52, 6, 11, DIM); p.window(x, 68, 6, 10, GLASS if x == 78 else DIM)
    for i in range(12):                # striped awning
        c = O if i % 2 == 0 else CR; x = 17 + i * 6
        p.R(x, 82, 6, 8, c); p.R(x, 90, 6, 1, c); p.R(x + 1, 91, 4, 1, c); p.R(x, 82, 6, 1, L('#f0a86c') if i % 2 == 0 else L('#fffaf0'))
    p.R(20, 93, 66, 1, ('#28375a', '#1f2a47'))
    p.window(22, 95, 40, 17, GLASS, INK, False)
    p.R(24, 98, 14, 1, '#97735e'); [p.R(25 + i * 4, 95 + 1, 2, 2, c) for i, c in enumerate((O, CR, L('#71977b')))]
    p.R(43, 98, 7, 13, L('#785d4e')); p.R(44, 97, 5, 5, L('#e6bc85')); p.R(44, 96, 5, 2, L('#4a382f')); p.R(44, 103, 5, 8, O)   # barista
    p.R(26, 107, 12, 1, L('#8c929f')); p.R(27, 108, 10, 1, L('#5a6273')); p.R(54, 104, 4, 5, CR); p.R(54, 103, 4, 1, O)       # closed laptop, cup
    p.R(20, 110, 44, 3, '#ad7d5d'); p.R(20, 110, 44, 1, '#d5b18b'); p.R(23, 114, 38, 7, ('#28375a', '#263453'))
    p.door(70, 97, 12, O)
    p.R(3, 111, 11, 1, '#d5b18b'); p.R(8, 112, 1, 9, INK); p.R(5, 121, 7, 1, INK); p.R(6, 107, 4, 4, CR); p.R(6, 106, 4, 1, O)
    p.lamp(95)

# ---------- 4 Wobbo: a vaulted depot, open door, floating shelf on a hoist
def wobbo(p, n):
    T, TD, TL = ('#25a88f', '#1c7f72'), ('#0f5f54', '#0c4a47'), ('#5fd0b8', '#3fae9c')
    for j in range(36):
        k = int(49 * math.sqrt(max(0, 1 - ((36 - j) / 37) ** 2))) + 2
        p.R(53 - k, 32 + j, 2 * k, 1, TL); 
        if j > 2: p.R(53 - k + 3, 32 + j, 2 * k - 6, 1, T)
    p.R(3, 68, 100, 54, T); p.R(3, 68, 2, 54, TL); p.R(101, 68, 2, 54, TD)
    for x in range(11, 100, 8): p.R(x, 58, 1, 10, ('#1f9681', '#187065'))
    WHT = L('#fbfdf8'); MI = L('#b9ebdd')
    p.R(39, 44, 8, 4, MI); p.R(50, 44, 12, 4, WHT)
    p.rows(36, 35, ['....mmmmmmm...wwwwwwwww....', '..mmmmmmmmmm..wwwwwwwwwf...', '..mmttttmmmm..wwwwwwwwwff..', '..mmmmmmmmmm..wwwwwwwwwwwf.', '..mmmtttttmm..wwttttttwwww.', '...mmmmmmmmm..wwwwwwwwwwww.', '...mmtttmmmm..wwtttttttwww.', '...mmmmmmmmm..wwwwwwwwwwww.', '...mmmmmmmmm..wwttttwwwwww.'], {'m': MI, 'w': WHT, 'f': L('#c5dcd4'), 't': L('#1c8f7b')})
    p.R(35, 48, 36, 11, L('#0b3b36')); p.R(36, 59, 34, 1, L('#0b3b36'))
    for x in range(35, 71): p.R(x, 47 + (x // 4 % 2), 1, 1, L('#7fe0ca')); 
    for x in range(35, 71): p.R(x, 48 + (x // 4 % 2), 1, 1, L('#0b3b36'))
    for s, x in ((1, 30), (-1, 75)): p.R(x, 47, 1, 8, WHT); p.R(x + s, 45, 1, 2, WHT); p.R(x + s, 55, 1, 2, WHT)
    p.R(3, 66, 100, 18, TD); p.R(3, 66, 100, 1, TL); p.text(53, 70, 'Wobbo', WHT)
    p.R(8, 87, 70, 35, INK); p.R(10, 89, 66, 33, ('#5b5148', '#c99f62')); p.R(10, 89, 66, 5, ('#a7a1a1', '#8c929f'))
    for y in (90, 92): p.R(10, y, 66, 1, ('#8c929f', '#737c91'))
    cols = ['#d5b18b', '#f6ecd2', '#5fd0b8', '#be8068', '#a9c6d4', '#ebc66d']
    for r, y in enumerate((106, 119)):
        x = 13; k = r * 3
        while x < 70:
            w = 5 + (k * 5) % 5; h = 6 + (k * 3) % 4; w = min(w, 74 - x); c = cols[k % 6]
            p.R(x, y - h, w, h, L(c)); p.R(x + w - 1, y - h, 1, h, L(dk(c, .3))); p.R(x + 1, y - h + 2, w - 3, 1, L(dk(c, .45))); x += w + 1; k += 1
        p.R(10, y, 66, 2, ('#785d4e', '#6b4f3d'))
    for x in (10, 42, 74): p.R(x, 94, 2, 28, ('#785d4e', '#6b4f3d'))
    p.R(82, 88, 22, 2, INK); p.R(84, 86, 2, 6, INK)
    a = part(n, 'sway', p.ox, p.oy); a.R(94, 90, 1, 8, INK); a.R(90, 98, 9, 1, INK); a.R(89, 99, 1, 7, INK); a.R(99, 99, 1, 7, INK)
    a.R(86, 106, 17, 2, L('#e6bc85')); a.R(86, 108, 17, 1, L('#97735e')); a.R(90, 100, 6, 6, WHT); a.R(91, 102, 4, 1, L('#1c8f7b')); a.R(91, 104, 3, 1, L('#1c8f7b')); a.R(96, 102, 3, 4, MI)

# ---------- 5 PicDecide: a photo studio built like a camera
def picdecide(p, n):
    K, K2 = ('#23272f', '#12151d'), ('#383e4a', '#272d3b')
    p.R(34, 20, 38, 14, K); p.R(36, 18, 34, 2, K2); p.R(40, 23, 26, 8, DIM); p.R(40, 23, 26, 2, ('#a9c6d4', '#42658b')); p.R(48, 23, 1, 8, K); p.R(57, 23, 1, 8, K)
    p.R(80, 27, 13, 5, ('#a7a1a1', '#8c929f')); p.R(80, 27, 13, 1, ('#e1d7ba', '#c4c8d0')); p.R(83, 32, 7, 2, K2); p.R(12, 30, 14, 4, K2)
    p.R(5, 34, 96, 88, K); p.R(5, 34, 96, 5, ('#8c929f', '#69708a')); p.R(5, 34, 96, 1, ('#c5c9cf', '#9aa1b5')); p.R(5, 39, 1, 83, K2); p.R(100, 39, 1, 83, K2)
    p.disc(53, 55, 18, ('#a7a1a1', '#7d8493')); p.disc(53, 55, 16, ('#14161b', '#080a10')); p.disc(53, 55, 13, K2); p.disc(53, 55, 11, ('#35607c', '#304c79'))
    p.disc(54, 56, 8, ('#264761', '#f4d98a')); p.disc(54, 56, 4, ('#152b3e', '#e6bc85')); p.R(46, 48, 4, 3, L('#d9ecf2')); p.R(45, 51, 2, 2, L('#d9ecf2'))
    WH = L('#f6f8f4'); p.rows(12, 45, PIC_MARK, {'#': WH})
    p.R(78, 45, 16, 9, ('#d8cfb5', '#e6e2d2')); p.R(79, 46, 14, 7, ('#f4f1e4', '#fffbe9')); [p.R(81 + i * 4, 46, 1, 7, L('#d8cfb5')) for i in range(3)]
    p.R(80, 59, 4, 2, L('#d42a50')); p.R(86, 59, 7, 1, K2); p.R(86, 61, 7, 1, K2)
    p.text(53, 77, 'PicDecide', WH)
    p.R(5, 91, 96, 2, ('#8c929f', '#69708a'))
    p.R(10, 95, 60, 24, ('#0f1116', '#080a10')); p.R(11, 96, 58, 22, ('#d8cfb5', '#efd19a')); p.R(11, 96, 58, 1, L('#f6ecd2'))
    def photo(q, x, y, k):
        q.R(x, y, 16, 14, L('#fbfaf4'))
        sky, g1, g2, o = [('#7fb4cf', '#587e9f', '#71977b', '#f6ecd2'), ('#e6a07a', '#b3596a', '#39475c', '#f4d98a'), ('#a9c6d4', '#e0c9a1', '#d5b18b', '#ebc66d'), ('#304c79', '#192e35', '#253d4d', '#f3e4bd')][k]
        q.R(x + 1, y + 1, 14, 10, L(sky))
        for i in range(14): h = 2 + abs((i * 3 + k * 4) % 12 - 6) // 2; q.R(x + 1 + i, y + 11 - h, 1, h, L(g1))
        q.R(x + 1, y + 9, 14, 2, L(g2)); q.R(x + 10, y + 3, 2, 2, L(o))
    for i in range(3): photo(p, 14 + i * 18, 100, i)
    photo(part(n, 'swap', p.ox, p.oy), 32, 100, 3)
    p.door(77, 97, 15, ('#4a505c', '#39405a'))

# ---------- 6 MaCouple: two houses, one door, a table for two
def macouple(p, n):
    RD, WH = ('#cf2f54', '#a82848'), ('#f1ebe4', '#b9bccb')
    def house(x, w, top, c, roof, shade):
        cx = x + w // 2; h = 58 - top
        for j in range(h):
            k = round((j + 1) * (w / 2) / h); p.R(cx - k, top + j, 2 * k, 1, c)
            p.R(cx - k - 3, top + j, 4, 2, roof); p.R(cx + k - 1, top + j, 4, 2, roof)
        p.R(x, 58, w, B - 58, c); return cx
    p.R(18, 22, 6, 22, '#97735e'); p.R(17, 21, 8, 2, '#d29978')
    house(8, 45, 26, RD, ('#7d1b36', '#5f1a35'), 0); house(53, 45, 36, WH, ('#6c7180', '#565d78'), 0)
    p.R(8, 59, 2, 63, ('#e2597a', '#c23f60')); p.R(96, 59, 2, 63, ('#cfc8c0', '#969bb0'))
    p.bricks(12, 58, 38, 14, ('#b82748', '#93233f'))
    p.window(26, 37, 9, 10); p.window(72, 42, 7, 5, DIM)
    K = ('#26262a', '#15161d')
    p.box(29, 48, 49, 25, K, ('#4a4a52', '#565d78'))
    H1, H2 = L('#e23a5e'), L('#f4f2f0')
    p.rows(37, 50, MAC_MARK, {'r': L('#f04a6c'), 'd': L('#c4234a'), 'w': H2})
    p.R(6, 74, 94, 18, K); p.R(6, 74, 47, 1, H1); p.R(53, 74, 47, 1, H2); p.R(6, 91, 47, 1, H1); p.R(53, 91, 47, 1, H2)
    p.text(53, 77, 'MaCouple', H2)
    p.window(13, 97, 22, 18); p.window(72, 97, 20, 15)
    p.R(13, 105, 22, 1, INK)
    p.R(43, 95, 20, 27, INK); p.R(44, 96, 9, 26, ('#b82748', '#c23f60')); p.R(53, 96, 9, 26, ('#e0d9d2', '#c9cad4'))
    for x in (46, 55): p.R(x, 99, 5, 9, GLASS); p.R(x, 99, 5, 1, L('#f6ecd2'))
    p.R(51, 111, 1, 2, L('#ebc66d')); p.R(54, 111, 1, 2, L('#b39268')); p.R(43, 122, 20, 2, ('#d9ceb4', '#a08c66'))
    p.R(77, 114, 14, 2, L('#f6ecd2')); p.R(78, 116, 12, 2, L('#d8cfb5')); p.R(83, 118, 2, 6, INK); p.R(80, 124, 8, 1, INK)   # table for two
    p.R(68, 108, 2, 16, H1); p.R(68, 117, 7, 2, H1); p.R(74, 119, 1, 5, H1)
    p.R(98, 108, 2, 16, H2); p.R(93, 117, 7, 2, H2); p.R(93, 119, 1, 5, H2)
    p.R(83, 110, 2, 4, L('#fdf8e8')); p.R(79, 112, 2, 2, H1); p.R(87, 112, 2, 2, L('#a9c6d4'))
    p.R(83, 108, 2, 2, L('#f4b04a')); a = part(n, 'flick', p.ox, p.oy); a.R(83, 107, 1, 2, L('#ffe08a'))
    p.pot(2)

# ---------- 7 Rezervs: a mansard salon with a booking calendar on the front
def rezervs(p, n):
    GR, GD, GL = ('#12805d', '#116a56'), ('#0b5c43', '#0b4a42'), ('#3fa882', '#2f8a70')
    PK, WH = L('#ffb3d3'), L('#fdfdf8')
    for j in range(24):
        ins = max(0, 12 - j // 2); p.R(10 + ins, 20 + j, 86 - 2 * ins, 1, ('#3d5a52', '#2c444c') if j % 5 else ('#547067', '#3a565d'))
    p.R(21, 19, 64, 1, '#8ead87'); p.R(80, 10, 7, 14, '#ad7d5d'); p.R(79, 9, 9, 2, '#d29978')
    for x in (24, 72): p.R(x, 27, 11, 17, GL); p.R(x - 1, 26, 13, 2, WH); p.window(x + 2, 30, 7, 11, GLASS if x == 72 else DIM)
    p.R(9, 44, 88, 78, GR); p.R(7, 43, 92, 3, GL); p.R(9, 46, 2, 76, GL); p.R(95, 46, 2, 76, GD)
    p.R(47, 21, 1, 5, INK); p.R(58, 21, 1, 5, INK)
    p.box(34, 25, 38, 49, WH, ('#d8cfb5', '#8c929f')); p.R(35, 26, 36, 9, PK)        # calendar
    for x in (43, 53, 63): p.R(x, 22, 2, 7, ('#77828a', '#c4c8d0'))
    for r in range(5):
        for c in range(5):
            i = r * 5 + c; x, y = 37 + c * 7, 38 + r * 7
            if i in (0, 24): continue
            p.R(x, y, 5, 5, PK if i in (3, 9, 11, 17) else L('#12805d') if i in (6, 13, 20) else L('#dfe6df'))
    a = part(n, 'blink', p.ox, p.oy); a.R(37 + 14, 38 + 21, 5, 5, WH); a.R(52, 60, 3, 3, PK)
    p.window(17, 51, 10, 17, GLASS2); p.window(79, 51, 10, 17, DIM)
    p.R(9, 77, 88, 17, GD); p.R(9, 77, 88, 1, GL); p.text(49, 80, 'Rezervs', WH)
    p.rows(80, 78, REZ_MARK, {'w': WH, 'p': PK})
    for i in range(15):
        c = PK if i % 2 == 0 else WH; x = 8 + i * 6; p.R(x, 94, 6, 6, c); p.R(x + 1, 100, 4, 1, c)
    p.window(23, 103, 38, 15, GLASS, INK, False)
    p.R(28, 105, 8, 9, L('#cfe3ea')); p.R(29, 106, 2, 5, L('#ffffff'))               # mirror and chairs
    p.R(41, 107, 3, 6, L('#c2406f')); p.R(41, 112, 9, 2, L('#c2406f')); p.R(45, 114, 2, 3, L('#5a6273')); p.R(48, 110, 3, 1, L('#5a6273')); p.R(53, 105, 6, 9, L('#cfe3ea')); p.R(54, 106, 1, 5, L('#ffffff'))
    p.door(71, 104, 13, ('#e59abb', '#d58bb0'), 'l')
    p.R(13, 103, 6, 1, INK); p.R(12, 101, 8, 2, ('#c5c9cf', '#c4c8d0')); p.R(13, 104, 6, 13, WH); p.R(12, 117, 8, 2, ('#c5c9cf', '#c4c8d0')); p.R(15, 119, 2, 3, INK)
    q = part(n, 'pole', p.ox, p.oy, 'clip-path="url(#pole)"')
    for j in range(-8, 16):
        for i in range(6):
            k = (i + j) % 8
            if k < 3: q.R(13 + i, 104 + j, 1, 1, L('#e0588c'))
            elif 4 <= k < 6: q.R(13 + i, 104 + j, 1, 1, L('#12805d'))
    p.pot(88)

# ---------- 8 Tidyhog: a cottage under a roof of spines, the hedgehog at the door
def tidyhog(p, n):
    OR, OD = ('#f0a63c', '#c9853a'), ('#cf842a', '#9d6634')
    p.lamp(1)
    p.R(14, 70, 80, 52, OR); p.R(14, 70, 2, 52, ('#ffc469', '#e09a48')); p.R(92, 70, 2, 52, OD)
    p.bricks(18, 92, 72, 26, OD)
    p.R(74, 20, 8, 24, '#ad7d5d'); p.R(73, 18, 10, 3, '#d29978')
    cs = [('#1f4f45', '#1d4447'), ('#2f7462', '#2a5f5a'), ('#4f9a80', '#3f7d70'), ('#8fcbb0', '#6aa694'), ('#c9ead8', '#9fcbb8')]
    def spine(cx, cy, a, ln, w, c):    # tapered quill, swept to the left, pale tip
        ux, uy = math.cos(a), -math.sin(a)
        for i in range(ln * 2):
            t = i / (ln * 2); hw = w * (1 - t) / 2; k = cs[4] if t > .86 else cs[3] if t > .66 else c
            for q in range(-6, 7):
                if abs(q / 2) <= hw + .1: p.R(round(cx + ux * i / 2 - uy * q / 2 - 4 * t * t), round(cy + uy * i / 2 + ux * q / 2), 1, 1, k)
    for y in range(34, 77):
        k = int(46 * math.sqrt(max(0, 1 - ((76 - y) / 44) ** 2))); p.R(54 - k, y, 2 * k, 1, cs[0])
    for r, (rx, ry, m) in enumerate(((39, 37, 19), (33, 29, 16), (24, 20, 12), (15, 10, 8))):
        for i in range(m + 1):
            a = .2 + (math.pi - .4) * (i + (r % 2) * .5) / (m + r % 2); spine(54 + rx * math.cos(a), 75 - ry * math.sin(a), a, 13, 6, cs[1 + (i + r) % 2])
    p.R(11, 71, 87, 4, cs[0]); p.R(11, 74, 87, 1, cs[1])
    p.disc(54, 53, 9, ('#785d4e', '#5d4d4a')); p.disc(54, 53, 7, GLASS); p.R(47, 53, 15, 1, '#785d4e'); p.R(54, 46, 1, 15, '#785d4e')
    
    p.box(17, 73, 74, 18, ('#fbe9c8', '#f6e3bf'), ('#785d4e', '#5d4d4a')); p.R(18, 74, 72, 1, L('#fff7e4')); p.text(54, 76, 'Tidyhog', L('#1f4f45'))
    D = ('#2f7462', '#2a5f5a')
    p.disc(45, 107, 12, '#785d4e'); p.R(33, 107, 25, 15, '#785d4e'); p.disc(45, 107, 10, D); p.R(35, 107, 21, 15, D); p.R(45, 97, 1, 25, dk('#2f7462', .4)); p.disc(45, 105, 4, GLASS); p.R(52, 110, 2, 2, L('#ebc66d')); p.R(34, 122, 23, 2, ('#d9ceb4', '#a08c66'))
    p.window(71, 95, 15, 12)
    p.R(17, 107, 12, 15, '#7d8493'); p.R(16, 104, 14, 2, '#9aa1ab'); p.R(21, 102, 4, 2, '#77828a'); p.R(16, 106, 14, 1, INK)      # the bin
    for x in (19, 22, 25): p.R(x, 109, 1, 11, '#5d6573')
    hog = ['..G..G..G...........', '.GGGGMGGMG..........', 'GMGMGMMGMMG.........', '.GMMmMmMMmMG........', 'GGMmMmMmMmcoo.......', 'GMmMmMmMmccooc......', '.GMmMmMmccccccc.....', 'GGmMmMmcccceecccc...', 'GMmMmMmcccceeccccnn.', '.GMmMmmccccccccccnn.', 'GGmMmMmccccccckkc...', '.GMmMmmcccccccc.....', '..GGmMmcccccc.......', '...GGmmccccc........', '....dd....dd........']
    p.rows(61, 109, hog, {'G': L('#1f4f45'), 'M': L('#4f9a80'), 'm': L('#c9ead8'), 'c': L('#f7dcb6'), 'o': L('#c9705a'), 'e': L('#1a2222'), 'n': L('#1a2222'), 'k': L('#8a5a40'), 'd': L('#d9a878')})
    a = part(n, 'sweep', p.ox, p.oy); a.R(88, 100, 2, 17, L('#785d4e')); a.R(86, 117, 6, 2, L('#d42a50')); a.R(85, 119, 8, 3, L('#ebc66d')); a.R(84, 122, 10, 2, L('#ebc66d')); [a.R(x, 120, 1, 4, L('#c79a3c')) for x in (87, 90)]

ITEMS = [
 ('usagebar', 'UsageBar', 'Claude and Codex limits for every account, in your menu bar.', 'https://github.com/tastanmert/UsageBar', usagebar, 'UsageBar: a meter house with two usage bars on the roof'),
 ('stopover', 'Stopover', 'Saves a searchable snapshot before Claude Code compacts.', 'https://github.com/tastanmert/stopover', stopover, 'Stopover: a small yellow station with luggage lockers by the door'),
 ('awake-anyway', 'Awake Anyway', 'Close the lid. Your Mac stays awake anyway.', 'https://github.com/tastanmert/awake-anyway', awake, 'Awake Anyway: an all-night coffee shop with a giant paper cup on the roof'),
 ('wobbo', 'Wobbo', 'A floating shelf for your files. Drag in, switch apps, drop.', 'https://apps.apple.com/app/id6834469160', wobbo, 'Wobbo: a green depot with files on a floating shelf'),
 ('picdecide', 'PicDecide', 'Private photo cleanup. Review everything before you delete.', 'https://apps.apple.com/app/id6813392305', picdecide, 'PicDecide: a photo studio shaped like a camera'),
 ('macouple', 'MaCouple', 'Question games for two. Compare answers, keep the memories.', 'https://apps.apple.com/app/id6761612532', macouple, 'MaCouple: two joined houses with a table for two'),
 ('rezervs', 'Rezervs', 'Online booking, staff and customer records for salons.', 'https://rezervs.com', rezervs, 'Rezervs: a salon with a booking calendar on the front'),
 ('tidyhog', 'Tidyhog', 'A Mac cleaner that shows what it found, then moves it to the Trash.<br>Coming to the Mac App Store.', 'https://sweepwell.netlify.app', tidyhog, 'Tidyhog: a cottage with a spiny roof and a hedgehog sweeping the doorstep'),
]
# sky dressing that belongs to single tiles
s2 = Pen(TW, 0)
for j, (a, b) in enumerate([(4, 3), (2, 4), (1, 4), (0, 4), (0, 4), (0, 4), (0, 5), (1, 5), (1, 7), (2, 9), (4, 6)]):
    for i in range(a, a + b):
        d = base[(TW + 86 + i, 14 + j)][0]; s2.R(86 + i, 14 + j, 1, 1, (d, '#f3e4bd' if i < a + 2 else '#cbb88d'))
cloud(Pen(0, 0), 330, 12); cloud(Pen(0, 0), 112, 24); cloud(Pen(0, 0), 216, 30)
for i, it in enumerate(ITEMS): it[4](Pen(i % 4 * TW, 0 if i < 4 else ROW2), it[0])

# bicycle on the upper street
bk = part('street-upper', 'ride', 0, TH - 1)
def bike(q):
    WHL, F = ('#26303a', '#c4c8d0'), L('#e08a4e')
    for cx in (4, 19):
        for a in range(0, 360, 10): q.R(round(cx + 4 * math.cos(math.radians(a))), round(12 + 4 * math.sin(math.radians(a))), 1, 1, WHL)
        q.R(cx, 12, 1, 1, WHL)
    for x, y, w in ((4, 11, 2), (5, 10, 2), (6, 9, 2), (7, 8, 9), (8, 9, 1), (9, 10, 1), (10, 11, 2), (4, 12, 8), (12, 11, 1), (13, 10, 1), (14, 9, 1), (16, 8, 1), (17, 9, 1), (18, 10, 1), (18, 11, 1)): q.R(x, y, w, 1, F)
    q.R(15, 4, 1, 4, WHL); q.R(15, 4, 3, 1, WHL); q.R(5, 6, 5, 1, WHL)
    q.R(8, -7, 5, 2, L('#d42a50')); q.R(9, -5, 4, 4, L('#e6bc85')); q.R(7, -1, 5, 6, L('#5fd0b8')); q.R(11, 0, 3, 2, L('#5fd0b8')); q.R(13, 2, 3, 2, L('#e6bc85'))
    q.R(7, 5, 6, 2, L('#42658b')); q.R(11, 7, 2, 4, L('#42658b')); q.R(11, 11, 3, 1, INK)
bike(bk)

CSS = '''@keyframes ride{0%{transform:translateX(-30px)}55%,100%{transform:translateX(430px)}}
@keyframes steam{0%,100%{transform:translateY(1px);opacity:.35}50%{transform:translateY(-1px);opacity:.85}}
@keyframes blink{0%,60%,100%{opacity:1}65%,95%{opacity:0}}
@keyframes fill{0%,20%{transform:translateX(-7px)}60%,100%{transform:none}}
@keyframes sway{0%,100%{transform:translateX(-1px)}50%{transform:translateX(1px)}}
@keyframes swap{0%,50%{opacity:1}51%,100%{opacity:0}}
@keyframes flick{0%,100%{transform:none}50%{transform:translate(1px,0)}}
@keyframes sweep{0%,100%{transform:none}50%{transform:translateX(3px)}}
@keyframes pole{to{transform:translateY(8px)}}
.ride{transform:translateX(196px);animation:ride 34s steps(840,end) -8s infinite}
.steam{opacity:.7;animation:steam 3s steps(6,end) infinite}.s1{animation-delay:-1s}.s2{animation-delay:-2s}
.blink{animation:blink 7s steps(1) infinite}.fill{animation:fill 9s steps(7,end) infinite alternate}
.sway{animation:sway 4s steps(2,end) infinite}.swap{animation:swap 10s steps(1) infinite}
.flick{animation:flick 1.6s steps(2,end) infinite}.sweep{animation:sweep 2.4s steps(3,end) infinite}
.pole>path{animation:pole 4s steps(8,end) infinite}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}'''
def css_for(cl):
    used = {c for k in cl for c in k.split()}; out = []
    for ln in CSS.split('\n'):
        for rule in ([ln] if ln.startswith('@') else [r + '}' for r in ln.split('}') if r]):
            if rule.startswith('@media'): out.append(rule)
            elif rule.startswith('@'):
                if rule.split('{')[0].split()[1] in used: out.append(rule)
            elif rule[1:].split('{')[0].split('>')[0] in used: out.append(rule)
    return ''.join(out)
def paths(px, t, ox, oy):
    by = {}
    for (x, y), c in px.items(): by.setdefault(c[t], set()).add((x - ox, y - oy))
    out = []
    for c, s in sorted(by.items()):
        d = ''; left = set(s)
        for x, y in sorted(s, key=lambda q: (q[1], q[0])):
            if (x, y) not in left: continue
            w = 1
            while (x + w, y) in left: w += 1
            h = 1
            while all((x + i, y + h) in left for i in range(w)): h += 1
            left -= {(x + i, y + j) for i in range(w) for j in range(h)}
            d += f'M{x} {y}h{w}v{h}h-{w}z'
        out.append(f'<path fill="{c}" d="{d}"/>')
    return ''.join(out)
def emit(name, x0, y0, w, h, title):
    for t, th in enumerate(('light', 'dark')):
        cut = {k: c for k, c in base.items() if x0 <= k[0] < x0 + w and y0 <= k[1] < y0 + h}
        layers = anim.get(name, [])
        g = ''.join(f'<g class="{c}" {a}>' .replace(' >', '>') + paths(px, t, x0, y0) + '</g>' for c, a, px in layers)
        defs = '<clipPath id="pole"><path d="M13 104h6v13h-6z"/></clipPath>' if 'url(#pole)' in g else ''
        style = f'<style>{css_for([c for c, _, _ in layers])}</style>' if layers else ''
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*2}" height="{h*2}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" shape-rendering="crispEdges" role="img">'
               f'<title>{title}</title>{defs}{style}{paths(cut, t, x0, y0)}{g}</svg>')
        open(os.path.join(HERE, f'{name}-{th}.svg'), 'w').write(svg)
def img(name, alt, w): return f'<picture><source media="(prefers-color-scheme: dark)" srcset="{name}-dark.svg"><img src="{name}-light.svg" width="{w}" align="top" alt="{alt}"></picture>'
cells = []
for i, (slug, nm, line, url, _, alt) in enumerate(ITEMS):
    emit(slug, i % 4 * TW, 0 if i < 4 else ROW2, TW, CUT if i < 4 else TH, alt); cells.append(f'<a href="{url}">{img(slug, alt, "25%")}</a>')
emit('street-upper', 0, CUT, W, ROW2 - CUT, 'A cyclist on the upper street'); emit('street-lower', 0, ROW2 + TH, W, S2, 'The lower street')
me = 'https://github.com/tastanmert?tab=repositories'
strip = lambda n, alt: f'<a href="{me}">{img(n, alt, "100%")}</a>'
html = '<p>' + ''.join(cells[:4]) + strip('street-upper', 'A cyclist on the upper street') + ''.join(cells[4:]) + strip('street-lower', 'The lower street') + '</p>\n\n<table>\n'
for slug, nm, line, url, _, _ in ITEMS: html += f'<tr><td width="130"><a href="{url}"><strong>{nm}</strong></a></td><td width="680">{line}</td></tr>\n'
html = html.replace('srcset="', 'srcset="assets/street/').replace('src="', 'src="assets/street/')
open(os.path.join(HERE, '..', '..', 'README.md'), 'w').write(html + '</table>\n')
