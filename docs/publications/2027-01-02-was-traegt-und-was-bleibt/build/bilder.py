"""Draws the five painted scenes of the essay (no text in them) and writes them as JPEG."""
import math, pathlib, random, re, sys
from playwright.sync_api import sync_playwright
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(exist_ok=True)
mix = lambda a, b, t: tuple(a[i] + (b[i] - a[i]) * max(0, min(1, t)) for i in range(3))
hx = lambda c: '#%02x%02x%02x' % tuple(int(max(0, min(255, v))) for v in c)
st = lambda x, y, l, c, w, o, q=0: f'<path d="M{x:.0f} {y:.0f}q{l/2:.0f} {q:.0f} {l:.0f} 0" stroke="{hx(c)}" stroke-width="{w:.1f}" opacity="{o}"/>'
G = '<defs><radialGradient id="g"><stop offset="0" stop-color="#ffd48c" stop-opacity=".85"/><stop offset=".3" stop-color="#f3ac58" stop-opacity=".32"/><stop offset="1" stop-color="#f3ac58" stop-opacity="0"/></radialGradient></defs>'
def svg(w, h, body, bg): return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{G}<rect width="{w}" height="{h}" fill="{bg}"/>{body}</svg>'
grp = lambda s: '<g fill="none" stroke-linecap="round">' + ''.join(s) + '</g>'
def river(W, H, X, Y, k, seed):
    random.seed(seed); S = []; A, B = 118 * k, 64 * k
    for _ in range(int(W * H / 230)):
        y = random.uniform(-10, H); S.append(st(random.uniform(-60, W), y, random.uniform(40, 110), tuple(v + random.gauss(0, 3) for v in mix((13, 20, 40), (36, 56, 80), 1 - abs(y - Y) / H * 1.3)), random.uniform(9, 18), .6))
    for _ in range(int(W * 2.1 * k)):
        u = random.uniform(-1, 1); x0 = random.uniform(-90, W); L = random.uniform(50, 150); p = []
        for n in range(9):
            x = x0 + L * n / 8; d = (x - X) / A; p.append((x, Y + u * 128 * k + (B + 12) * math.exp(-d * d * .9) * (1 - abs(u)) ** .7 * (1 if u >= 0 else -1) + 16 * k * math.sin(x / 170 + u)))
        t = 1 / (1 + math.exp(-(x0 + L / 2 - X - 20) / (42 * k))); c = mix(mix((66, 92, 116), (246, 184, 100), t), (255, 236, 196), max(0, random.gauss(0, .22)) * t)
        S.append('<path d="M' + 'L'.join(f'{a:.0f} {b:.0f}' for a, b in p) + f'" stroke="{hx(tuple(v*(1-.35*abs(u))+random.gauss(0,6) for v in c))}" stroke-width="{random.uniform(3,8)*k**.5:.1f}" stroke-linejoin="round" opacity=".8"/>')
    q = lambda s: re.sub(r'(-?[\d.]+),(-?[\d.]+)', lambda m: f'{X+float(m[1])*k:.1f} {Y+float(m[2])*k:.1f}', s)
    return grp(S) + f'<circle cx="{X+150*k}" cy="{Y}" r="{210*k}" fill="url(#g)" opacity=".5"/><path d="{q("M-112,22C-118,-30 -62,-66 4,-64C74,-62 118,-24 112,20C106,54 52,62 -4,62C-62,62 -106,56 -112,22Z")}" fill="#0a121c"/><path d="{q("M28,-60C86,-50 116,-16 108,24")}" fill="none" stroke="#f6c27c" stroke-width="{4*k}" stroke-linecap="round" opacity=".9"/><path d="{q("M-96,-14C-80,-42 -44,-56 -10,-58")}" fill="none" stroke="#7f9db4" stroke-width="{3*k}" stroke-linecap="round" opacity=".6"/>'
def from_quote(script, marker):
    """Scene of one of the quote pictures, taken from the page it was rendered from, cropped by the caller."""
    page = pathlib.Path(script).read_text(encoding='utf-8'); return page[page.index('<svg'):page.rindex('</svg>') + 6]
def field(W, H, HZ, seed):
    random.seed(seed); S, O = [], []
    for _ in range(int(W * H / 230)):
        y = random.uniform(-10, H); S.append(st(random.uniform(-60, W), y, random.uniform(40, 110), tuple(v + random.gauss(0, 3) for v in mix((16, 14, 40), (46, 42, 86), 1 - abs(y - HZ) / H)), random.uniform(9, 18), .6))
    for r in range(19):
        d = (r / 18) ** 2.1; y = HZ + 12 + d * (H - HZ + 20); gap = 16 + d * 120; n = int(W / gap / 2) + 2; rad = 1.3 + d * 12
        for i in range(-n, n + 1):
            x = W / 2 + i * gap + (gap / 2 if r % 2 else 0); w = max(0, math.cos(math.hypot((x - W / 2) / 2.2, (y - HZ - 20) * 1.25) / 34)) ** 2.2
            if w > .55: O.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rad*3.6:.1f}" fill="url(#g)" opacity="{.55*w:.2f}"/>')
            O.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rad:.1f}" fill="{hx(mix((92,92,140),(255,206,136),w))}" opacity="{.25+.75*w:.2f}"/>')
    stars = ''.join(f'<circle cx="{random.uniform(0,W):.0f}" cy="{random.uniform(0,HZ-10):.0f}" r="{random.uniform(.8,2.2):.1f}" fill="#fff2d8" opacity="{random.uniform(.2,.7):.2f}"/>' for _ in range(90))
    return grp(S) + stars + f'<ellipse cx="{W/2}" cy="{HZ+8}" rx="{W*.48}" ry="66" fill="url(#g)" opacity=".7"/>' + ''.join(O)
if __name__ == '__main__':
    with sync_playwright() as p:
        b = p.chromium.launch(); g = b.new_page(viewport={'width': 1080, 'height': 1350}, device_scale_factor=1.5)
        def shot(name, markup, clip, q=82):
            g.set_content('<style>*{margin:0}body{background:#000}svg{display:block;position:static!important}</style>' + markup); g.wait_for_timeout(300)
            g.screenshot(path=str(OUT / (name + '.jpg')), type='jpeg', quality=q, clip=dict(zip(('x', 'y', 'width', 'height'), clip)))
        shot('titel', svg(900, 1100, river(900, 1100, 430, 330, 1.05, 21), '#131f35'), (0, 0, 900, 1100), 80)
        shot('seil', from_quote('/tmp/q/p.html', 0), (0, 590, 1080, 520))
        shot('ufer', from_quote('/tmp/q/p2.html', 0), (0, 620, 1080, 520))
        shot('stein', svg(1080, 520, river(1080, 520, 470, 265, 1.25, 33), '#131f35'), (0, 0, 1080, 520))
        shot('feld', svg(1080, 520, field(1080, 520, 190, 9), '#1a1836'), (0, 0, 1080, 520))
        b.close()
