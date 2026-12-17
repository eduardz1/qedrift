#!/usr/bin/env python3
"""Keep the labelled formulas of a Typst document in step with formal proofs.

A labelled display or statement is linked to the declarations of the formal
development named after its label. This tool checks the formal side, computes
a fingerprint of each formal statement (including the definitions it unfolds
to), and records the result in a certificate that the Typst package reads. A
review records which formula fingerprint was compared with which statement
fingerprint. Editing either side invalidates the review until it is redone.

  check   build the proofs, refresh the certificate, report (exit 1 on problems)
  review  show pairs whose review is missing or stale and record a review
  status  report from the certificate and the document only (no prover)
  package install the matching Typst package (for example as @local)
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from qedrift import __version__
from qedrift import render
from qedrift.display import Display

FORMAT_VERSION = 1
PROBES = "query(<qedrift-probes>).map(m => m.value)"


# --- Configuration -----------------------------------------------------------

@dataclass
class Config:
    base: Path
    document: Path
    root: Path
    certificate: Path
    prover: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "Config":
        data = tomllib.loads(path.read_text())
        base = path.resolve().parent
        resolve = lambda key, default: (base / data.get(key, default)).resolve()
        provers = [name for name in ("rocq",) if name in data]
        if len(provers) != 1:
            raise SystemExit(f"{path}: configure exactly one prover section, such as [rocq]")
        prover = dict(data[provers[0]], backend=provers[0])
        return cls(base, resolve("document", "main.typ"), resolve("root", "."),
                   resolve("certificate", "qedrift.json"), prover)


def label_identifier(label: str) -> str:
    """The declaration name a label maps to."""
    return re.sub(r"[^A-Za-z0-9_']", "_", label)


# --- Typst side --------------------------------------------------------------

def typst_elements(config: Config) -> dict[str, dict]:
    """Labelled linkable elements with their current fingerprints."""
    if not config.certificate.exists():
        write_certificate(config, {"qedrift": FORMAT_VERSION, "entries": {}})
    result = subprocess.run(
        ["typst", "eval", "--root", str(config.root), "--in", str(config.document),
         PROBES, "--format", "json"],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"typst failed:\n{result.stderr}")
    records = json.loads(result.stdout)
    if not records:
        raise SystemExit(f"{config.document}: no qedrift record; apply "
                         "`#show: qedrift.setup.with(json(...))` in the document")
    elements = {}
    for record in records[-1]:
        elements.setdefault(record["label"], record)
    return elements


def typst_rendered(config: Config) -> tuple[dict[str, str], str | None]:
    """Linked display equations as text, from Typst's MathML; (texts, error)."""
    output = config.base / ".qedrift" / "render.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["typst", "compile", "--root", str(config.root), "--features", "html", "--format", "html",
         "--input", "qedrift-render=1", str(config.document), str(output)],
        capture_output=True, text=True)
    if result.returncode != 0:
        errors = [line for line in result.stderr.splitlines() if line.startswith("error")]
        return {}, errors[0] if errors else "typst failed"
    return render.from_html(output.read_text()), None


def typst_version() -> str:
    result = subprocess.run(["typst", "--version"], capture_output=True, text=True)
    match = re.search(r"\d+\.\d+\.\d+\S*", result.stdout)
    return match[0] if match else "unknown"


def typst_sources(config: Config) -> dict[str, tuple[str, int, str]]:
    """Source location and text of each label definition, for reviews."""
    sources = {}
    for path in sorted(config.base.rglob("*.typ")):
        lines = path.read_text().splitlines()
        for number, line in enumerate(lines):
            for label in re.findall(r"(?:^|[\]$)\s])<([\w:.\-]+)>\s*$", line):
                start = number
                if line.lstrip().startswith("$"):
                    # A display "$ ... $ <label>" opened by a line holding "$".
                    while start > 0 and lines[start - 1].strip() != "$" and number - start < 60:
                        start -= 1
                    start = max(start - 1, 0)
                elif line.lstrip().startswith("]"):
                    indent = len(line) - len(line.lstrip())
                    while start > 0 and number - start < 200:
                        start -= 1
                        candidate = lines[start]
                        if (candidate.lstrip().startswith("#")
                                and len(candidate) - len(candidate.lstrip()) <= indent):
                            break
                snippet = textwrap.dedent("\n".join(lines[start:number + 1]))
                relative = path.relative_to(config.root) if path.is_relative_to(config.root) else path
                sources.setdefault(label, (str(relative), number + 1, snippet))
    return sources


# --- Rocq backend ------------------------------------------------------------

KINDS = {"def": "Definition", "prf": "Theorem", "ind": "Inductive", "rec": "Record",
         "coind": "CoInductive", "corec": "CoFixpoint", "ax": "Axiom", "prfax": "Axiom",
         "defax": "Parameter", "inst": "Instance", "class": "Class", "scheme": "Scheme"}
KIND_NAMES = {"constant": "Definition", "inductive": "Inductive", "variable": "Variable"}
# Declarations that can be used by a statement but not linked to a label.
USED_KINDS = {**KINDS, "proj": "Projection"}
DESCRIBE = resources.files("qedrift") / "describe.v"
FINGERPRINT_FLAGS = "Set Printing All. Set Printing Fully Qualified."
READABLE_FLAGS = "Unset Printing All. Unset Printing Fully Qualified."


def glob_declarations(glob: str, source: bytes, kinds: dict[str, str] | None = None
                      ) -> list[tuple[str, str, int]]:
    """(kind, name, line) of the top-level declarations recorded in a .glob file."""
    kinds = KINDS if kinds is None else kinds
    found = []
    for line in glob.splitlines():
        match = re.fullmatch(r"(\w+) (\d+):\d+ \S+ ([\w']+)", line)
        if match and match[1] in kinds:
            found.append((kinds[match[1]], match[3], source[:int(match[2])].count(b"\n") + 1))
    return found


def parse_protocol(output: str) -> dict[str, dict]:
    """Records printed by describe.v, per section ("@@section <name>")."""
    sections: dict[str, dict] = {}
    section, record, text, body = sections.setdefault("", {}), None, None, None
    for line in output.splitlines():
        if line.startswith("- : Ltac2.Init.unit"):
            continue  # the value of an `Ltac2 Eval` command
        if text is not None:
            if line == "@@/text":
                (body if body is not None else record)["texts"].append("\n".join(text))
                text = None
            else:
                text.append(line)
            continue
        tag, _, value = line.partition(" ")
        if tag == "@@section":
            section = sections.setdefault(value, {})
        elif tag == "@@begin":
            record = section.setdefault(value, {"kind": None, "deps": [], "texts": [], "body": None, "names": []})
        elif tag == "@@body":
            record = section.setdefault(value, {"kind": None, "deps": [], "texts": [], "body": None, "names": []})
            body = record["body"] = {"deps": [], "texts": []}
        elif tag == "@@/body":
            body = None
        elif tag == "@@kind":
            record["kind"] = value
        elif tag in ("@@name", "@@constructor"):
            record["names"].append((tag[2:], value.rsplit(".", 1)[-1]))
        elif tag == "@@dep":
            (body if body is not None else record)["deps"].append(value)
        elif tag == "@@text":
            text = []
        elif tag == "@@missing":
            raise SystemExit(f"Rocq cannot find {value}")
        elif tag == "@@assumptions":
            record, body, text = section.setdefault(value, {"texts": []}), None, []
    return sections


def parse_assumptions(text: str) -> list[str]:
    """Names listed by Print Assumptions; fail loudly on an unknown format."""
    text = text.strip()
    if text == "Closed under the global context":
        return []
    names = re.findall(r"^([^\s:][^\s]*) :", text, re.M)
    if not names:
        raise SystemExit(f"cannot read Print Assumptions output:\n{text}")
    return names


def readable_text(record: dict) -> str:
    """A described declaration as shown to reviewers.

    A constant is its type, then `:= body` when transparent; an inductive type
    lists each type with its arity and its constructors with their types."""
    texts = record["texts"]
    if record["names"] and len(record["names"]) == len(texts):
        lines = []
        for (role, name), text in zip(record["names"], texts):
            prefix = f"{name} : " if role == "name" else f"| {name} : "
            lines.append(prefix + text.replace("\n", "\n" + " " * len(prefix)))
        return "\n".join(lines)
    text = "\n".join(texts)
    if record["body"]:
        text += "\n:= " + "\n".join(record["body"]["texts"])
    return text


def ident_list(name: str) -> str:
    return "[" + "; ".join("@" + part for part in name.split(".")) + "]"


class Rocq:
    def __init__(self, config: Config):
        options = config.prover
        self.config = config
        self.source = (config.base / options.get("directory", ".")).resolve()
        self.logical = options["logical-path"]
        self.modules = options.get("modules", ["Paper"])
        self.command = options.get("command", "rocq")
        allowed = options.get("allowed-axioms")
        self.allowed = set((config.base / allowed).read_text().split()) if allowed else set()
        self.build_dir = config.base / ".qedrift" / "rocq"
        # Vernacular run before queries: imports and scopes for readable statements.
        self.prelude = options.get("prelude", [])
        # Rocq processes run at once; Print Assumptions dominates and is split across them.
        self.jobs = max(1, int(options.get("jobs", min(os.cpu_count() or 1, 8))))
        self._queries = itertools.count()
        self._lock = threading.Lock()

    def version(self) -> str:
        output = subprocess.run([self.command, "--version"], capture_output=True, text=True)
        return output.stdout.splitlines()[0].strip() if output.returncode == 0 else self.command

    # Build ---------------------------------------------------------------

    def build(self) -> None:
        if shutil.which(self.command) is None:
            raise SystemExit(f"`{self.command}` not found: run inside the prover environment")
        self.build_dir.mkdir(parents=True, exist_ok=True)
        sources = sorted(p.relative_to(self.source) for p in self.source.rglob("*.v")
                         if ".qedrift" not in p.parts)
        for stale in self.build_dir.rglob("*.v"):
            if stale.relative_to(self.build_dir) not in sources and not stale.name.startswith("QEDriftQuery"):
                stale.unlink()
        for leftover in [*self.build_dir.glob("QEDriftQuery*"), *self.build_dir.glob(".QEDriftQuery*")]:
            leftover.unlink()
        for relative in sources:
            target = self.build_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or target.read_bytes() != (self.source / relative).read_bytes():
                shutil.copyfile(self.source / relative, target)
        dependencies = self._dependencies([str(s) for s in sources])
        for module in self._order(dependencies):
            vo = self.build_dir / (module + ".vo")
            inputs = [self.build_dir / (module + ".v")] + [self.build_dir / (d + ".vo") for d in dependencies[module]]
            if vo.exists() and all(i.stat().st_mtime <= vo.stat().st_mtime for i in inputs):
                continue
            print(f"rocq compile {module}.v", file=sys.stderr)
            self._run([self.command, "compile", "-Q", ".", self.logical, module + ".v"])

    def _dependencies(self, sources: list[str]) -> dict[str, list[str]]:
        output = self._run([self.command, "dep", "-Q", ".", self.logical, *sources])
        dependencies = {}
        for line in output.splitlines():
            targets, _, prerequisites = line.partition(":")
            first = targets.split()[0] if targets.split() else ""
            if first.endswith(".vo"):
                dependencies[first[:-3]] = [p[:-3] for p in prerequisites.split() if p.endswith(".vo")]
        return dependencies

    @staticmethod
    def _order(dependencies: dict[str, list[str]]) -> list[str]:
        order, visiting, done = [], set(), set()
        def visit(module):
            if module in done:
                return
            if module in visiting:
                raise SystemExit(f"dependency cycle at {module}")
            visiting.add(module)
            for dependency in dependencies.get(module, []):
                visit(dependency)
            done.add(module)
            order.append(module)
        for module in sorted(dependencies):
            visit(module)
        return order

    def _run(self, command: list[str]) -> str:
        result = subprocess.run(command, cwd=self.build_dir, capture_output=True, text=True)
        if result.returncode != 0:
            raise SystemExit(f"{' '.join(command)} failed:\n{result.stdout}{result.stderr}")
        return result.stdout

    # Queries ---------------------------------------------------------------

    def locations(self) -> dict[str, tuple[str, str]]:
        """Kind and source of every declaration of the development, by full name."""
        modules = [str(g.relative_to(self.build_dir).with_suffix("")).replace(os.sep, ".")
                   for g in self.build_dir.rglob("*.glob") if not g.name.startswith("QEDriftQuery")]
        return {d["name"]: (d["kind"], d["source"]) for d in self.declarations(modules, USED_KINDS)}

    def declarations(self, modules: list[str] | None = None, kinds: dict[str, str] | None = None) -> list[dict]:
        """Top-level declarations of the linked modules, read from .glob files."""
        found = []
        for module in self.modules if modules is None else modules:
            stem = module.replace(".", "/")
            glob = self.build_dir / (stem + ".glob")
            if not glob.exists():
                raise SystemExit(f"module {module} not found under {self.source}")
            path = self.source / (stem + ".v")
            if path.is_relative_to(self.config.root):
                path = path.relative_to(self.config.root)
            source = (self.build_dir / (stem + ".v")).read_bytes()
            for kind, short, line in glob_declarations(glob.read_text(), source, kinds):
                found.append({"name": f"{self.logical}.{module}.{short}", "short": short,
                              "kind": kind, "source": f"{path}#L{line}"})
        return found

    def _query(self, commands: list[str]) -> dict[str, dict]:
        header = [*self.prelude, f"From {self.logical} Require Import {' '.join(self.modules)}.",
                  DESCRIBE.read_text()]
        with self._lock:
            stem = f"QEDriftQuery{next(self._queries)}"
        query = self.build_dir / (stem + ".v")
        query.write_text("\n".join(header + commands) + "\n")
        try:
            return parse_protocol(self._run([self.command, "compile", "-Q", ".", self.logical, query.name]))
        finally:
            for output in [*self.build_dir.glob(stem + ".*"), self.build_dir / f".{stem}.aux"]:
                output.unlink(missing_ok=True)

    @staticmethod
    def _section(name: str) -> str:
        return f'Ltac2 Eval Message.print (Message.of_string "@@section {name}").'

    def describe(self, names: list[str]) -> dict[str, dict]:
        """Fingerprint text, dependencies, readable statement and assumptions.

        The fingerprint of a constant is its type, and its body when it is
        transparent; of an inductive type, its arity and constructor types.
        Terms are printed with all implicit arguments and fully qualified
        names. Dependencies are read from kernel terms and followed within the
        development's namespace, so changing a definition that a statement
        unfolds to changes the statement's fingerprint."""
        # Print Assumptions walks every proof a theorem depends on, the
        # standard library included, and takes most of the time: run it in
        # parallel processes while the descriptions are computed here.
        chunks = [names[i::self.jobs] for i in range(min(self.jobs, len(names)))]
        with ThreadPoolExecutor(max_workers=max(1, len(chunks))) as pool:
            pending = [pool.submit(self._assumptions, chunk) for chunk in chunks]
            described = self._descriptions(names)
            for future in pending:
                for name, axioms in future.result().items():
                    described[name]["axioms"] = axioms
        return described

    def _assumptions(self, names: list[str]) -> dict[str, list[str]]:
        commands = [self._section("assumptions"), "Set Printing Fully Qualified."]
        for name in names:
            commands += [f'Ltac2 Eval Message.print (Message.of_string "@@assumptions {name}").',
                         f"Print Assumptions {name}.",
                         'Ltac2 Eval Message.print (Message.of_string "@@/text").']
        section = self._query(commands).get("assumptions", {})
        return {name: parse_assumptions("\n".join(section[name]["texts"])) for name in names}

    def _descriptions(self, names: list[str]) -> dict[str, dict]:
        described, frontier = {}, list(names)
        while frontier:
            commands = []
            for section, flags in (("fingerprint", FINGERPRINT_FLAGS), ("readable", READABLE_FLAGS)):
                commands += [self._section(section), flags]
                for name in frontier:
                    commands += [f"Ltac2 Eval pm_describe {ident_list(name)}.",
                                 f"Fail Ltac2 Eval pm_body {ident_list(name)}."]
            sections = self._query(commands)
            records = sections.get("fingerprint", {})
            for name in frontier:
                record = records.get(name)
                if record is None:
                    raise SystemExit(f"no description of {name} from Rocq")
                body = record["body"]
                # In order of appearance (dict keys), so that reviews list them as read.
                deps = dict.fromkeys(record["deps"] + (body["deps"] if body else []))
                text = "\n".join([record["kind"], *record["texts"]] + ([":=", *body["texts"]] if body else []))
                described[name] = {
                    "kind": record["kind"],
                    "text": text,
                    "dependencies": [d for d in deps if d != name and d.startswith(self.logical + ".")],
                    "statement": readable_text(sections["readable"][name]),
                }
            frontier = sorted({d for n in described for d in described[n]["dependencies"]} - set(described))
        return described


# --- Certificate ---------------------------------------------------------------

def read_certificate(config: Config) -> dict:
    if not config.certificate.exists():
        return {"qedrift": FORMAT_VERSION, "entries": {}}
    return json.loads(config.certificate.read_text())


def render_certificate(certificate: dict) -> str:
    return json.dumps(certificate, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def write_certificate(config: Config, certificate: dict) -> None:
    config.certificate.write_text(render_certificate(certificate))


def status(entry: dict | None, live: str | None) -> tuple[str | None, str | None]:
    """Mirror of `status` in the Typst package."""
    if entry is None:
        return None, None
    if not entry.get("proved"):
        axioms = entry.get("axioms", [])
        return "unproved", ("relies on " + ", ".join(axioms)) if axioms else "not proved"
    reviewed = entry.get("reviewed")
    if reviewed is None:
        return "review", "never reviewed"
    formula, statement = reviewed["formula"] != live, reviewed["statement"] != entry["statement"]
    if formula and statement:
        return "review", "formula and formal statement changed"
    if formula:
        return "review", "formula changed"
    if statement:
        return "review", "formal statement changed"
    return "verified", None


# --- Commands -------------------------------------------------------------------

SYMBOLS = {"verified": "✓", "review": "!", "unproved": "○", None: "·"}


def collect(config: Config) -> tuple[dict, dict, list[str], list[str]]:
    """Recompute the certificate. Returns it with the elements, orphans and notes."""
    # Typst and Rocq are independent until the declarations are grouped by
    # label: run them at the same time.
    backend = Rocq(config)
    with ThreadPoolExecutor(max_workers=2) as pool:
        typst = pool.submit(lambda: (typst_elements(config), typst_version()))
        backend.build()
        declarations = backend.declarations()
        described = backend.describe([d["name"] for d in declarations])
        locations = backend.locations()
        elements, version = typst.result()
    by_identifier = {}
    for label in elements:
        by_identifier.setdefault(label_identifier(label), []).append(label)
    clashes = [labels for labels in by_identifier.values() if len(labels) > 1]
    if clashes:
        raise SystemExit("labels mapping to the same declaration name: " +
                         "; ".join(", ".join(c) for c in clashes))

    groups, orphans = {}, []
    for declaration in declarations:
        base = declaration["short"].split("__")[0]
        if base in by_identifier:
            groups.setdefault(by_identifier[base][0], []).append(declaration)
        else:
            orphans.append(declaration["name"])

    old_certificate = read_certificate(config)
    previous = old_certificate.get("entries", {})
    linked = {d["name"] for ds in groups.values() for d in ds}
    entries, notes, used = {}, [], set()
    for label, declarations in sorted(groups.items()):
        # Breadth first, so that the names a statement mentions come first.
        order, pending = [], [d["name"] for d in declarations]
        while pending:
            name = pending.pop(0)
            if name not in order:
                order.append(name)
                pending += described[name]["dependencies"]
        closure = set(order)
        own = {d["name"] for d in declarations}
        # Constructors are shown with their inductive type.
        uses = [n for n in order if n not in own and described[n]["kind"] != "constructor"]
        used.update(n for n in uses if n not in linked)
        digest = hashlib.sha256("\n\n".join(f"{n}\n{described[n]['text']}" for n in sorted(closure)).encode())
        axioms = sorted({a for d in declarations for a in described[d["name"]]["axioms"]} - backend.allowed)
        entry = {
            "kind": elements[label]["kind"],
            "declarations": [{
                "name": d["name"], "kind": d["kind"],
                "source": d["source"],
                "statement": described[d["name"]]["statement"],
            } for d in declarations],
            "statement": digest.hexdigest()[:16],
            "uses": uses,
            "proved": not axioms,
            "axioms": axioms,
        }
        if "reviewed" in previous.get(label, {}):
            entry["reviewed"] = previous[label]["reviewed"]
        entries[label] = entry
    for label in sorted(set(previous) - set(entries)):
        if "reviewed" in previous[label]:
            notes.append(f"{label}: reviewed link removed (no declaration or no label any more)")
    # Definitions that linked statements use, each accepted once in a review
    # and shown again only when it changes.
    definitions = {}
    for name in sorted(used):
        kind, source = locations.get(name, (KIND_NAMES.get(described[name]["kind"], "Declaration"), None))
        definition = {"kind": kind, "statement": described[name]["statement"],
                      "fingerprint": hashlib.sha256(described[name]["text"].encode()).hexdigest()[:16]}
        if source:
            definition["source"] = source
        if kind == "Projection":  # shown as a field of its record
            records = [d for d in described[name]["dependencies"] if locations.get(d, ("",))[0] == "Record"]
            if records:
                definition["record"] = records[0]
        accepted = old_certificate.get("definitions", {}).get(name, {}).get("accepted")
        if accepted:
            definition["accepted"] = accepted
        definitions[name] = definition
    certificate = {"qedrift": FORMAT_VERSION, "prover": backend.version(), "typst": version,
                   "entries": entries, "definitions": definitions}
    return certificate, elements, orphans, notes


def report(certificate: dict, elements: dict, orphans: list[str], notes: list[str],
           display: Display | None = None, *, allow_pending: bool = False) -> bool:
    display = display or Display()
    entries = certificate.get("entries", {})
    counts = {"verified": 0, "review": 0, "unproved": 0, None: 0}
    for label, element in elements.items():
        state, detail = status(entries.get(label), element["fingerprint"])
        counts[state] += 1
        if state is not None:
            names = ", ".join(d["name"].rsplit(".", 1)[-1] for d in entries[label]["declarations"])
            print(f"  {display.state(SYMBOLS[state], state)} {label:<40} {names}"
                  + (display.style(f"  ({detail})", "dim") if detail else ""))
    for label in sorted(set(entries) - set(elements)):
        print(f"  ? {label:<40} label not found in the document")
    for name in orphans:
        print(f"  {display.style('✗', 'red')} {name}: no label `{name.rsplit('.', 1)[-1].split('__')[0]}` in the document")
    for note in notes:
        print(f"  note: {note}")
    print(f"{counts['verified']} verified, {counts['review']} to review, {counts['unproved']} not proved, "
          f"{counts[None]} labelled elements unlinked, {len(orphans)} orphan declarations")
    return ((allow_pending or not counts["review"]) and not counts["unproved"]
            and not orphans and not (set(entries) - set(elements)))


def command_check(config: Config, arguments) -> int:
    certificate, elements, orphans, notes = collect(config)
    ok = report(certificate, elements, orphans, notes, Display(arguments.color),
                allow_pending=arguments.allow_pending)
    rendered = render_certificate(certificate)
    current = config.certificate.read_text() if config.certificate.exists() else ""
    if arguments.frozen:
        if rendered != current:
            print(f"{config.certificate.name} is out of date: run `qedrift check`")
            return 1
    elif rendered != current:
        config.certificate.write_text(rendered)
        print(f"updated {config.certificate.name}")
    return 0 if ok else 1


def command_status(config: Config, arguments) -> int:
    certificate = read_certificate(config)
    print(f"from {config.certificate.name} ({certificate.get('prover', 'never checked')}); "
          "formal statements as of the last check")
    elements = typst_elements(config)
    ok = report(certificate, elements, [], [], Display(arguments.color))
    disagreements = [label for label, element in elements.items()
                     if element.get("status") != status(certificate.get("entries", {}).get(label),
                                                        element["fingerprint"])[0]]
    for label in disagreements:
        print(f"  document and tool disagree on {label}")
    return 0 if ok and not disagreements else 1


def reviewer() -> str:
    result = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True)
    return result.stdout.strip() or os.environ.get("USER", "unknown")


def show_diff(display: Display, title: str, old: str | None, new: str) -> None:
    if old is None or old == new:
        return
    print(display.style(f"  {title}: changes since the last review", "bold"))
    print(display.diff(list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2))[2:]))


def location(config: Config, path: str, line: int) -> str:
    """path:line relative to the working directory, which terminals and editors link."""
    absolute = config.root / path
    try:
        path = os.path.relpath(absolute)
    except ValueError:  # another drive on Windows
        path = str(absolute)
    return f"{path}:{line}"


def show_uses(config: Config, display: Display, certificate: dict, entry: dict) -> list[str]:
    """Print the definitions entry uses that were not accepted as they are now.

    Returns their names: accepting the entry accepts them."""
    definitions = certificate.get("definitions", {})
    owner = {d["name"]: label for label, e in certificate["entries"].items() for d in e["declarations"]}
    shown, known, linked = [], [], []
    fields = {}
    for name, definition in definitions.items():
        if "record" in definition:
            fields.setdefault(definition["record"], []).append(name)
    for name in entry.get("uses", []):
        if name in owner:
            linked.append(name)
            continue
        definition = definitions.get(name)
        if definition is None:
            continue
        accepted = definition.get("accepted")
        if accepted and accepted["fingerprint"] == definition["fingerprint"]:
            known.append(name)
        else:
            shown.append(name)
    # Fields are shown with their record when it is shown too.
    folded = {f for r in shown for f in fields.get(r, []) if f in shown}
    if shown:
        print(display.style(f"  Uses ({len(shown) - len(folded)} not accepted yet)", "bold"))
    for name in shown:
        if name in folded:
            continue
        definition = definitions[name]
        source, _, number = definition.get("source", "").rpartition("#L")
        where = display.style(location(config, source, int(number)), "dim") if source else ""
        accepted = definition.get("accepted")
        change = display.style("  changed since accepted", "yellow") if accepted else ""
        print(f"  {definition['kind']}  {name}  {where}{change}")
        text = definition["statement"]
        if definition["kind"] not in ("Inductive", "Record", "CoInductive", "Class"):
            prefix = name.rsplit(".", 1)[-1] + " : "
            kind_text, sep, body = text.partition("\n:= ")
            text = prefix + kind_text.replace("\n", "\n" + " " * len(prefix)) + sep + body
        own = [f for f in fields.get(name, []) if f in folded]
        if own:
            text += "\nfields: " + ", ".join(f.rsplit(".", 1)[-1] for f in own)
        print(display.code(text, "rocq"))
        if accepted:
            show_diff(display, name.rsplit(".", 1)[-1], accepted["statement"], definition["statement"])
    if linked:
        marks = ", ".join(f"{name.rsplit('.', 1)[-1]} ({owner[name]})" for name in linked)
        print(display.style("  Linked, reviewed with their own labels: ", "dim") + marks)
    if known:
        print(display.style("  Accepted before: " + ", ".join(n.rsplit(".", 1)[-1] for n in known), "dim"))
    return shown


def command_review(config: Config, arguments) -> int:
    display = Display(arguments.color)
    # Equations as text, for reading along the source: from Typst's HTML
    # export, run while the proofs are checked. Display only.
    with ThreadPoolExecutor(max_workers=1) as pool:
        rendering = pool.submit(typst_rendered, config)
        certificate, elements, orphans, notes = collect(config)
        rendered, render_error = rendering.result()
    if render_error:
        print(display.style(f"(equations not rendered: {render_error})", "dim"))
    entries, sources = certificate["entries"], typst_sources(config)
    labels = arguments.labels or [
        label for label, entry in entries.items()
        if arguments.all or status(entry, elements[label]["fingerprint"])[0] == "review"]
    by = arguments.by or reviewer()
    for label in labels:
        if label not in entries:
            print(f"{label}: not linked")
            continue
        entry, live = entries[label], elements[label]["fingerprint"]
        path, line, snippet = sources.get(label, ("?", 0, "(source not found)"))
        # The recorded text keeps its format, so diffs against old reviews stay meaningful.
        statement = "\n\n".join(f"{d['kind']} {d['name']}  [{d['source']}]\n{d['statement']}"
                                for d in entry["declarations"])
        state, detail = status(entry, live)
        print()
        print(display.rule(f"{label}", detail or state, state))
        first = line - snippet.count("\n") if line else None
        print(display.style("  Typst  ", "bold") + location(config, path, first or 0))
        print(display.code(snippet, "typst", first))
        if label in rendered:
            print(display.style("  Rendered", "bold"))
            print(display.formula(rendered[label]))
        for declaration in entry["declarations"]:
            source, _, number = declaration["source"].rpartition("#L")
            print(display.style(f"  {declaration['kind']}  ", "bold") + declaration["name"] + "  " +
                  display.style(location(config, source, int(number or 0)), "dim"))
            print(display.code(declaration["statement"], "rocq"))
        uses = show_uses(config, display, certificate, entry)
        old = entry.get("reviewed", {})
        show_diff(display, "Typst", old.get("formula_source"), snippet)
        show_diff(display, "Rocq", old.get("statement_text"), statement)
        if not entry["proved"]:
            print(display.style(f"  not proved: {', '.join(entry['axioms'])}", "red"))
        print(display.rule())
        prompt = (f"{display.style('y', 'green', 'bold')} accept   {display.style('n', 'yellow', 'bold')} skip   "
                  f"{display.style('q', 'red', 'bold')} quit   > ")
        answer = "y" if arguments.yes else input(prompt).strip().lower()
        if answer == "q":
            break
        if answer == "y":
            entry["reviewed"] = {"formula": live, "statement": entry["statement"], "by": by,
                                 "typst": certificate["typst"],
                                 "formula_source": snippet, "statement_text": statement}
            for name in uses:
                definition = certificate["definitions"][name]
                definition["accepted"] = {"fingerprint": definition["fingerprint"],
                                          "statement": definition["statement"], "by": by}
    write_certificate(config, certificate)
    print()
    return 0 if report(certificate, elements, orphans, notes, display) else 1


# The Typst package, bundled at the same version as the tool (symbolic links
# to the repository root in a source tree, copies in a wheel).
TYPST_PACKAGE = resources.files("qedrift") / "typst"


def typst_package_path() -> Path:
    """Where Typst looks for package namespaces such as `local`.

    TYPST_PACKAGE_PATH (as for `typst --package-path`), else Typst's
    platform data directory.
    """
    if custom := os.environ.get("TYPST_PACKAGE_PATH"):
        return Path(custom)
    if sys.platform == "win32":
        data = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        data = Path.home() / "Library" / "Application Support"
    else:
        data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data / "typst" / "packages"


def command_package(arguments) -> int:
    target = arguments.target
    namespace = target[1:] if target.startswith("@") else None
    if namespace not in (None, "local"):
        raise SystemExit(f"{target}: use @local or a directory")
    root = typst_package_path() / namespace if namespace else Path(target)
    manifest = tomllib.loads((TYPST_PACKAGE / "typst.toml").read_text())["package"]
    name, version = manifest["name"], manifest["version"]
    destination = root / name / version
    if destination.exists():
        if not (destination / "typst.toml").is_file():
            raise SystemExit(f"{destination} exists and is not a Typst package; not replacing it")
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for item in TYPST_PACKAGE.iterdir():
        if item.is_file():
            (destination / item.name).write_bytes(item.read_bytes())
    print(f"installed {name} {version} in {destination}")
    if namespace:
        print(f'import it with: #import "@{namespace}/{name}:{version}" as {name}')
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="qedrift", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-c", "--config", type=Path, default=Path("qedrift.toml"))
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--color", choices=["auto", "always", "never"], default="auto",
                        help="color and syntax highlighting (default: when writing to a terminal)")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="build, refresh the certificate and report")
    check.add_argument("--frozen", action="store_true", help="fail if the certificate is out of date (CI)")
    check.add_argument("--allow-pending", action="store_true", help="exit 0 even if reviews are pending")
    review = commands.add_parser("review", help="review changed or new links")
    review.add_argument("labels", nargs="*", help="labels to review (default: all pending)")
    review.add_argument("--all", action="store_true", help="review every linked label")
    review.add_argument("--yes", action="store_true", help="accept without prompting")
    review.add_argument("--by", help="reviewer name (default: git user.name)")
    commands.add_parser("status", help="report without running the prover")
    package = commands.add_parser("package", help="install the Typst package of this version")
    package.add_argument("target", help="@local (Typst's local packages) or a directory")
    arguments = parser.parse_args(argv)
    if arguments.command == "package":
        return command_package(arguments)
    config = Config.load(arguments.config)
    handler = {"check": command_check, "review": command_review, "status": command_status}
    return handler[arguments.command](config, arguments)


if __name__ == "__main__":
    sys.exit(main())
