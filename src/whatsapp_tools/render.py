"""Terminal rendering helpers for the ``wa`` CLI.

Pure presentation: ellipsis truncation and width-aware table alignment. Kept
separate from ``cli`` so it can be unit tested without argument parsing or I/O.
"""

import shutil
from dataclasses import dataclass

_ELLIPSIS = "..."


def terminal_width(default: int = 80) -> int:
    return shutil.get_terminal_size((default, 24)).columns


def truncate(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= len(_ELLIPSIS):
        return _ELLIPSIS[:width]
    return text[: width - len(_ELLIPSIS)] + _ELLIPSIS


@dataclass(frozen=True)
class Cell:
    text: str


def render_table(
    headers: list[str], rows: list[list[Cell]], *, hyperlinks: bool = False
) -> list[str]:
    widths = [
        max(len(headers[index]), *(len(row[index].text) for row in rows)) if rows else len(header)
        for index, header in enumerate(headers)
    ]
    return [
        _render_row([Cell(header) for header in headers], widths),
        _render_row([Cell("-" * width) for width in widths], widths),
        *(_render_row(row, widths) for row in rows),
    ]


def _render_row(cells: list[Cell], widths: list[int]) -> str:
    rendered = []
    for cell, width in zip(cells, widths, strict=True):
        padding = " " * max(0, width - len(cell.text))
        rendered.append(cell.text + padding)
    return "  ".join(rendered).rstrip()
