"""DOCX placeholder replacement.

Ported from the legacy ``utils/doc_generator.py``. Word often splits a placeholder such as
``{{NAME}}`` across several runs; we merge run texts, find matches, write the replacement into the
first affected run (keeping its formatting) and trim the others.

Improvements over the legacy version: handles headers/footers and text boxes, resolves keys
case-insensitively through an alias map, and reports unresolved placeholders instead of silently
leaving them behind.
"""
import re
from collections.abc import Callable, Iterator
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

# Tolerates a single closing brace: the legacy Charvith relieving template contains "{{TO_DATE}".
PLACEHOLDER_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}?")


def _iter_paragraphs(doc) -> Iterator[Paragraph]:  # type: ignore[no-untyped-def]
    """Yield every paragraph: body, tables (nested), text boxes, headers and footers."""
    roots = [doc.element.body]
    for section in doc.sections:
        for part in (
            section.header, section.first_page_header, section.even_page_header,
            section.footer, section.first_page_footer, section.even_page_footer,
        ):
            if not part.is_linked_to_previous:  # avoid creating definitions as a side effect
                roots.append(part._element)
    for root in roots:
        for p in root.iter(qn("w:p")):
            yield Paragraph(p, None)  # type: ignore[arg-type]


def _replace_in_paragraph(paragraph: Paragraph, resolver: Callable[[str], str | None], unresolved: set[str]) -> None:
    runs = paragraph.runs
    if not runs:
        return
    merged = "".join(r.text for r in runs)
    if "{{" not in merged:
        return
    starts: list[int] = []
    pos = 0
    for r in runs:
        starts.append(pos)
        pos += len(r.text)

    def run_index(char_pos: int) -> int:
        idx = 0
        for i, s in enumerate(starts):
            if s <= char_pos:
                idx = i
        return idx

    for m in reversed(list(PLACEHOLDER_RE.finditer(merged))):
        value = resolver(m.group(1))
        if value is None:
            unresolved.add(m.group(1))
            continue
        first = run_index(m.start())
        last = run_index(m.end() - 1)
        if first == last:
            t = runs[first].text
            ls = m.start() - starts[first]
            runs[first].text = t[:ls] + value + t[ls + (m.end() - m.start()):]
        else:
            ls = m.start() - starts[first]
            le = m.end() - starts[last]
            runs[first].text = runs[first].text[:ls] + value
            for i in range(first + 1, last):
                runs[i].text = ""
            runs[last].text = runs[last].text[le:]
        # Offsets are stale after an edit but we process right-to-left, so earlier matches are unaffected.


def find_placeholders(template_path: Path) -> list[str]:
    """Return the distinct raw placeholder names found in a template (order of appearance)."""
    doc = Document(str(template_path))
    found: list[str] = []
    for p in _iter_paragraphs(doc):
        text = "".join(r.text for r in p.runs)
        for m in PLACEHOLDER_RE.finditer(text):
            if m.group(1) not in found:
                found.append(m.group(1))
    return found


def render_docx(template_path: Path, output_path: Path, resolver: Callable[[str], str | None]) -> set[str]:
    """Fill the template and save to ``output_path``. Returns placeholders that could not be resolved."""
    doc = Document(str(template_path))
    unresolved: set[str] = set()
    for p in _iter_paragraphs(doc):
        _replace_in_paragraph(p, resolver, unresolved)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return unresolved
