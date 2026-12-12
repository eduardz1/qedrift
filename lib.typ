// proofmark: margin marks linking displayed formulas and statements to
// machine-checked counterparts.
//
// The document never runs a prover. The `proofmark` command-line tool checks
// the formal side and writes a certificate (JSON). This package reads that
// certificate, recomputes a fingerprint of each labelled formula as it is
// typeset now, and draws one mark per linked element:
//
//   verified       proved, reviewed, and neither side changed since review
//   review         proved, but the formula or the formal statement changed
//                  since the last review (or was never reviewed)
//   unproved       the formal counterpart is missing, admitted or relies on
//                  an axiom outside the allowlist
//
// Without a prover (for instance on typst.app) the document compiles from the
// committed certificate. Editing a linked formula turns its mark to "review"
// immediately, because the fingerprint is computed by Typst itself.

#let _probe-label = <proofmark-probes>

// --- Fingerprints ----------------------------------------------------------

// Elements that only affect layout. Dropping them lets a formula be reflowed,
// re-indented or split over lines without invalidating its review.
#let _layout-only = ("space", "linebreak", "align-point", "parbreak")

#let _leaves(c) = {
  if type(c) == content and repr(c.func()) == "sequence" {
    c.children.map(_leaves).flatten()
  } else { (c,) }
}

/// A canonical string for content: element names and their fields, with
/// labels and layout-only elements removed and nested sequences flattened.
#let canonical(c) = {
  if type(c) == content {
    let name = repr(c.func())
    if name in _layout-only { return "" }
    if name == "sequence" {
      let parts = _leaves(c).map(canonical).filter(s => s != "")
      return if parts.len() == 1 { parts.first() } else { "[" + parts.join(",", default: "") + "]" }
    }
    let fields = c.fields()
    let _ = fields.remove("label", default: none)
    name + "(" + fields.keys().sorted().map(k => k + "=" + canonical(fields.at(k))).join(",", default: "") + ")"
  } else if type(c) == array {
    "(" + c.map(canonical).join(",", default: "") + ")"
  } else if type(c) == dictionary {
    "(" + c.keys().sorted().map(k => k + ":" + canonical(c.at(k))).join(",", default: "") + ")"
  } else { repr(c) }
}

// Two 31-bit polynomial hashes; ample for detecting edits (not adversarial).
#let _hash(s) = {
  let (a, b) = (7, 11)
  for x in array(bytes(s)) {
    a = calc.rem(a * 257 + x + 1, 2147483647)
    b = calc.rem(b * 263 + x + 1, 2147483629)
  }
  let hex(n) = { let h = str(n, base: 16); "0" * (8 - h.len()) + h }
  hex(a) + hex(b)
}

/// Fingerprint of a block equation or a figure, as stored in reviews.
#let fingerprint(element) = {
  if element.func() == math.equation {
    _hash(canonical(element.body))
  } else {
    // `caption` is absent, not none, on a figure that was never laid out.
    let caption = element.at("caption", default: none)
    if caption != none and caption.func() == figure.caption { caption = caption.body }
    _hash(canonical((element.body, caption)))
  }
}

// --- Collecting linkable elements ------------------------------------------

#let _excluded-kinds = (image, table, raw)

#let _linkable(kinds) = {
  let figures = if kinds == auto {
    query(figure).filter(f => f.kind not in _excluded-kinds)
  } else {
    query(figure).filter(f => f.kind in kinds)
  }
  (query(math.equation.where(block: true)) + figures).filter(e => e.has("label"))
}

#let _kind(element) = if element.func() == math.equation { "equation" } else {
  let k = element.kind
  if type(k) == str { k } else { repr(k) }
}

// --- Status ----------------------------------------------------------------

#let _entries(certificate) = if certificate == none { (:) } else {
  certificate.at("entries", default: (:))
}

/// Status of a linked element: none (not linked), "verified", "review",
/// "unproved". The detail explains a "review" or "unproved" status.
#let status(entry, live) = {
  if entry == none { return (none, none) }
  if not entry.at("proved", default: false) {
    let axioms = entry.at("axioms", default: ())
    return ("unproved", if axioms.len() > 0 { "relies on " + axioms.join(", ") } else { "not proved" })
  }
  let reviewed = entry.at("reviewed", default: none)
  if reviewed == none { return ("review", "never reviewed") }
  let formula = reviewed.formula != live
  let statement = reviewed.statement != entry.statement
  if formula and statement { return ("review", "formula and formal statement changed") }
  if formula { return ("review", "formula changed") }
  if statement { return ("review", "formal statement changed") }
  ("verified", none)
}

// --- Marks -----------------------------------------------------------------

#let palette = (
  verified: rgb("#1a7f37"),
  review: rgb("#bf8700"),
  unproved: rgb("#8c959f"),
)

/// A small circular mark; filled with a check when verified, outlined with a
/// check when awaiting review, and empty when unproved.
#let mark(state, size: 0.75em) = box(width: size, height: size, baseline: 0.12em, {
  let color = palette.at(state)
  let check(stroke) = curve(
    stroke: stroke,
    curve.move((size * 0.27, size * 0.52)),
    curve.line((size * 0.44, size * 0.69)),
    curve.line((size * 0.74, size * 0.33)),
  )
  if state == "verified" {
    place(circle(radius: size / 2, fill: color, stroke: none))
    place(check((paint: white, thickness: size * 0.14, cap: "round", join: "round")))
  } else if state == "review" {
    place(circle(radius: size / 2 - size * 0.05, stroke: color + size * 0.1))
    place(check((paint: color, thickness: size * 0.13, cap: "round", join: "round")))
  } else {
    place(circle(radius: size / 2 - size * 0.05, stroke: (paint: color, thickness: size * 0.1, dash: (size * 0.12, size * 0.1))))
  }
})

#let _url(link, entry) = {
  if link == none { return none }
  let source = entry.declarations.at(0, default: (:)).at("source", default: none)
  if source == none { return none }
  if type(link) == function { link(entry) } else { link + source }
}

// The page margin on `side` ("left" or "right") of physical page `number`.
#let _margin(side, number) = {
  let m = page.margin
  let resolve(v) = if type(v) == relative { v.ratio * page.width + v.length } else if type(v) == ratio { v * page.width } else { v }
  if m == auto { return calc.min(page.width, page.height) * 2.5 / 21 }
  if type(m) != dictionary { return resolve(m) }
  if side in m { return resolve(m.at(side)) }
  // Two-sided margins: odd pages have their inside margin on the binding side.
  let binding = if page.binding == auto { if text.dir == rtl { right } else { left } } else { page.binding }
  let inside-left = (binding == left) == calc.odd(number)
  let inside = if side == "left" { inside-left } else { not inside-left }
  resolve(m.at(if inside { "inside" } else { "outside" }, default: 2.5cm))
}

// Draw the marks of the current page; used as the page foreground.
#let _layer(certificate, kinds, side, gutter, size, link) = context {
  let entries = _entries(certificate)
  if entries.len() == 0 { return }
  let current = here().page()
  let size = size.to-absolute()
  let gutter = gutter.to-absolute()
  for element in _linkable(kinds) {
    let key = str(element.label)
    let entry = entries.at(key, default: none)
    if entry == none { continue }
    let position = element.location().position()
    if position.page != current { continue }
    let (state, _) = status(entry, fingerprint(element))
    // Center on single displays; align with the heading line of figures.
    let dy = if element.func() == math.equation {
      let height = measure(element).height
      position.y + calc.max(0pt, height / 2 - size / 2)
    } else { position.y + 0.1em }
    let dx = if side == "left" { _margin("left", current) - gutter - size } else { page.width - _margin("right", current) + gutter }
    // Stay on the page when the margin is narrower than the mark.
    let dx = calc.max(0pt, calc.min(dx, page.width - size))
    let symbol = mark(state, size: size)
    let url = _url(link, entry)
    place(top + left, dx: dx, dy: dy, if url == none { symbol } else { std.link(url, symbol) })
  }
}

// --- Summary ---------------------------------------------------------------

#let _labels = (
  verified: [verified],
  review: [needs review],
  unproved: [not proved],
)

/// A table of every labelled element: its status, formal declarations and
/// statements. Meant for drafts, so that collaborators without a prover can
/// read the formal statements next to the paper.
#let summary(certificate, kinds: auto, unlinked: false, title: [Formalization status]) = context {
  let entries = _entries(certificate)
  let rows = ()
  let counts = (verified: 0, review: 0, unproved: 0, unlinked: 0)
  for element in _linkable(kinds) {
    let key = str(element.label)
    let entry = entries.at(key, default: none)
    let (state, detail) = status(entry, fingerprint(element))
    if state == none {
      counts.unlinked += 1
      if not unlinked { continue }
    } else { counts.at(state) += 1 }
    let declarations = if entry == none { [—] } else {
      entry.declarations.map(d => {
        raw(d.name.split(".").last())
        linebreak()
        text(size: 0.85em, raw(d.statement, lang: none))
      }).join(v(0.4em))
    }
    rows += (
      ref(element.label),
      if state == none { [—] } else {
        let by = if entry.at("reviewed", default: none) != none { entry.reviewed.at("by", default: none) }
        let note = if detail != none { detail } else if by != none { [reviewed by #by] }
        box(mark(state)) + h(0.3em) + _labels.at(state) + if note != none { linebreak() + text(size: 0.85em, note) }
      },
      declarations,
    )
  }
  heading(numbering: none, title)
  par[
    #counts.verified verified, #counts.review awaiting review, #counts.unproved not proved, #counts.unlinked labelled elements without a formal counterpart.
    #if certificate != none and "prover" in certificate [ Checked with #certificate.prover#if "typst" in certificate [ and Typst #certificate.typst]. ]
  ]
  set text(size: 0.9em)
  table(
    columns: (auto, auto, 1fr),
    align: (left, left, left),
    stroke: none,
    table.hline(),
    table.header([*Element*], [*Status*], [*Formal counterpart*]),
    table.hline(stroke: 0.5pt),
    ..rows,
    table.hline(),
  )
}

#let _summary = summary

// --- Setup -----------------------------------------------------------------

/// Enable proofmark for a document.
///
/// - certificate: the dictionary written by the `proofmark` tool, typically
///   `json("proofmark.json")`; `none` disables marks.
/// - marks: draw marks in the margin (turn off for submission).
/// - kinds: figure kinds that can be linked (`auto`: all but image, table, raw).
/// - side, gutter, size: placement of the marks.
/// - link: base URL prepended to the declaration's source path, or a function
///   from the certificate entry to a URL, or `none`.
/// - summary: append `summary(certificate)` at the end of the document.
///
/// Note: marks are drawn in the page foreground, which this replaces.
#let _render = "proofmark-render" in sys.inputs

#let setup(
  certificate,
  marks: true,
  kinds: auto,
  side: "left",
  gutter: 0.6em,
  size: 0.75em,
  link: none,
  summary: false,
  body,
) = {
  set page(foreground: _layer(certificate, kinds, side, gutter, size, link)) if marks
  // For the command-line tool only (`--input proofmark-render`, HTML export):
  // tag labelled display equations so that their MathML can be found.
  // Never active in a normal compile.
  if _render {
    show math.equation.where(block: true): it => {
      if it.has("label") {
        html.elem("div", attrs: ("data-proofmark": str(it.label)), it)
      } else { it }
    }
    body
  } else {
    body
  }
  // One record for the command-line tool: every labelled linkable element
  // with its current fingerprint.
  context {
    let entries = _entries(certificate)
    let record = metadata(_linkable(kinds).map(e => {
      let live = fingerprint(e)
      (
        label: str(e.label),
        kind: _kind(e),
        fingerprint: live,
        status: status(entries.at(str(e.label), default: none), live).first(),
      )
    }))
    [#record#_probe-label]
  }
  if summary {
    pagebreak(weak: true)
    _summary(certificate, kinds: kinds)
  }
}
