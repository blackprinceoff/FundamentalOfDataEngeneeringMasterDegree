"""Рендер консольного виводу у PNG для звітів лабораторних робіт.

Скрипти лабораторних виконують реальні команди/запити, перехоплюють їхній
stdout і передають сюди — виходить відтворюваний «скріншот» терміналу
(темне тло, моноширинний шрифт, рядок із командою).
"""

from __future__ import annotations

from pathlib import Path
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

FONT = "DejaVu Sans Mono"          # вбудований у matplotlib, має кирилицю
BG = "#1e1e1e"
FG = "#d4d4d4"
CMD = "#4ec9b0"
TITLE_BG = "#3c3c3c"


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\t", "    ").replace("\r", "").split("\n"):
        if len(raw) <= width:
            lines.append(raw)
            continue
        indent = len(raw) - len(raw.lstrip())
        wrapped = textwrap.wrap(
            raw,
            width=width,
            subsequent_indent=" " * min(indent, 8),
            replace_whitespace=False,
            drop_whitespace=False,
        )
        lines.extend(wrapped or [""])
    return lines


def render(
    body: str,
    out_path: str | Path,
    *,
    title: str = "",
    command: str | None = None,
    max_chars: int = 118,
    font_size: float = 9.0,
) -> Path:
    """Зберігає текст `body` як PNG-«скріншот» терміналу."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lines = _wrap(body, max_chars)
    if command:
        lines = [f"$ {command}", ""] + lines

    n = max(len(lines), 3)
    line_h = font_size * 1.55 / 72          # висота рядка в дюймах
    char_w = font_size * 0.602 / 72         # ширина символу в дюймах
    fig_w = max_chars * char_w + 0.45
    fig_h = n * line_h + 0.55

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=150)
    fig.patch.set_facecolor(BG)

    # смужка заголовка вікна
    fig.patches.append(
        plt.Rectangle(
            (0, 1 - 0.34 / fig_h), 1, 0.34 / fig_h,
            transform=fig.transFigure, facecolor=TITLE_BG, edgecolor="none",
        )
    )
    fig.text(
        0.012, 1 - 0.24 / fig_h, title or out_path.name,
        color="#cccccc", fontsize=font_size, family=FONT, va="top", ha="left",
    )

    y_top = 1 - 0.46 / fig_h
    for i, line in enumerate(lines):
        color = CMD if (command and i == 0) else FG
        fig.text(
            0.012, y_top - i * line_h / fig_h, line,
            color=color, fontsize=font_size, family=FONT, va="top", ha="left",
        )

    fig.savefig(out_path, facecolor=BG)
    plt.close(fig)
    return out_path


def table(cols: list[str], rows: list[tuple], max_width: int = 40) -> str:
    """Текстова таблиця у стилі CLI (як вивід psql/DBeaver)."""
    cells = [
        [("NULL" if v is None else str(v))[:max_width] for v in row] for row in rows
    ]
    widths = [len(c) for c in cols]
    for row in cells:
        for i, v in enumerate(row):
            widths[i] = max(widths[i], len(v))
    header = " | ".join(c.ljust(widths[i]) for i, c in enumerate(cols))
    sep = "-+-".join("-" * w for w in widths)
    out = [" " + header, " " + sep]
    out += [" " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(row))
            for row in cells]
    out.append(f"({len(cells)} рядків)")
    return "\n".join(out)
