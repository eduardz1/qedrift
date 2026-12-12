"""Terminal presentation: colors, syntax highlighting and the review frame.

Color is used when writing to a terminal, unless NO_COLOR is set; FORCE_COLOR
or `--color always` turn it on regardless. Syntax highlighting needs Pygments
(2.18 or later, for its Typst lexer); without it sources are shown plain.
"""
from __future__ import annotations

import os
import shutil
import sys

try:
    from pygments import highlight as _highlight
    from pygments.formatters import TerminalFormatter
    from pygments.lexers import get_lexer_by_name
except ImportError:  # optional: the tool works without it
    _highlight = None

# Aliases, not class names: recent Pygments renamed CoqLexer to RocqLexer.
LEXERS = {"typst": "typst", "rocq": "coq"}

CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "blue": "34",
         "cyan": "36", "grey": "90"}
STATE_COLORS = {"verified": "green", "review": "yellow", "unproved": "red", None: "grey"}


class Display:
    def __init__(self, mode: str = "auto", stream=None):
        self.stream = stream or sys.stdout
        if mode == "auto":
            if os.environ.get("NO_COLOR"):
                self.color = False
            elif os.environ.get("FORCE_COLOR"):
                self.color = True
            else:
                self.color = self.stream.isatty() and os.environ.get("TERM") != "dumb"
        else:
            self.color = mode == "always"
        self.width = min(shutil.get_terminal_size((100, 24)).columns, 120)

    def style(self, text: str, *styles: str) -> str:
        if not self.color or not styles:
            return text
        return f"\x1b[{';'.join(CODES[s] for s in styles)}m{text}\x1b[0m"

    def state(self, text: str, state: str | None) -> str:
        return self.style(text, STATE_COLORS[state])

    def highlight(self, source: str, language: str) -> list[str]:
        if not (self.color and _highlight):
            return source.splitlines()
        lexer = get_lexer_by_name(LEXERS[language], stripnl=False)
        return _highlight(source, lexer, TerminalFormatter(bg="dark")).rstrip("\n").splitlines()

    def rule(self, title: str = "", right: str = "", state: str | None = None) -> str:
        """── title ────── right ──, right colored by state."""
        left = f"── {title} " if title else ""
        tail = f" {right} ──" if right else "──"
        fill = "─" * max(self.width - len(left) - len(tail), 3)
        out = self.style("── ", "grey") + self.style(title, "bold") + " " if title else ""
        out += self.style(fill, "grey")
        if right:
            out += " " + self.state(right, state) + self.style(" ──", "grey")
        else:
            out += self.style("──", "grey")
        return out

    def code(self, source: str, language: str, first_line: int | None = None) -> str:
        """Source with a gutter, numbered from first_line when given."""
        lines = self.highlight(source, language)
        width = max(len(str(first_line + len(lines))) if first_line else 0, 4)
        gutter = []
        for index, line in enumerate(lines):
            number = str(first_line + index).rjust(width) if first_line else ""
            gutter.append(self.style(f"{number:>{width}} │ ", "grey") + line)
        return "\n".join(gutter)

    def formula(self, text: str) -> str:
        """Rendered equation text: bold letters bold on a terminal."""
        from proofmark.render import BOLD, END
        if self.color:
            text = text.replace(BOLD, "\x1b[1m").replace(END, "\x1b[22m")
        else:
            text = text.replace(BOLD, "").replace(END, "")
        gutter = self.style(f"{'':>4} │ ", "grey")
        return "\n".join(gutter + line for line in text.splitlines())

    def diff(self, lines: list[str]) -> str:
        out = []
        for line in lines:
            if line.startswith("+"):
                out.append(self.style(line, "green"))
            elif line.startswith("-"):
                out.append(self.style(line, "red"))
            elif line.startswith("@@"):
                out.append(self.style(line, "cyan"))
            else:
                out.append(self.style(line, "dim"))
        return "\n".join("    " + line for line in out)
