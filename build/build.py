#!/usr/bin/env python3
"""Build product SVG slices and update README.md from products.toml."""
from dataclasses import dataclass
import base64
import io
from pathlib import Path
import re
import sys
import tomllib
from PIL import Image
import uharfbuzz as hb

BUILD_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = BUILD_DIR.parent
FONT_PATH = BUILD_DIR / "Archivo.ttf"

START_MARKER = "<!-- products:start -->"
END_MARKER = "<!-- products:end -->"

REQUIRED_FIELDS = ("name", "url", "text", "label")
ALLOWED_FIELDS = frozenset((*REQUIRED_FIELDS, "icon", "mark"))

THEMES = {
    "light": dict(
        bg="#f1eee6", ink="#050505", text="#34322e", mute="#6b6861", acc="#ff3b12",
        tile="#050505", tile_fg="#f1eee6", edge="#050505", edge_op="0.10",
    ),
    "dark": dict(
        bg="#050505", ink="#f1eee6", text="#c9c5bc", mute="#8f8b83", acc="#ff3b12",
        tile="#f1eee6", tile_fg="#050505", edge="#f1eee6", edge_op="0.16",
    ),
}
ICON_RADIUS = 0.225
NAME_WGHT = 800
WDTH_MIN, WDTH_MAX = 62, 125
MIN_TRACK = -0.05
MAX_DESK_LINES = 3
MIN_ICON_PX = 128

DESK = dict(
    W=846, H=120, mx=32, name_x=70, name_w=418, cap=62, base=86,
    icon=62, icon_gap=18, desc_x=590, desc_size=14.5, desc_lh=20,
    lab_size=11, num_size=13,
)
MOB = dict(
    W=390, mx=20, cap=43, icon=44, icon_gap=14, desc_size=15.5, desc_lh=22,
    lab_size=13, num_size=13,
)

_blob = hb.Blob.from_file_path(str(FONT_PATH))
_face = hb.Face(_blob)
_base_font = hb.Font(_face)
UPM = _face.upem
CAP = 686


@dataclass(frozen=True)
class Product:
    slug: str
    name: str
    url: str
    text: str
    label: str
    icon: str | None
    mark: str


class _Pen:
    """Collect glyph outlines in integer font units."""

    def __init__(self):
        self.d = []

    def _p(self, x, y):
        return f"{round(x)} {round(y)}"

    def moveTo(self, p):
        self.d.append("M" + self._p(*p))

    def lineTo(self, p):
        self.d.append("L" + self._p(*p))

    def qCurveTo(self, *pts):
        pts = list(pts)
        for i in range(len(pts) - 1):
            c = pts[i]
            if i < len(pts) - 2:
                n = pts[i + 1]
                e = ((c[0] + n[0]) / 2, (c[1] + n[1]) / 2)
            else:
                e = pts[-1]
            self.d.append("Q" + self._p(*c) + " " + self._p(*e))

    def curveTo(self, a, b, c):
        self.d.append("C" + self._p(*a) + " " + self._p(*b) + " " + self._p(*c))

    def closePath(self):
        self.d.append("Z")

    def endPath(self):
        pass


DEFS = {}
_fonts = {}
_icon_cache = {}


def esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _font(wght, wdth):
    k = (round(wght), round(wdth, 2))
    if k not in _fonts:
        f = hb.Font(_face)
        f.set_variations({"wght": wght, "wdth": wdth})
        _fonts[k] = f
    return _fonts[k]


def shape(text, wght, wdth):
    f = _font(wght, wdth)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(f, buf, {"kern": True, "tnum": True})
    return f, buf


def _adv(text, buf, sp):
    return [
        p.x_advance * (sp if text[i.cluster] == " " else 1)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions)
    ]


def measure(text, size, wght=400, wdth=100, track=0.0, sp=1.0):
    _, buf = shape(text, wght, wdth)
    adv = sum(_adv(text, buf, sp))
    n = len(buf.glyph_infos)
    return (adv / UPM + track * (n - 1)) * size


def text_path(text, x, y, size, fill, wght=400, wdth=100, track=0.0, anchor="start", sp=1.0):
    f, buf = shape(text, wght, wdth)
    w = measure(text, size, wght, wdth, track, sp)
    if anchor == "end":
        x -= w
    elif anchor == "middle":
        x -= w / 2
    sc = size / UPM
    uses = []
    cx = 0.0
    for info, pos, adv in zip(buf.glyph_infos, buf.glyph_positions, _adv(text, buf, sp)):
        k = (round(wght), round(wdth, 2), info.codepoint)
        if k not in DEFS:
            pen = _Pen()
            f.draw_glyph_with_pen(info.codepoint, pen)
            DEFS[k] = (f"g{len(DEFS)}", "".join(pen.d))
        gid, d = DEFS[k]
        if d:
            uses.append(f'<use href="#{gid}" x="{round(cx + pos.x_offset)}"/>')
        cx += adv + track * UPM
    return (
        f'<g fill="{fill}" transform="translate({x:.2f} {y:.2f}) scale({sc:.5f} {-sc:.5f})">'
        + "".join(uses)
        + "</g>"
    )


def fit_name(text, size, target, base_track=-0.012):
    """Fit product name to target width via wdth, wght, and tracking."""
    def w(wd, wg=NAME_WGHT, sp=1.0, tr=base_track):
        return measure(text, size, wg, wd, tr, sp)

    wg, sp = NAME_WGHT, 1.0
    lo, hi = WDTH_MIN, WDTH_MAX
    if w(hi) <= target:
        wd, wg = hi, 900
    elif w(lo) >= target:
        wd, wg, sp = lo, 700, 0.8
    else:
        for _ in range(30):
            mid = (lo + hi) / 2
            if w(mid) > target:
                hi = mid
            else:
                lo = mid
        wd = lo
    track = (target - w(wd, wg, sp, 0)) / size / (len(text) - 1)
    return wd, track, sp, wg


def wrap(text, size, maxw, wght=400):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if cur and measure(t, size, wght) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = t
    lines.append(cur)
    if len(lines) > 1 and " " not in lines[-1]:
        prev = lines[-2].split()
        if len(prev) > 2 and measure(prev[-1] + " " + lines[-1], size, wght) <= maxw:
            lines[-2] = " ".join(prev[:-1])
            lines[-1] = prev[-1] + " " + lines[-1]
    return lines


def _missing_chars(text: str) -> list[str]:
    missing = []
    seen = set()
    for ch in text:
        if ch in seen:
            continue
        if _base_font.get_nominal_glyph(ord(ch)) is None:
            missing.append(ch)
            seen.add(ch)
    return missing


def _fmt_error(subject: str, message: str) -> str:
    clean_sub = " ".join(subject.splitlines())
    clean_msg = " ".join(message.splitlines())
    return f"::error file=products.toml::{clean_sub}: {clean_msg}"


def validate(root: Path) -> tuple[list[Product], str, list[str]]:
    """Validate products.toml, icons, typography limits, and README markers."""
    errors: list[str] = []
    toml_path = root / "products.toml"
    icons_dir = root / "icons"
    readme_path = root / "README.md"

    readme_text = ""
    if not readme_path.is_file():
        errors.append(_fmt_error("README.md", "file not found; create README.md with products markers"))
    else:
        readme_text = readme_path.read_text(encoding="utf-8")
        s_count = readme_text.count(START_MARKER)
        e_count = readme_text.count(END_MARKER)
        if s_count != 1 or e_count != 1 or readme_text.index(START_MARKER) > readme_text.index(END_MARKER):
            errors.append(
                _fmt_error(
                    "README.md",
                    f"must contain {START_MARKER} followed by {END_MARKER} exactly once",
                )
            )

    if not toml_path.is_file():
        errors.append(_fmt_error("products.toml", "file not found"))
        return [], readme_text, errors

    try:
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        errors.append(_fmt_error("products.toml", f"invalid TOML syntax ({exc})"))
        return [], readme_text, errors

    unknown_top = sorted(set(data.keys()) - {"product"})
    if unknown_top:
        errors.append(
            _fmt_error("products.toml", f"unknown top-level key(s): {', '.join(unknown_top)}")
        )

    raw_items = data.get("product")
    if not isinstance(raw_items, list) or len(raw_items) == 0:
        errors.append(_fmt_error("products.toml", "add at least one [[product]] entry"))
        return [], readme_text, errors

    products: list[Product] = []
    seen_slugs: dict[str, str] = {}
    desk_size = DESK["cap"] * UPM / CAP
    mob_size = MOB["cap"] * UPM / CAP
    mob_name_w = MOB["W"] - 2 * MOB["mx"] - MOB["icon"] - MOB["icon_gap"]
    desk_col_w = DESK["W"] - DESK["mx"] - DESK["desc_x"]
    mob_lab_w = MOB["W"] - MOB["mx"] - (MOB["mx"] + 30)

    for idx, entry in enumerate(raw_items, start=1):
        if not isinstance(entry, dict):
            errors.append(_fmt_error(f"product #{idx}", "each [[product]] entry must be a table"))
            continue

        raw_name = entry.get("name")
        subject = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else f"product #{idx}"

        unknown = sorted(set(entry.keys()) - ALLOWED_FIELDS)
        if unknown:
            errors.append(
                _fmt_error(
                    subject,
                    f"unknown field(s) {', '.join(unknown)}; allowed fields are {', '.join(sorted(ALLOWED_FIELDS))}",
                )
            )

        field_ok = True
        for field in REQUIRED_FIELDS:
            if field not in entry:
                errors.append(_fmt_error(subject, f"missing required field '{field}'"))
                field_ok = False
            elif not isinstance(entry[field], str):
                errors.append(_fmt_error(subject, f"field '{field}' must be a string"))
                field_ok = False
            elif not entry[field].strip():
                errors.append(_fmt_error(subject, f"field '{field}' must not be empty"))
                field_ok = False

        for opt in ("icon", "mark"):
            if opt in entry:
                if not isinstance(entry[opt], str):
                    errors.append(_fmt_error(subject, f"field '{opt}' must be a string"))
                    field_ok = False
                elif not entry[opt].strip():
                    errors.append(_fmt_error(subject, f"field '{opt}' must not be empty"))
                    field_ok = False

        if not field_ok:
            continue

        name = " ".join(entry["name"].split())
        url = entry["url"].strip()
        text = " ".join(entry["text"].split())
        label = " ".join(entry["label"].split())
        icon = entry["icon"].strip() if "icon" in entry else None
        mark = entry["mark"].strip() if "mark" in entry else name[0]

        if len(mark) != 1:
            errors.append(_fmt_error(subject, "mark must be a single character"))
        if len(name) < 2:
            errors.append(_fmt_error(subject, "name must be at least 2 characters long"))

        slug = slugify(name)
        if not slug:
            errors.append(_fmt_error(subject, "name must contain at least one ASCII letter or digit"))
        elif slug in seen_slugs:
            errors.append(
                _fmt_error(subject, f"slug '{slug}' collides with '{seen_slugs[slug]}'; use a distinct name")
            )
        else:
            seen_slugs[slug] = name

        if not url.startswith("https://") or len(url) <= len("https://") or any(c.isspace() for c in url):
            errors.append(_fmt_error(subject, "url must start with https:// and contain no spaces"))

        if icon is not None:
            icon_rel = Path(icon)
            resolved_icons = icons_dir.resolve()
            resolved_file = (icons_dir / icon).resolve()
            if (
                icon_rel.is_absolute()
                or "/" in icon
                or "\\" in icon
                or resolved_file.parent != resolved_icons
            ):
                errors.append(_fmt_error(subject, "icon must be a filename directly inside icons/"))
            elif not icon.lower().endswith(".png"):
                errors.append(_fmt_error(subject, "icon must be a .png file"))
            elif not resolved_file.is_file():
                errors.append(_fmt_error(subject, f"icon file 'icons/{icon}' not found"))
            else:
                try:
                    with Image.open(resolved_file) as im:
                        im.load()
                        if im.format != "PNG":
                            errors.append(_fmt_error(subject, f"icon '{icon}' is not a valid PNG image"))
                        elif im.width != im.height:
                            errors.append(
                                _fmt_error(subject, f"icon '{icon}' must be square (got {im.width}x{im.height})")
                            )
                        elif im.width < MIN_ICON_PX:
                            errors.append(
                                _fmt_error(
                                    subject,
                                    f"icon '{icon}' must be at least {MIN_ICON_PX}x{MIN_ICON_PX} px (got {im.width}x{im.height})",
                                )
                            )
                except Exception:
                    errors.append(_fmt_error(subject, f"icon '{icon}' could not be read as a PNG image"))

        for field_name, value in (
            ("name", name),
            ("text", text),
            ("label", label.upper()),
            ("mark", mark if icon is None else ""),
        ):
            if not value:
                continue
            missing = _missing_chars(value)
            if missing:
                chars = " ".join(repr(c) for c in missing)
                errors.append(
                    _fmt_error(subject, f"field '{field_name}' uses character(s) not in font: {chars}")
                )

        if len(name) >= 2 and not _missing_chars(name):
            _, d_track, _, _ = fit_name(name, desk_size, DESK["name_w"])
            _, m_track, _, _ = fit_name(name, mob_size, mob_name_w)
            if d_track < MIN_TRACK or m_track < MIN_TRACK:
                errors.append(
                    _fmt_error(
                        subject,
                        f"name is too long to fit (tracking {min(d_track, m_track):.3f} < {MIN_TRACK}); shorten it",
                    )
                )

        if not _missing_chars(text):
            lines = wrap(text, DESK["desc_size"], desk_col_w)
            if any(measure(ln, DESK["desc_size"]) > desk_col_w for ln in lines):
                errors.append(_fmt_error(subject, "text has a word that is too long for the column; shorten it"))
            if len(lines) > MAX_DESK_LINES:
                errors.append(
                    _fmt_error(
                        subject,
                        f"text wraps to {len(lines)} lines on desktop (max {MAX_DESK_LINES}); shorten it",
                    )
                )

        if not _missing_chars(label.upper()):
            dl = measure(label.upper(), DESK["lab_size"], 650, 100, 0.09)
            ml = measure(label.upper(), MOB["lab_size"], 650, 100, 0.08)
            if dl > desk_col_w:
                errors.append(_fmt_error(subject, "label is too wide for the desktop column; shorten it"))
            if ml > mob_lab_w:
                errors.append(_fmt_error(subject, "label is too wide for the mobile column; shorten it"))

        products.append(Product(slug=slug, name=name, url=url, text=text, label=label, icon=icon, mark=mark))

    return products, readme_text, errors


def icon_uri(icons_dir: Path, fn: str, px: int) -> str:
    path = (icons_dir / fn).resolve()
    k = (str(path), px)
    if k in _icon_cache:
        return _icon_cache[k]
    im = Image.open(path).convert("RGBA")
    a = im.getchannel("A")
    box = a.point(lambda v: 255 if v >= 250 else 0).getbbox()
    if box and (box[2] - box[0]) < im.width:
        im = im.crop(box)
    w, h = im.size
    edge = im.getpixel((w // 2, min(3, h - 1)))
    bgc = Image.new("RGBA", im.size, edge[:3] + (255,))
    bgc.alpha_composite(im)
    im = bgc.convert("RGB").resize((px, px), Image.LANCZOS)
    im = im.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    _icon_cache[k] = uri
    return uri


def icon_svg(item: Product, icons_dir: Path, x, y, s, t, uid, px=124):
    r = s * ICON_RADIUS
    out = [f'<clipPath id="c{uid}"><rect x="{x:.2f}" y="{y:.2f}" width="{s}" height="{s}" rx="{r:.2f}"/></clipPath>']
    if item.icon:
        out.append(
            f'<image href="{icon_uri(icons_dir, item.icon, px)}" x="{x:.2f}" y="{y:.2f}" width="{s}" height="{s}" '
            f'preserveAspectRatio="none" clip-path="url(#c{uid})"/>'
        )
    else:
        out.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{s}" height="{s}" rx="{r:.2f}" fill="{t["tile"]}"/>')
        qs = s * 0.74
        qcap = qs * CAP / UPM
        by = y + (s + qcap) / 2
        qw = measure(item.mark, qs, 800, 100)
        blk = qcap * 0.42
        gap = s * 0.07
        x0 = x + (s - (qw + gap + blk)) / 2
        out.append(text_path(item.mark, x0, by, qs, t["tile_fg"], 800, 100))
        out.append(f'<rect x="{x0 + qw + gap:.2f}" y="{by - blk:.2f}" width="{blk:.2f}" height="{blk:.2f}" fill="{t["acc"]}"/>')
    out.append(
        f'<rect x="{x + .5:.2f}" y="{y + .5:.2f}" width="{s - 1}" height="{s - 1}" rx="{r:.2f}" '
        f'fill="none" stroke="{t["edge"]}" stroke-opacity="{t["edge_op"]}"/>'
    )
    return "".join(out)


def svg_wrap(W, H, body, title):
    defs = "<defs>" + "".join(f'<path id="{i}" d="{d}"/>' for i, d in DEFS.values() if d) + "</defs>"
    DEFS.clear()
    body = defs + body
    safe_title = esc(title)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'role="img" aria-label="{safe_title}"><title>{safe_title}</title>{body}</svg>\n'
    )


def rules(W, H, t, first, last, mx):
    o = [f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>']
    if first:
        o.append(f'<rect x="{mx}" y="0" width="{W - 2 * mx}" height="0" fill="{t["ink"]}"/>')
    else:
        o.append(f'<rect x="{mx}" y="0" width="{W - 2 * mx}" height="1" fill="{t["ink"]}"/>')
    return "".join(o)


def desk_slice(i: int, total: int, item: Product, icons_dir: Path, t):
    DEFS.clear()
    g = DESK
    W = g["W"]
    first, last = i == 0, i == total - 1
    top = 26 if first else 0
    bot = 26 if last else 0
    H = g["H"] + top + bot
    base = g["base"] + top
    size = g["cap"] * UPM / CAP
    o = [rules(W, H, t, first, last, g["mx"])]
    if first:
        o.append(f'<rect x="{g["mx"]}" y="{top - 4}" width="{W - 2 * g["mx"]}" height="4" fill="{t["ink"]}"/>')
    if last:
        o.append(f'<rect x="{g["mx"]}" y="{g["H"] + top}" width="{W - 2 * g["mx"]}" height="4" fill="{t["ink"]}"/>')
    captop = base - g["cap"]
    ncap = g["num_size"] * CAP / UPM
    o.append(text_path(f"{i + 1:02d}", g["mx"], captop + ncap, g["num_size"], t["acc"], 700, 100, 0.02))
    wd, tr, sp, wg = fit_name(item.name, size, g["name_w"])
    o.append(text_path(item.name, g["name_x"], base, size, t["ink"], wg, wd, tr, sp=sp))
    ix = g["name_x"] + g["name_w"] + g["icon_gap"]
    o.append(icon_svg(item, icons_dir, ix, base - g["icon"], g["icon"], t, f"d{i}"))
    dw = W - g["mx"] - g["desc_x"]
    lines = wrap(item.text, g["desc_size"], dw)
    dcap = g["desc_size"] * CAP / UPM
    y = captop + dcap
    for ln in lines:
        o.append(text_path(ln, g["desc_x"], y, g["desc_size"], t["text"], 420, 100))
        y += g["desc_lh"]
    o.append(text_path(item.label.upper(), g["desc_x"], base + 13, g["lab_size"], t["mute"], 650, 100, 0.09))
    return svg_wrap(W, H, "".join(o), item.name), H


def mob_slice(i: int, total: int, item: Product, icons_dir: Path, t):
    DEFS.clear()
    g = MOB
    W, mx = g["W"], g["mx"]
    first, last = i == 0, i == total - 1
    top = 16 if first else 0
    size = g["cap"] * UPM / CAP
    o = []
    base = top + 28 + g["cap"]
    name_w = W - 2 * mx - g["icon"] - g["icon_gap"]
    wd, tr, sp, wg = fit_name(item.name, size, name_w)
    o.append(text_path(item.name, mx, base, size, t["ink"], wg, wd, tr, sp=sp))
    o.append(icon_svg(item, icons_dir, W - mx - g["icon"], base - g["icon"], g["icon"], t, f"m{i}", px=92))
    y = base + 30
    for ln in wrap(item.text, g["desc_size"], W - 2 * mx):
        o.append(text_path(ln, mx, y, g["desc_size"], t["text"], 420, 100))
        y += g["desc_lh"]
    y += 6
    o.append(text_path(f"{i + 1:02d}", mx, y, g["num_size"], t["acc"], 700, 100, 0.02))
    o.append(text_path(item.label.upper(), mx + 30, y, g["lab_size"], t["mute"], 650, 100, 0.08))
    H = round(y + 24) + (20 if last else 0)
    head = [rules(W, H, t, first, last, mx)]
    if first:
        head.append(f'<rect x="{mx}" y="{top - 4}" width="{W - 2 * mx}" height="4" fill="{t["ink"]}"/>')
    if last:
        head.append(f'<rect x="{mx}" y="{H - 20}" width="{W - 2 * mx}" height="4" fill="{t["ink"]}"/>')
    return svg_wrap(W, H, "".join(head + o), item.name), H


def render_readme(readme_text: str, rows: list[str]) -> str:
    start_idx = readme_text.index(START_MARKER) + len(START_MARKER)
    end_idx = readme_text.index(END_MARKER)
    block = "\n<p>" + "".join(rows) + "</p>\n"
    return readme_text[:start_idx] + block + readme_text[end_idx:]


def build(root: Path = DEFAULT_ROOT) -> int:
    products, readme_text, errors = validate(root)
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1

    icons_dir = root / "icons"
    out_dir = root / "assets" / "products"
    readme_path = root / "README.md"

    svgs: dict[str, str] = {}
    rows: list[str] = []
    total_items = len(products)
    for i, item in enumerate(products):
        for tn, t in THEMES.items():
            for kind, fn in (("d", desk_slice), ("m", mob_slice)):
                svg, _ = fn(i, total_items, item, icons_dir, t)
                svgs[f"{i + 1:02d}-{item.slug}-{kind}-{tn}.svg"] = svg
        n = f"{i + 1:02d}-{item.slug}"
        alt = esc(f"{item.name}: {item.text} {item.label}.")
        href = esc(item.url)
        # Keep "scheme:dark" without a space on the phone source. For visitors with a fixed
        # GitHub theme, github.com rewrites any media containing "prefers-color-scheme: dark"
        # and drops the width condition, which puts phone images on desktop.
        rows.append(
            f'<a href="{href}"><picture>'
            f'<source media="(max-width: 600px) and (prefers-color-scheme:dark)" srcset="assets/products/{n}-m-dark.svg">'
            f'<source media="(max-width: 600px)" srcset="assets/products/{n}-m-light.svg">'
            f'<source media="(prefers-color-scheme: dark)" srcset="assets/products/{n}-d-dark.svg">'
            f'<img src="assets/products/{n}-d-light.svg" width="100%" align="top" alt="{alt}">'
            f"</picture></a>"
        )

    new_readme = render_readme(readme_text, rows)

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.svg"):
        old.unlink()
    total_bytes = 0
    for filename, content in svgs.items():
        p = out_dir / filename
        p.write_text(content, encoding="utf-8")
        total_bytes += p.stat().st_size
    readme_path.write_text(new_readme, encoding="utf-8")

    print(f"Built {len(svgs)} SVGs ({total_bytes / 1024:.0f} KB) for {total_items} products.")
    return 0


def main() -> int:
    return build(DEFAULT_ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
