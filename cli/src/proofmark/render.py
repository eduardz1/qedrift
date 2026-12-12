"""Display equations as one-line text, from Typst's MathML (HTML export).

The Typst package tags labelled display equations with
`<div data-proofmark="label">` when compiled with `--input proofmark-render`
for HTML. Each tagged <math> element is written linearly: fractions as
`a / b`, scripts as `x_i` and `x^T`, accents as combining marks, aligned
equations one row per line. The result is shown to reviewers only; it is
never part of a fingerprint.

There are no symbol tables. Spacing, fences and accents follow the MathML
structure, the attributes Typst writes (`form`, `lspace`, `rspace`) and the
Unicode character database shipped with Python (general categories, names,
compatibility decompositions).
"""
from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser

BOLD, END = "\x01", "\x02"   # around bold letters; the display makes them bold
SEPARATE = "\x03"            # after a script: a space unless punctuation follows
MARKERS = BOLD + END + SEPARATE
SYMMETRIC_FENCES = "|‖"      # fences that open and close with the same character


class Node:
    def __init__(self, tag: str, attrs: dict):
        self.tag, self.attrs, self.children = tag, attrs, []

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def elements(self) -> list[Node]:
        return [c for c in self.children if isinstance(c, Node)]


class _Tagged(HTMLParser):
    """Collect the <math> trees inside <div data-proofmark=...>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found: dict[str, Node] = {}
        self.stack: list[Node] = []
        self.label: str | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div" and "data-proofmark" in attrs:
            self.label, self.stack = attrs["data-proofmark"], []
            return
        if self.label is None:
            return
        node = Node(tag, attrs)
        if self.stack:
            self.stack[-1].children.append(node)
        elif tag == "math":
            self.found.setdefault(self.label, node)
        else:
            return
        self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.label is None:
            return
        if self.stack and self.stack[-1].tag == tag:
            self.stack.pop()
            if not self.stack:
                self.label = None
        elif tag == "div" and not self.stack:
            self.label = None

    def handle_data(self, data):
        if self.label is not None and self.stack:
            self.stack[-1].children.append(data)


def parse(html: str) -> dict[str, Node]:
    parser = _Tagged()
    parser.feed(html)
    parser.close()
    return parser.found


# --- Characters ----------------------------------------------------------------

def category(character: str) -> str:
    return unicodedata.category(character)


def letter(character: str) -> str:
    """A styled mathematical letter as a plain one, bold kept as markers.

    Styles that change the meaning (script, fraktur, double-struck) are kept;
    italic, bold, sans-serif and monospace are presentation."""
    name = unicodedata.name(character, "")
    if name.startswith("VARIATION SELECTOR"):
        return ""
    if not unicodedata.decomposition(character).startswith("<font>"):
        return character
    if any(style in name for style in ("SCRIPT", "FRAKTUR", "BLACK-LETTER", "DOUBLE-STRUCK")):
        plain = character
    else:
        plain = unicodedata.normalize("NFKC", character)
    return BOLD + plain + END if "BOLD" in name else plain


def letters(text: str) -> str:
    return "".join(letter(c) for c in text).replace(END + BOLD, "")


def visible(text: str) -> str:
    return "".join(c for c in text if c not in MARKERS)


def mark_name(mark: str) -> str:
    """COMBINING CIRCUMFLEX ACCENT -> circumflex accent."""
    return unicodedata.name(mark, "accent").lower().removeprefix("combining ")


def is_word(text: str) -> bool:
    """Letters, digits and combining marks only: `ij`, `asm`, an accented letter; not `N_q`."""
    plain = visible(text)
    return bool(plain) and all(category(c)[0] in "LNM" for c in plain)


def is_operator(text: str) -> bool:
    plain = visible(text)
    return bool(plain) and all(category(c) == "Sm" for c in plain)


def is_punctuation(text: str) -> bool:
    plain = visible(text).strip()
    return bool(plain) and all(category(c) == "Po" for c in plain)


# --- Linear form ---------------------------------------------------------------

def separate(text: str) -> str:
    """Resolve script separators: a space before a following term, else nothing."""
    out = []
    for index, character in enumerate(text):
        if character != SEPARATE:
            out.append(character)
            continue
        following = visible(text[index + 1:])[:1]
        if following and category(following) not in ("Zs", "Po", "Pe", "Pf"):
            out.append(" ")
    return re.sub(" {2,}", " ", "".join(out))


def _outside(text: str) -> str:
    """Characters outside any bracket or symmetric fence."""
    out, depth, fence = [], 0, None
    for character in text:
        kind = category(character)
        if kind == "Ps":
            depth += 1
        elif kind == "Pe":
            depth -= 1
        elif character in SYMMETRIC_FENCES and depth == 0:
            fence = None if fence == character else (fence or character)
        elif depth == 0 and fence is None:
            out.append(character)
    return "".join(out)


def enclosed(text: str) -> bool:
    """Whether text is one bracketed group: `(a, b)` but not `(a)(b)`."""
    if not text or category(text[0]) != "Ps" or category(text[-1]) != "Pe":
        return False
    depth = 0
    for index, character in enumerate(text):
        depth += {"Ps": 1, "Pe": -1}.get(category(character), 0)
        if depth == 0 and index < len(text) - 1:
            return False
    return True


def group(text: str, script: bool = False) -> str:
    """Text as an operand: parenthesized unless a single term.

    Scripts accept a plain word (`_ij`, `^T`) or a bracketed group; fractions
    also accept a fenced or applied term (`‖S‖_F`, `fl(x)`)."""
    text = separate(text).strip()
    plain = visible(text)
    if not plain or is_word(text) or enclosed(plain):
        return text
    if not script and all(category(c)[0] in "LNM" or c in "_^'′″" for c in _outside(plain)):
        return text
    return f"({text})"


def operator(node: Node, previous: Node | None = None, fence: bool = False) -> str:
    """An <mo>: spaced when it is a binary operator or a relation, unless it
    is unary (first in its row, or after an operator or opening bracket)."""
    text = letters(node.text())
    plain = visible(text)
    if fence or not plain:
        return text
    right = node.attrs.get("rspace") != "0em"
    if is_punctuation(text):  # , ; and the like
        return text + (" " if right and plain in ",;" else "")
    form = node.attrs.get("form")
    if form in ("prefix", "postfix") or not is_operator(text):
        return text
    if form != "infix" and (previous is None or previous.tag == "mo" and (
            is_operator(previous.text()) or is_punctuation(previous.text())
            or category(visible(previous.text()).strip()[-1:] or " ") == "Ps")):
        return text  # unary: −x, (−1)
    left = node.attrs.get("lspace") != "0em"
    return (" " if left else "") + text + (" " if right else "")


def mark_of(node: Node) -> str | None:
    """The character of an under- or over-mark (accent, brace, line), if node is one."""
    if node.tag != "mo":
        return None
    text = visible(node.text()).strip()
    if len(text) == 1 and category(text)[0] in "MSP":
        return text
    return None


def marked(base: str, mark: str, note: str | None = None) -> str:
    """One letter followed by a combining accent; otherwise the mark's Unicode
    name: `circumflex accent(AB)`, `bottom curly bracket(content, annotation)`."""
    base = separate(base).strip()
    if note is None and category(mark) == "Mn" and len(visible(base)) == 1:
        return base + mark
    args = base if note is None else f"{base}, {separate(note).strip()}"
    return f"{mark_name(mark)}({args})"


def scripted(base: Node, below: str | None, above: str | None) -> str:
    out = linear(base).strip()
    if below is not None:
        out += "_" + group(below, script=True)
    if above is not None:
        out += "^" + group(above, script=True)
    # An operator carrying limits (sum, product, lim, op(...)) is followed by its operand.
    return out + (" " if base.tag == "mo" else SEPARATE)


def under_over(node: Node) -> str:
    """munder, mover, munderover: accents, braces with annotations, or limits."""
    kids = node.elements()
    base, scripts = kids[0], kids[1:]
    if len(kids) == 2 and base.tag != "mo":
        inner = base.elements()
        # An annotated brace: a mark under (over) the content, then the annotation.
        if base.tag in ("munder", "mover") and len(inner) == 2 and mark_of(scripts[0]) is None:
            brace = mark_of(inner[1])
            if brace is not None and category(brace) != "Mn":
                return marked(linear(inner[0]), brace, linear(scripts[0]))
        mark = mark_of(scripts[0])
        if mark is not None:
            return marked(linear(base), mark)
    if node.tag == "munder":
        return scripted(base, linear(scripts[0]), None)
    if node.tag == "mover":
        return scripted(base, None, linear(scripts[0]))
    return scripted(base, linear(scripts[0]), linear(scripts[1]))


def linear(node: Node | str) -> str:
    if isinstance(node, str):
        return letters(node)
    tag, kids = node.tag, node.elements()
    if tag in ("mi", "mn", "ms", "mtext"):
        return letters(node.text())
    if tag == "mo":
        return operator(node)
    if tag == "mspace":
        return " "
    if tag == "mphantom":
        return ""
    if tag == "mfrac" and len(kids) == 2:
        return f"{group(linear(kids[0]))} / {group(linear(kids[1]))}"
    if tag == "msqrt":
        return "√" + group(row(kids))
    if tag == "mroot" and len(kids) == 2:
        return f"root({separate(linear(kids[1])).strip()}, {separate(linear(kids[0])).strip()})"
    if tag == "msub" and len(kids) == 2:
        return scripted(kids[0], linear(kids[1]), None)
    if tag == "msup" and len(kids) == 2:
        return scripted(kids[0], None, linear(kids[1]))
    if tag == "msubsup" and len(kids) == 3:
        return scripted(kids[0], linear(kids[1]), linear(kids[2]))
    if (tag in ("munder", "mover") and len(kids) == 2) or (tag == "munderover" and len(kids) == 3):
        return under_over(node)
    if tag == "mtable":
        rows = [[separate(row(cell.elements())).strip() for cell in line.elements()] for line in kids]
        # Classes written by Typst: aligned and multi-line equations, cases.
        classes = set(node.attrs.get("class", "").split())
        if {"multiline-equation", "aligned", "cases"} & classes:
            return "\n".join(" ".join(cell for cell in cells if cell) for cells in rows)
        return "; ".join(", ".join(cells) for cells in rows)
    return row(kids)


def row(kids: list[Node]) -> str:
    """Juxtaposed terms. A row that opens and closes with brackets (or the same
    bar) is fenced by them; a fraction next to another term is parenthesized;
    an operator drops the separator a script left before it."""
    parts: list[str] = []
    ends = [visible(k.text()).strip() if k.tag == "mo" else "" for k in (kids[:1] + kids[-1:])]
    fenced = len(kids) >= 2 and all(ends) and (
        category(ends[0][0]) == "Ps" and category(ends[1][-1]) == "Pe"
        or ends[0] in SYMMETRIC_FENCES and ends[0] == ends[1])
    for index, kid in enumerate(kids):
        fence = fenced and index in (0, len(kids) - 1)
        text = operator(kid, kids[index - 1] if index else None, fence) if kid.tag == "mo" else linear(kid)
        if kid.tag == "mfrac":
            neighbours = [kids[i] for i in (index - 1, index + 1) if 0 <= i < len(kids)]
            if any(not (k.tag == "mo" and (is_operator(k.text()) or is_punctuation(k.text())))
                   and not is_punctuation(k.text()) for k in neighbours):
                text = f"({text})"
        if kid.tag == "mo" and parts:
            parts[-1] = parts[-1].rstrip(SEPARATE)
        parts.append(text)
    return "".join(parts)


def tidy(text: str) -> str:
    text = separate(text).replace(END + BOLD, "")
    lines = [re.sub(r" {2,}", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def equation(math: Node) -> str:
    return tidy(linear(math))


def from_html(html: str) -> dict[str, str]:
    out = {}
    for label, math in parse(html).items():
        try:
            out[label] = equation(math)
        except Exception:  # never let display fail a review
            continue
    return out
