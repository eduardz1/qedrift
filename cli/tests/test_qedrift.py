"""Tests for the qedrift tool and its agreement with the Typst package.

Run from the cli directory, with Typst and Rocq on the PATH for the end-to-end
tests (they are skipped otherwise):

    uv run python -m unittest discover -s tests -v
    PYTHONPATH=src python3 -m unittest discover -s tests -v    # without uv
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import qedrift.cli as qedrift
from qedrift import display, render

# The Typst package: the fixture document imports its lib.typ.
PACKAGE = Path(__file__).resolve().parents[2]


class Pure(unittest.TestCase):
    """Parsing and status logic; no external tools."""

    def test_label_identifier(self):
        self.assertEqual(qedrift.label_identifier("alg:assembly-accuracy"), "alg_assembly_accuracy")
        self.assertEqual(qedrift.label_identifier("eq.one-2"), "eq_one_2")

    def test_status(self):
        # The same table as the Typst package's tests/status, so both agree.
        for case in json.loads((PACKAGE / "tests" / "status" / "cases.json").read_text()):
            self.assertEqual(list(qedrift.status(case["entry"], case["live"])), case["status"], case["case"])

    def test_glob_declarations(self):
        source = b"Definition a := 0.\n\nLemma b : True.\nProof. exact I. Qed.\n"
        glob = "DIGEST x\nFLib.M\ndef 11:11 <> a\nbinder 30:30 <> n:1\nprf 26:26 <> b\nR5:5 Lib <> x def\n"
        self.assertEqual(qedrift.glob_declarations(glob, source),
                         [("Definition", "a", 1), ("Theorem", "b", 3)])

    def test_parse_protocol(self):
        output = "\n".join([
            "@@section fingerprint", "- : Ltac2.Init.unit = ()",
            "@@begin L.M.d", "@@kind constant", "@@dep L.M.t", "@@text", "nat ->", "  nat", "@@/text", "@@end",
            "- : Ltac2.Init.unit = ()",
            "@@body L.M.d", "@@dep L.M.e", "@@text", "fun n => e n", "@@/text", "@@/body",
            "@@section assumptions", "@@assumptions L.M.d", "- : Ltac2.Init.unit = ()",
            "Axioms:", "L.M.ax : False", "@@/text",
        ])
        sections = qedrift.parse_protocol(output)
        record = sections["fingerprint"]["L.M.d"]
        self.assertEqual(record["kind"], "constant")
        self.assertEqual(record["deps"], ["L.M.t"])
        self.assertEqual(record["texts"], ["nat ->\n  nat"])
        self.assertEqual(record["body"], {"deps": ["L.M.e"], "texts": ["fun n => e n"]})
        assumptions = "\n".join(sections["assumptions"]["L.M.d"]["texts"])
        self.assertEqual(qedrift.parse_assumptions(assumptions), ["L.M.ax"])

    def test_inductive_readable_text(self):
        output = "\n".join([
            "@@begin L.M.t", "@@kind inductive",
            "@@name L.M.t", "@@text", "Set", "@@/text",
            "@@constructor L.M.leaf", "@@text", "nat ->", "t", "@@/text",
            "@@constructor L.M.node", "@@text", "t -> t -> t", "@@/text", "@@end",
        ])
        record = qedrift.parse_protocol(output)[""]["L.M.t"]
        self.assertEqual(record["texts"], ["Set", "nat ->\nt", "t -> t -> t"])  # fingerprint unchanged
        self.assertEqual(qedrift.readable_text(record),
                         "t : Set\n| leaf : nat ->\n         t\n| node : t -> t -> t")

    def test_parse_assumptions(self):
        self.assertEqual(qedrift.parse_assumptions("Closed under the global context"), [])
        self.assertEqual(qedrift.parse_assumptions("Axioms:\nA.b : forall x,\n  P x\nC.d : Q"), ["A.b", "C.d"])
        with self.assertRaises(SystemExit):
            qedrift.parse_assumptions("Something unexpected")


class Render(unittest.TestCase):
    """Equations as text, from Typst's MathML."""

    @staticmethod
    def text(mathml):
        out = render.from_html(f'<div data-qedrift="x"><math display="block">{mathml}</math></div>')["x"]
        return out.replace(render.BOLD, "*").replace(render.END, "*")

    def test_paper_equations(self):
        # MathML written by Typst 0.15.1 for displays of the error-analysis paper.
        cases = json.loads((PACKAGE / "cli" / "tests" / "render" / "cases.json").read_text(encoding="utf-8"))
        for label, case in cases["cases"].items():
            with self.subTest(label):
                got = render.from_html(f'<div data-qedrift="x">{case["mathml"]}</div>')["x"]
                self.assertEqual(got.replace(render.BOLD, "*").replace(render.END, "*"), case["text"])

    def test_letters(self):
        self.assertEqual(render.letters("𝑆𝑺𝖳ℎ"), "S" + render.BOLD + "S" + render.END + "Th")
        self.assertEqual(render.letters("ℐℝ𝔉"), "ℐℝ𝔉")  # styles that carry meaning stay

    def test_operators(self):
        self.assertEqual(self.text("<mo>−</mo><mi>x</mi><mo>+</mo><mi>y</mi>"), "−x + y")
        self.assertEqual(self.text("<mi>a</mi><mo>,</mo><mi>b</mi>"), "a, b")
        self.assertEqual(self.text("<mrow><mo>|</mo><mi>x</mi><mo>|</mo></mrow><mo>≤</mo><mi>y</mi>"), "|x| ≤ y")
        self.assertEqual(self.text("<mrow><mo>(</mo><mo>−</mo><mn>1</mn><mo>)</mo></mrow>"), "(−1)")

    def test_scripts_and_fractions(self):
        self.assertEqual(self.text("<msub><mi>x</mi><mrow><mi>i</mi><mi>j</mi></mrow></msub>"), "x_ij")
        self.assertEqual(self.text("<msup><mi>x</mi><msub><mi>N</mi><mi>q</mi></msub></msup>"), "x^(N_q)")
        self.assertEqual(self.text("<mfrac><mi>a</mi><mrow><mi>b</mi><mo>+</mo><mi>c</mi></mrow></mfrac><mi>x</mi>"),
                         "(a / (b + c))x")

    def test_accents(self):
        self.assertEqual(self.text('<mover accent="true"><mi>x</mi><mo>\u0302</mo></mover>'), "x\u0302")
        self.assertEqual(self.text('<mover accent="true"><mrow><mi>a</mi><mi>b</mi></mrow><mo>\u0302</mo></mover>'),
                         "circumflex accent(ab)")
        brace = '<munder><munder><mrow><mi>a</mi><mo>+</mo><mi>b</mi></mrow><mo>⏟</mo></munder><mtext>e</mtext></munder>'
        self.assertEqual(self.text(brace), "bottom curly bracket(a + b, e)")

    def test_never_fails(self):
        self.assertEqual(render.from_html("<p>no equations</p>"), {})
        self.assertEqual(self.text("<munder><mi>x</mi></munder>"), "x")


class Package(unittest.TestCase):
    """The Typst package bundled with the tool, and `qedrift package`."""

    def manifest(self):
        return tomllib.loads((PACKAGE / "typst.toml").read_text())["package"]

    def test_bundle_is_the_typst_package(self):
        manifest = self.manifest()
        expected = {"typst.toml", "LICENSE", "README.md"} | {
            p.name for p in PACKAGE.glob("*.typ") if p.name not in manifest["exclude"]}
        self.assertIn(manifest["entrypoint"], expected)
        bundled = {item.name for item in qedrift.TYPST_PACKAGE.iterdir()}
        self.assertEqual(bundled, expected)
        for name in bundled:
            self.assertEqual((qedrift.TYPST_PACKAGE / name).read_bytes(), (PACKAGE / name).read_bytes(), name)

    def test_versions_agree(self):
        project = tomllib.loads((PACKAGE / "cli" / "pyproject.toml").read_text())["project"]
        self.assertEqual(project["version"], self.manifest()["version"])

    def test_install(self):
        name, version = self.manifest()["name"], self.manifest()["version"]
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.dict(os.environ, {"TYPST_PACKAGE_PATH": directory}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            for _ in range(2):  # a second install replaces the first
                self.assertEqual(qedrift.main(["package", "@local"]), 0)
            installed = Path(directory) / "local" / name / version
            self.assertEqual((installed / "lib.typ").read_bytes(), (PACKAGE / "lib.typ").read_bytes())
            self.assertIn(f'#import "@local/{name}:{version}"', out.getvalue())
            if shutil.which("typst"):
                document = Path(directory) / "main.typ"
                document.write_text(f'#import "@local/{name}:{version}" as q\n'
                                    '#show: q.setup.with(none)\n$ x $ <eq>\n')
                result = subprocess.run(["typst", "compile", "--package-path", directory,
                                         str(document), str(Path(directory) / "main.pdf")],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_does_not_replace_other_directories(self):
        name, version = self.manifest()["name"], self.manifest()["version"]
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / name / version).mkdir(parents=True)
            with self.assertRaises(SystemExit):
                qedrift.main(["package", directory])
            with self.assertRaises(SystemExit):
                qedrift.main(["package", "@preview"])


class Display(unittest.TestCase):
    ANSI = re.compile(r"\x1b\[[0-9;]*m")

    def test_color_only_on_terminals(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "", "FORCE_COLOR": ""}):
            self.assertFalse(display.Display("auto", io.StringIO()).color)
        with mock.patch.dict(os.environ, {"NO_COLOR": "", "FORCE_COLOR": "1"}):
            self.assertTrue(display.Display("auto", io.StringIO()).color)
        with mock.patch.dict(os.environ, {"NO_COLOR": "1", "FORCE_COLOR": "1"}):
            self.assertFalse(display.Display("auto", io.StringIO()).color)
        self.assertTrue(display.Display("always", io.StringIO()).color)
        self.assertEqual(display.Display("never").style("x", "red"), "x")

    def test_code_keeps_lines_and_numbers(self):
        # Leading and blank lines must survive highlighting, or numbers shift.
        source = "\n$ a + b $\n\n] <label>"
        for mode in ("never", "always"):
            out = self.ANSI.sub("", display.Display(mode).code(source, "typst", 10)).splitlines()
            self.assertEqual([line.split("│")[0].strip() for line in out], ["10", "11", "12", "13"])
            self.assertEqual(out[1].split("│ ", 1)[1], "$ a + b $")

    def test_highlighting_when_pygments_is_installed(self):
        # A renamed lexer must not silently turn highlighting off.
        try:
            import pygments  # noqa: F401
        except ImportError:
            self.skipTest("Pygments not installed")
        shown = display.Display("always")
        for language, source in (("typst", "$ a + 1 $ #f(1)"), ("rocq", "forall x : nat, 0 <= x")):
            self.assertNotEqual(shown.highlight(source, language), [source], language)

    def test_rule_width(self):
        shown = display.Display("never")
        shown.width = 60
        self.assertEqual(len(shown.rule("label", "never reviewed")), 60)
        self.assertEqual(len(shown.rule()), 60)


@unittest.skipUnless(shutil.which("typst") and shutil.which("rocq"), "needs typst and rocq on the PATH")
class EndToEnd(unittest.TestCase):
    """Edits on either side of a reviewed fixture, and the resulting statuses."""

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.baseline = Path(cls.temporary.name) / "baseline"
        shutil.copytree(PACKAGE, cls.baseline, ignore=shutil.ignore_patterns(
            "qedrift.json", ".qedrift", "__pycache__", ".venv", ".git", "tytanic", "tytanic.tar.xz", "dist"))
        directory = cls.baseline / "cli" / "tests" / "fixture"
        code, _ = run(directory, "check")
        assert code == 1, "unreviewed links must fail the check"
        code, output = run(directory, "review", "--yes", "--by", "test")
        assert code == 0, output
        definitions = json.loads((directory / "qedrift.json").read_text())["definitions"]
        assert set(definitions) == {"Fixture.Lib.double", "Fixture.Lib.even", "Fixture.Lib.area",
                                    "Fixture.Lib.shape"}, definitions
        assert all("accepted" in d for d in definitions.values()), definitions

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.root = Path(self.temporary.name) / self.id().rsplit(".", 1)[-1]
        shutil.copytree(self.baseline, self.root)
        self.fixture = self.root / "cli" / "tests" / "fixture"

    def edit(self, relative, old, new):
        path = self.fixture / relative
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def states(self):
        """Status of every linked label, after checking that the document agrees."""
        config = qedrift.Config.load(self.fixture / "qedrift.toml")
        certificate = qedrift.read_certificate(config)
        elements = qedrift.typst_elements(config)
        result = {}
        for label, element in elements.items():
            state, detail = qedrift.status(certificate["entries"].get(label), element["fingerprint"])
            self.assertEqual(element["status"], state, f"document disagrees on {label}")
            if state is not None:
                result[label] = (state, detail)
        return result

    def check(self, *arguments):
        return run(self.fixture, "check", *arguments)

    def test_baseline(self):
        code, output = self.check()
        self.assertEqual(code, 0, output)
        self.assertEqual({s for s, _ in self.states().values()}, {"verified"})
        self.assertEqual(set(self.states()), {"double-def", "double-even", "relation-ok", "area-theorem"})
        self.assertEqual(run(self.fixture, "status")[0], 0)
        self.assertEqual(self.check("--frozen")[0], 0)

    def test_formula_edit(self):
        self.edit("main.typ", '"double"(n) = 2 n', '"double"(n) = 3 n')
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.states()["relation-ok"], ("review", "formula changed"))
        self.assertEqual(self.states()["double-def"][0], "verified")

    def test_reflow_keeps_review(self):
        self.edit("main.typ", '"double"(n) := n + n', '"double"(n)   :=\n  n+n')
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.states()["double-def"][0], "verified")

    def test_prose_edit_in_statement(self):
        self.edit("main.typ", "has the area of", "has twice the area of")
        self.check()
        self.assertEqual(self.states()["area-theorem"], ("review", "formula changed"))

    def test_definition_change_propagates(self):
        self.edit("rocq/Lib.v", "Definition double (n : nat) := n + n.",
                  "Definition double (n : nat) := (fun k => k) (n + n).")
        code, output = self.check()
        self.assertEqual(code, 1, output)
        states = self.states()
        for label in ("double-def", "double-even", "relation-ok"):
            self.assertEqual(states[label], ("review", "formal statement changed"), label)
        self.assertEqual(states["area-theorem"][0], "verified")
        # The changed definition is shown, with a diff, until a review accepts it.
        certificate = json.loads((self.fixture / "qedrift.json").read_text())
        double = certificate["definitions"]["Fixture.Lib.double"]
        self.assertNotEqual(double["accepted"]["fingerprint"], double["fingerprint"])
        self.assertEqual(certificate["entries"]["double-even"]["uses"][:2], ["Fixture.Lib.even", "Fixture.Lib.double"])
        code, output = run(self.fixture, "review", "--yes", "--by", "test", "double-def")
        self.assertIn("Fixture.Lib.double", output)
        self.assertIn("changed since accepted", output)
        self.assertIn("+:= fun n : nat => (fun k : nat => k) (n + n)", output)
        code, output = run(self.fixture, "review", "--yes", "--by", "test", "double-even")
        self.assertNotIn("changed since accepted", output)
        self.assertIn("Accepted before: even, double", output)

    def test_inductive_change_propagates(self):
        self.edit("rocq/Lib.v", "| rect (width height : nat).", "| rect (width height : nat) | dot.")
        self.edit("rocq/Lib.v", "rect w h => w * h end.", "rect w h => w * h | dot => 0 end.")
        self.check()
        self.assertEqual(self.states()["area-theorem"], ("review", "formal statement changed"))
        self.assertEqual(self.states()["double-def"][0], "verified")

    def test_proof_change_keeps_review(self):
        self.edit("rocq/Paper.v", "Proof. reflexivity. Qed.", "Proof. simpl. reflexivity. Qed.")
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.states()["area-theorem"][0], "verified")

    def test_admitted(self):
        self.edit("rocq/Paper.v", "Proof. unfold double. simpl. rewrite <- plus_n_O. reflexivity. Qed.",
                  "Proof. Admitted.")
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.states()["relation-ok"], ("unproved", "relies on Fixture.Paper.relation_ok"))

    def test_orphan(self):
        self.edit("main.typ", "<area-theorem>", "<area-thm>")
        code, output = self.check()
        self.assertEqual(code, 1)
        self.assertIn("Fixture.Paper.area_theorem: no label", output)
        self.assertNotIn("area-theorem", self.states())

    def test_allow_pending_only_waives_review(self):
        self.edit("main.typ", '"double"(n) = 2 n', '"double"(n) = 3 n')
        self.assertEqual(self.check("--allow-pending")[0], 0)
        self.edit("main.typ", "<area-theorem>", "<area-thm>")
        self.assertEqual(self.check("--allow-pending")[0], 1)

    def test_allow_pending_rejects_admitted(self):
        self.edit("rocq/Paper.v", "Proof. exact (even_double n). Qed.", "Admitted.")
        self.assertEqual(self.check("--allow-pending")[0], 1)

    def test_typst_upgrade_keeps_review(self):
        self.fake_upgrade()
        code, output = self.check()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.states()["double-def"][0], "verified")

    def test_macro_edit_during_upgrade_needs_review(self):
        self.edit("main.typ", '"double"(n) := n + n', '"double"(n) := n + #term')
        self.edit("main.typ", "#set math", "#let term = $n$\n#set math")
        self.assertEqual(run(self.fixture, "review", "--yes", "--by", "test")[0], 0)
        self.fake_upgrade()
        self.edit("main.typ", "#let term = $n$", "#let term = $n + 1$")
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.states()["double-def"], ("review", "formula changed"))

    def test_typst_upgrade_with_edit_needs_review(self):
        self.fake_upgrade()
        self.edit("main.typ", '"double"(n) := n + n', '"double"(n) := n + n + 0')
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.states()["double-def"], ("review", "formula changed"))

    def fake_upgrade(self):
        """Pretend the review was made with another Typst version."""
        path = self.fixture / "qedrift.json"
        certificate = json.loads(path.read_text())
        reviewed = certificate["entries"]["double-def"]["reviewed"]
        reviewed.update(typst="0.0.0")
        path.write_text(json.dumps(certificate))

    def test_rendered_equations(self):
        config = qedrift.Config.load(self.fixture / "qedrift.toml")
        rendered, error = qedrift.typst_rendered(config)
        self.assertIsNone(error)
        self.assertEqual(rendered["double-def"], "double(n) ≔ n + n")
        self.assertEqual(rendered["relation-ok"], "double(n) = 2n")
        self.assertNotIn("area-theorem", rendered)  # figures are shown as source only
        code, output = run(self.fixture, "review", "--all", "--yes", "--by", "test")
        self.assertIn("Rendered", output)
        self.assertIn("double(n) ≔ n + n", output)

    def test_frozen_detects_stale_certificate(self):
        self.edit("rocq/Lib.v", "Definition double (n : nat) := n + n.",
                  "Definition double (n : nat) := (fun k => k) (n + n).")
        code, output = self.check("--frozen", "--allow-pending")
        self.assertEqual(code, 1)
        self.assertIn("out of date", output)


def run(directory, *arguments):
    """Run the tool in-process; return (exit code, output)."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = qedrift.main(["-c", str(directory / "qedrift.toml"), *arguments])
        except SystemExit as exit:
            code = exit.code if isinstance(exit.code, int) else 1
            print(exit.code)
    return code, output.getvalue()


if __name__ == "__main__":
    unittest.main()
