#!/usr/bin/env python3
"""Unit tests for build/build.py."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as mod


DEFAULT_README = (
    "<!-- header before -->\n"
    "<!-- products:start -->\n"
    "<p>old</p>\n"
    "<!-- products:end -->\n"
    "<!-- footer after -->\n"
)


def make_png(path: Path, size: tuple[int, int] = (128, 128), color=(30, 60, 90, 255)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size, color).save(path, "PNG")


def product_toml(
    name="Demo App",
    url="https://example.com",
    text="Short description for testing.",
    label="macOS",
    icon="demo.png",
    mark=None,
    extra="",
) -> str:
    lines = [
        "[[product]]",
        f'name = {name!r}' if isinstance(name, str) else f"name = {name}",
        f'url = {url!r}' if isinstance(url, str) else f"url = {url}",
        f'text = {text!r}' if isinstance(text, str) else f"text = {text}",
        f'label = {label!r}' if isinstance(label, str) else f"label = {label}",
    ]
    if icon is not None:
        lines.append(f'icon = {icon!r}' if isinstance(icon, str) else f"icon = {icon}")
    if mark is not None:
        lines.append(f'mark = {mark!r}' if isinstance(mark, str) else f"mark = {mark}")
    if extra:
        lines.append(extra)
    return "\n".join(lines) + "\n"


class BuildTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "icons").mkdir()
        (self.root / "assets" / "products").mkdir(parents=True)
        (self.root / "README.md").write_text(DEFAULT_README, encoding="utf-8")
        (self.root / "assets" / "products" / "sentinel.svg").write_text("<svg>keep</svg>\n", encoding="utf-8")
        make_png(self.root / "icons" / "demo.png", (128, 128))

    def tearDown(self):
        self._tmp.cleanup()

    def run_build(self):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mod.build(self.root)
        return code, out.getvalue(), err.getvalue()

    def assert_fails_unchanged(self, toml_content: str, expected_substr: str, readme: str | None = None):
        (self.root / "products.toml").write_text(toml_content, encoding="utf-8")
        if readme is not None:
            (self.root / "README.md").write_text(readme, encoding="utf-8")
        before_readme = (self.root / "README.md").read_text(encoding="utf-8")
        before_svgs = {
            p.name: p.read_text(encoding="utf-8")
            for p in sorted((self.root / "assets" / "products").glob("*.svg"))
        }

        code, _, err = self.run_build()
        self.assertEqual(code, 1, f"expected failure, stderr={err!r}")
        err_lines = [ln for ln in err.strip().splitlines() if ln]
        self.assertTrue(err_lines, "expected at least one error line")
        for ln in err_lines:
            self.assertTrue(ln.startswith("::error file=products.toml::"), ln)
        self.assertIn(expected_substr.lower(), err.lower())

        self.assertEqual((self.root / "README.md").read_text(encoding="utf-8"), before_readme)
        after_svgs = {
            p.name: p.read_text(encoding="utf-8")
            for p in sorted((self.root / "assets" / "products").glob("*.svg"))
        }
        self.assertEqual(after_svgs, before_svgs)

    def assert_all_svgs_valid_xml(self, expected_count: int):
        svgs = sorted((self.root / "assets" / "products").glob("*.svg"))
        self.assertEqual(len(svgs), expected_count)
        for p in svgs:
            root = ET.fromstring(p.read_text(encoding="utf-8"))
            self.assertTrue(root.tag.endswith("svg"))
        return svgs

    # ---- Error cases (must exit 1 and leave files untouched) ----

    def test_invalid_toml(self):
        self.assert_fails_unchanged("[[product]\nname = 'oops\n", "invalid toml")

    def test_no_products(self):
        self.assert_fails_unchanged("", "at least one")

    def test_missing_field(self):
        toml = '[[product]]\nname = "Demo"\nurl = "https://example.com"\ntext = "Hi"\n'
        self.assert_fails_unchanged(toml, "missing required field 'label'")

    def test_empty_field(self):
        self.assert_fails_unchanged(product_toml(text="   "), "must not be empty")

    def test_non_string_field(self):
        self.assert_fails_unchanged(product_toml(label=123), "must be a string")

    def test_unknown_field(self):
        self.assert_fails_unchanged(product_toml(extra='icno = "demo.png"'), "unknown field")

    def test_bad_url(self):
        self.assert_fails_unchanged(product_toml(url="http://example.com"), "https://")

    def test_missing_icon(self):
        self.assert_fails_unchanged(product_toml(icon="nope.png"), "not found")

    def test_non_png_icon(self):
        (self.root / "icons" / "demo.jpg").write_bytes(b"not a png")
        self.assert_fails_unchanged(product_toml(icon="demo.jpg"), ".png")

    def test_non_square_icon(self):
        make_png(self.root / "icons" / "rect.png", (200, 128))
        self.assert_fails_unchanged(product_toml(icon="rect.png"), "square")

    def test_small_icon(self):
        make_png(self.root / "icons" / "small.png", (64, 64))
        self.assert_fails_unchanged(product_toml(icon="small.png"), "128x128")

    def test_icon_outside_dir(self):
        make_png(self.root / "outside.png", (128, 128))
        self.assert_fails_unchanged(product_toml(icon="../outside.png"), "inside icons/")

    def test_missing_glyph(self):
        self.assert_fails_unchanged(product_toml(text="Launch now 🚀"), "not in font")

    def test_name_too_long(self):
        self.assert_fails_unchanged(
            product_toml(name="SupercalifragilisticexpialidociousApp"),
            "too long to fit",
        )

    def test_long_mark(self):
        self.assert_fails_unchanged(product_toml(icon=None, mark="ABC"), "single character")

    def test_unbreakable_word(self):
        self.assert_fails_unchanged(product_toml(text="x" * 60), "word that is too long")

    def test_line_breaks_are_flattened(self):
        toml = product_toml().replace("'Short description for testing.'", '"""One\n\ntwo"""')
        (self.root / "products.toml").write_text(toml, encoding="utf-8")
        self.assertEqual(self.run_build()[0], 0)
        self.assertIn("Demo App: One two macOS.", (self.root / "README.md").read_text(encoding="utf-8"))

    def test_name_too_short(self):
        self.assert_fails_unchanged(product_toml(name="A"), "at least 2 characters")

    def test_slug_collision(self):
        toml = product_toml(name="My App") + "\n" + product_toml(name="my-app")
        self.assert_fails_unchanged(toml, "collides")

    def test_text_exceeds_3_lines_desktop(self):
        long_text = (
            "This description is intentionally much longer than three desktop lines so that "
            "word wrapping overflows the vertical budget in the right column cleanly."
        )
        self.assert_fails_unchanged(product_toml(text=long_text), "max 3")

    def test_label_too_wide_desktop_and_mobile(self):
        self.assert_fails_unchanged(
            product_toml(label="macOS / iOS / Linux / Windows / Web / Open Source Platform Edition"),
            "too wide for the mobile column",
        )
        self.assert_fails_unchanged(
            product_toml(label="macOS / iOS / Open Source / Universal"),
            "too wide for the desktop column",
        )

    def test_missing_readme_markers(self):
        self.assert_fails_unchanged(product_toml(), "products:start", readme="No markers here.\n")

    # ---- Success cases ----

    def test_single_product_and_marker_preservation(self):
        (self.root / "products.toml").write_text(product_toml(icon=None), encoding="utf-8")
        (self.root / "assets" / "products" / "keep.txt").write_text("ok", encoding="utf-8")

        code, _, err = self.run_build()
        self.assertEqual(code, 0, err)
        svgs = self.assert_all_svgs_valid_xml(4)
        self.assertEqual(
            [p.name for p in svgs],
            [
                "01-demo-app-d-dark.svg",
                "01-demo-app-d-light.svg",
                "01-demo-app-m-dark.svg",
                "01-demo-app-m-light.svg",
            ],
        )
        self.assertTrue((self.root / "assets" / "products" / "keep.txt").is_file())
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        # github.com rewrites the spaced form and loses the width condition
        self.assertNotIn("(max-width: 600px) and (prefers-color-scheme: dark)", readme)
        self.assertTrue(readme.startswith("<!-- header before -->\n<!-- products:start -->\n<p>"))
        self.assertTrue(readme.endswith("</p>\n<!-- products:end -->\n<!-- footer after -->\n"))

    def test_twelve_products(self):
        blocks = [
            product_toml(name=f"App {i:02d}", url=f"https://example.com/{i}", icon="demo.png")
            for i in range(1, 13)
        ]
        (self.root / "products.toml").write_text("\n".join(blocks), encoding="utf-8")

        code, _, err = self.run_build()
        self.assertEqual(code, 0, err)
        svgs = self.assert_all_svgs_valid_xml(48)
        self.assertTrue(any(p.name == "12-app-12-d-light.svg" for p in svgs))

    def test_escaping_and_turkish_characters(self):
        # End-to-end build with XML/HTML special chars and Turkish glyphs
        toml = (
            '[[product]]\n'
            'name = \'A & "B" <x>\'\n'
            'url = "https://example.com/?a=1&b=2"\n'
            'text = "Çağdaş ışık, öğle güneşi ve şık çözüm."\n'
            'label = "Türkçe / Açık"\n'
            'mark = "?"\n'
        )
        (self.root / "products.toml").write_text(toml, encoding="utf-8")

        code, _, err = self.run_build()
        self.assertEqual(code, 0, err)
        svgs = self.assert_all_svgs_valid_xml(4)
        sample_svg = svgs[0].read_text(encoding="utf-8")
        self.assertIn('aria-label="A &amp; &quot;B&quot; &lt;x&gt;"', sample_svg)
        self.assertIn('<title>A &amp; &quot;B&quot; &lt;x&gt;</title>', sample_svg)

        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn('href="https://example.com/?a=1&amp;b=2"', readme)
        self.assertIn('alt="A &amp; &quot;B&quot; &lt;x&gt;: Çağdaş', readme)

        # Literal 'Tom & "Jerry" <x>' exceeds the -0.05 tracking floor (-0.077),
        # so validate() rejects it while slice rendering still produces valid escaped XML.
        self.assert_fails_unchanged(
            product_toml(name='Tom & "Jerry" <x>', icon=None),
            "too long to fit",
        )
        item = mod.Product(
            slug="tom-jerry-x",
            name='Tom & "Jerry" <x>',
            url="https://example.com/?a=1&b=2",
            text="Çağdaş ışık, öğle güneşi ve şık çözüm.",
            label="Türkçe / Açık",
            icon=None,
            mark="?",
        )
        for fn in (mod.desk_slice, mod.mob_slice):
            svg, _ = fn(0, 1, item, self.root / "icons", mod.THEMES["light"])
            root = ET.fromstring(svg)
            self.assertEqual(root.attrib["aria-label"], 'Tom & "Jerry" <x>')
            self.assertIn('<title>Tom &amp; &quot;Jerry&quot; &lt;x&gt;</title>', svg)


if __name__ == "__main__":
    unittest.main()
