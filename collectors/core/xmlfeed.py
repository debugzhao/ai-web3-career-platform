"""Safe parsing for the XML and RSS feeds some ATS vendors publish (Personio, Teamtailor)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

# Job feeds never need a DTD; refusing them rules out entity-expansion and external-entity tricks.
_DTD_RE = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


def parse_xml(text: str) -> ET.Element:
    """Parse an XML document, raising ValueError for malformed input or any DTD."""
    if _DTD_RE.search(text):
        raise ValueError("XML with a DTD or entity declaration is not accepted")
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"malformed XML: {exc}") from exc


def child_text(element: ET.Element, tag: str) -> str | None:
    """Stripped text of the first direct child named `tag`, or None when absent or empty."""
    child = element.find(tag)
    if child is None or child.text is None:
        return None
    value = child.text.strip()
    return value or None
