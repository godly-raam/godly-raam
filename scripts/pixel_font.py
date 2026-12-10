"""Deterministic 5x7 bitmap font rendered as crisp SVG <path> data.

GitHub strips <style> and @font-face from SVGs used in README.md, so text is
drawn as integer-aligned rectangles instead of real font glyphs.
"""

from __future__ import annotations

GLYPH_W = 5
GLYPH_H = 7

_RAW: dict[str, str] = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01110",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    ">": "10000 01000 00100 00010 00100 01000 10000",
    "<": "00001 00010 00100 01000 00100 00010 00001",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    ",": "00000 00000 00000 00000 01100 01100 01000",
    "·": "00000 00000 00000 01100 01100 00000 00000",
    ":": "00000 01100 01100 00000 01100 01100 00000",
    "(": "00010 00100 01000 01000 01000 00100 00010",
    ")": "01000 00100 00010 00010 00010 00100 01000",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    "_": "00000 00000 00000 00000 00000 00000 11111",
    "/": "00001 00010 00010 00100 01000 01000 10000",
    "$": "00100 01111 10100 01110 00101 11110 00100",
    "★": "00100 00100 11111 01110 01010 10001 00000",
    "Ō": "01110 00000 01110 10001 10001 10001 01110",
    "?": "01110 10001 00001 00010 00100 00000 00100",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    "=": "00000 11111 00000 00000 11111 00000 00000",
    "%": "10001 00010 00100 00100 01000 10001 00000",
    "'": "00100 00100 00000 00000 00000 00000 00000",
    '"': "01010 01010 00000 00000 00000 00000 00000",
    "#": "01010 11111 01010 01010 11111 01010 00000",
    "*": "00000 10101 01110 11111 01110 10101 00000",
    "+": "00000 00100 00100 11111 00100 00100 00000",
    "&": "01100 10010 10100 01000 10101 10010 01101",
    "|": "00100 00100 00100 00100 00100 00100 00100",
    ";": "00000 01100 01100 00000 01100 01100 01000",
    "[": "01110 01000 01000 01000 01000 01000 01110",
    "]": "01110 00010 00010 00010 00010 00010 01110",
    "@": "01110 10001 10111 10101 10110 10000 01110",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}

GLYPHS: dict[str, tuple[str, ...]] = {
    key: tuple(pattern.split()) for key, pattern in _RAW.items()
}

_FALLBACK = GLYPHS["?"]


def normalize(text: str) -> str:
    """Map lowercase and diacritics onto the supported bitmap glyphs."""
    out = []
    for ch in text:
        up = ch.upper()
        if up in GLYPHS:
            out.append(up)
        elif ch in ("\n", "\t"):
            out.append(" " if ch == "\t" else "\n")
        else:
            out.append("?")
    return "".join(out)


def advance(scale: int = 1, spacing: int = 1) -> int:
    return (GLYPH_W + spacing) * scale


def text_width(text: str, scale: int = 1, spacing: int = 1) -> int:
    """Width in pixels of the widest line of `text`."""
    if not text:
        return 0
    longest = max(len(line) for line in normalize(text).split("\n"))
    if longest == 0:
        return 0
    return longest * advance(scale, spacing) - spacing * scale


def fit(text: str, max_width: int, scale: int = 1, spacing: int = 1) -> str:
    """Truncate `text` with '..' so it fits inside max_width pixels."""
    text = normalize(text)
    if text_width(text, scale, spacing) <= max_width:
        return text
    while text and text_width(text + "..", scale, spacing) > max_width:
        text = text[:-1]
    return text.rstrip() + ".."


def wrap(text: str, max_width: int, scale: int = 1, spacing: int = 1,
         max_lines: int | None = None) -> list[str]:
    """Greedy word wrap in pixel units."""
    words = normalize(text).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if text_width(candidate, scale, spacing) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        while text_width(word, scale, spacing) > max_width:
            cut = len(word)
            while cut > 1 and text_width(word[:cut], scale, spacing) > max_width:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        current = word
    if current:
        lines.append(current)
    if not lines:
        return []
    if max_lines is not None and len(lines) > max_lines:
        head = lines[:max_lines]
        words = (head[-1] + " " + " ".join(lines[max_lines:])).split()
        while words and text_width(" ".join(words) + "..", scale,
                                  spacing) > max_width:
            words.pop()
        head[-1] = " ".join(words).rstrip(" ,.;:") + ".."
        lines = head
    return lines


def path(text: str, x: float, y: float, scale: int = 1, fill: str = "#ffffff",
         spacing: int = 1, anchor: str = "start", line_gap: int | None = None,
         opacity: float | None = None) -> str:
    """Return one <path> element that draws `text` with top-left at x, y."""
    text = normalize(text)
    step = advance(scale, spacing)
    gap = line_gap if line_gap is not None else (GLYPH_H + 3) * scale
    lines = text.split("\n")
    width = text_width(text, scale, spacing)
    offset = 0
    if anchor == "middle":
        offset = width // 2
    elif anchor == "end":
        offset = width

    pieces: list[str] = []
    for index, line in enumerate(lines):
        line_x = int(x) - offset
        line_y = int(y) + index * gap
        for col, ch in enumerate(line):
            glyph = GLYPHS.get(ch, _FALLBACK)
            base_x = line_x + col * step
            for row, bits in enumerate(glyph):
                cell = 0
                while cell < GLYPH_W:
                    if bits[cell] != "1":
                        cell += 1
                        continue
                    start = cell
                    while cell < GLYPH_W and bits[cell] == "1":
                        cell += 1
                    width = (cell - start) * scale
                    px = base_x + start * scale
                    py = line_y + row * scale
                    pieces.append(f"M{px} {py}h{width}v{scale}h-{width}z")
    if not pieces:
        return ""
    attrs = [f'd="{ "".join(pieces) }"', f'fill="{fill}"']
    if opacity is not None:
        attrs.append(f'fill-opacity="{opacity}"')
    attrs.append('shape-rendering="crispEdges"')
    return f"<path {' '.join(attrs)}/>"
