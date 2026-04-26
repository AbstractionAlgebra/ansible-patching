"""
Title:       angel.summary.table
Description: Aggregate Ansible callback that prints a per-host summary table
             after PLAY RECAP, with columns driven by set_stats keys.
Date:        2026-04
Author:      Michael Angel & Claude
"""

from __future__ import annotations

import re
import os
import sys

try:
    from ansible.plugins.callback import CallbackBase
    _HAVE_ANSIBLE = True
except ImportError:  # pragma: no cover — tests don't need Ansible
    class CallbackBase:  # type: ignore[no-redef]
        pass
    _HAVE_ANSIBLE = False

MAX_CELL_WIDTH = 50
MISSING = "\u2014"  # em dash


def render_value(value) -> str:
    """Convert a stats value to its display string."""
    if value is True:
        return "yes"
    if value is False:
        return "no"
    if value is None:
        return MISSING
    return str(value).replace("\n", " ")


def truncate(s: str, max_width: int = MAX_CELL_WIDTH) -> str:
    """Cap a string at max_width. Longer strings get 'xxx...' treatment."""
    if len(s) <= max_width:
        return s
    return s[: max_width - 3] + "..."


def derive_header(key: str) -> str:
    """Turn a set_stats key into a display header."""
    return truncate(key.replace("_", " ").title())


def is_integer_column(values: list) -> bool:
    """True iff every non-missing value in the column parses as an integer."""
    non_missing = [v for v in values if v != MISSING]
    if not non_missing:
        return False
    for v in non_missing:
        s = v.strip()
        if s.startswith("-"):
            s = s[1:]
        if not s.isdigit():
            return False
    return True


def format_row(cells: list, widths: list, aligns: list) -> str:
    """Render one pipe-delimited row. `aligns[i]` is 'l' or 'r'."""
    parts = []
    for cell, width, align in zip(cells, widths, aligns):
        if align == "r":
            parts.append(cell.rjust(width))
        else:
            parts.append(cell.ljust(width))
    return "| " + " | ".join(parts) + " |"


def make_rule(widths: list) -> str:
    """Render a horizontal rule matching the column widths used by format_row."""
    segments = ["-" * (w + 2) for w in widths]
    return "+" + "+".join(segments) + "+"


def render_table(headers: list, rows: list) -> list:
    """Render a table to a list of output lines.

    headers: list of header strings (pre-stringified).
    rows:    list of rows; each row is a list of cell strings,
             aligned positionally with headers.

    Returns the list of output lines (no trailing newline).
    Applies 50-char truncation to every cell and every header.
    Right-aligns columns where every non-missing value is an integer;
    left-aligns everything else.
    """
    if not headers:
        return []

    trunc_headers = [truncate(h) for h in headers]
    trunc_rows = [[truncate(c) for c in row] for row in rows]

    num_cols = len(trunc_headers)
    widths = []
    aligns = []
    for col_idx in range(num_cols):
        col_values = [row[col_idx] for row in trunc_rows]
        width = len(trunc_headers[col_idx])
        for v in col_values:
            if len(v) > width:
                width = len(v)
        widths.append(width)
        aligns.append("r" if is_integer_column(col_values) else "l")

    # Headers always left-aligned regardless of column data alignment.
    header_aligns = ["l"] * num_cols

    lines = [make_rule(widths), format_row(trunc_headers, widths, header_aligns), make_rule(widths)]
    for row in trunc_rows:
        lines.append(format_row(row, widths, aligns))
    lines.append(make_rule(widths))
    return lines


def parse_env_columns(raw):
    """Parse ANSIBLE_TABLE_COLUMNS. Returns list[str] or None (auto)."""
    if not raw:
        return None
    return [p.strip() for p in raw.split(",") if p.strip()]


def parse_env_headers(raw):
    """Parse ANSIBLE_TABLE_HEADERS as {key: display_name}."""
    if not raw:
        return {}
    out = {}
    for piece in raw.split(","):
        if "=" not in piece:
            continue
        k, v = piece.split("=", 1)
        k = k.strip()
        if k:
            out[k] = v
    return out


def resolve_columns(stats_custom: dict, env_cols, env_hdrs: dict) -> list:
    """Return ordered [(key, header)] for user columns.

    stats_custom: dict keyed by hostname -> dict of key->value.
                  A '_run' key (aggregate bucket) is ignored.
    env_cols: list from ANSIBLE_TABLE_COLUMNS (or None = auto).
    env_hdrs: dict from ANSIBLE_TABLE_HEADERS.
    """
    if env_cols is not None:
        keys = list(env_cols)
    else:
        seen = []
        for host, kv in stats_custom.items():
            if host == "_run":
                continue
            if not isinstance(kv, dict):
                continue
            for k in kv.keys():
                if k not in seen:
                    seen.append(k)
        keys = seen

    result = []
    for k in keys:
        header = env_hdrs.get(k, derive_header(k))
        result.append((k, header))
    return result


def compute_status(host, processed, failures, dark, changed) -> str:
    if host in dark:
        return "UNREACHABLE"
    if host in failures and failures.get(host, 0) > 0:
        return "FAILED"
    if changed.get(host, 0) > 0:
        return "CHANGED"
    return "OK"


def all_hostnames(stats_custom, processed, failures, dark, changed) -> list:
    names = set()
    for h in stats_custom.keys():
        if h != "_run":
            names.add(h)
    for d in (processed, failures, dark, changed):
        for h in d.keys():
            names.add(h)
    return sorted(names)


def build_rows(hostnames, stats_custom, column_keys,
               processed, failures, dark, changed) -> list:
    rows = []
    for host in hostnames:
        host_stats = stats_custom.get(host) or {}
        if not isinstance(host_stats, dict):
            host_stats = {}
        cells = [str(host).replace("\n", " ")]
        for key in column_keys:
            cells.append(render_value(host_stats.get(key)))
        cells.append(compute_status(host, processed, failures, dark, changed))
        rows.append(cells)
    return rows


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

_STATUS_COLORS = {
    "OK": "32",           # green
    "CHANGED": "36",      # cyan
    "FAILED": "31",       # red
    "UNREACHABLE": "33",  # yellow
}


def should_use_color(is_tty: bool, no_color: bool) -> bool:
    return bool(is_tty) and not bool(no_color)


def colorize_status(status: str, enabled: bool, text: str | None = None) -> str:
    """Wrap `text` (or `status` itself if `text` is None) in ANSI color codes
    keyed by `status`. Unknown status or disabled → returns the content unchanged.
    The `text` arg lets callers color pre-padded content while keeping the
    color lookup keyed off the raw status value.
    """
    content = status if text is None else text
    if not enabled:
        return content
    code = _STATUS_COLORS.get(status)
    if code is None:
        return content
    return f"\x1b[{code}m{content}\x1b[0m"


def strip_ansi(s: str) -> str:
    return _ANSI_RE.sub("", s)


def render_full(headers: list, rows: list, color_enabled: bool) -> list:
    """Render the table with ANSI colors on the Status column when enabled.

    Widths and layout match render_table exactly. When color_enabled is True,
    the final (Status) cell of each data row has ANSI codes wrapped around
    the padded cell text, so borders and other columns stay uncolored.
    """
    plain = render_table(headers, rows)
    if not color_enabled or not rows:
        return plain

    # Find the Status column (always last) width from the rule line.
    # plain[0] is the top rule: "+---+---+---+". Column widths are segment lengths minus 2 ('-'*(w+2)).
    segments = plain[0].strip("+").split("+")
    widths = [len(s) - 2 for s in segments]
    status_width = widths[-1]

    # Data rows are plain[3 : 3+len(rows)].
    out = list(plain)
    for i, row in enumerate(rows):
        line_idx = 3 + i
        status_text = row[-1]
        padded = status_text.ljust(status_width)
        colored = colorize_status(status_text, True, text=padded)
        if colored == padded:
            continue  # unknown status — colorize_status returned content unchanged
        line = out[line_idx]
        cell_block = " " + padded + " |"
        if not line.endswith(cell_block):
            # Structural invariant violated — bail on coloring this row rather
            # than corrupt the output. Row stays uncolored.
            continue
        new_cell_block = " " + colored + " |"
        out[line_idx] = line[: -len(cell_block)] + new_cell_block
    return out


def write_log_file(path: str, text: str, warn) -> None:
    """Write `text` (ANSI-stripped) to `path`. On error, call warn(msg) and return."""
    try:
        clean = strip_ansi(text)
        if not clean.endswith("\n"):
            clean += "\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(clean)
    except OSError as e:
        warn(f"angel.summary.table: could not write log file {path}: {e}")


DOCUMENTATION = r'''
    name: table
    type: aggregate
    short_description: Print a host summary table after the PLAY RECAP.
    description:
      - Renders a dynamic-width ASCII table with one row per host.
      - Columns are driven by keys published via ansible.builtin.set_stats.
      - >-
        Environment variables: ANSIBLE_TABLE_COLUMNS, ANSIBLE_TABLE_HEADERS,
        ANSIBLE_TABLE_LOG_FILE, NO_COLOR.
    requirements:
      - Enable this callback in ansible.cfg via callbacks_enabled.
'''


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "aggregate"
    CALLBACK_NAME = "angel.summary.table"
    CALLBACK_NEEDS_ENABLED = True

    def v2_playbook_on_stats(self, stats):
        processed = stats.processed or {}
        failures = stats.failures or {}
        dark = stats.dark or {}
        changed = stats.changed or {}
        custom = getattr(stats, "custom", {}) or {}

        hostnames = all_hostnames(custom, processed, failures, dark, changed)
        if not hostnames:
            return

        env_cols = parse_env_columns(os.environ.get("ANSIBLE_TABLE_COLUMNS"))
        env_hdrs = parse_env_headers(os.environ.get("ANSIBLE_TABLE_HEADERS"))
        user_cols = resolve_columns(custom, env_cols, env_hdrs)
        column_keys = [k for k, _ in user_cols]
        user_headers = [h for _, h in user_cols]

        rows = build_rows(
            hostnames, custom, column_keys, processed, failures, dark, changed
        )

        headers = ["Hostname"] + user_headers + ["Status"]

        color_enabled = should_use_color(
            sys.stdout.isatty(),
            bool(os.environ.get("NO_COLOR")),
        )

        lines = render_full(headers, rows, color_enabled)

        self._display.display("")
        self._display.display("=== Host Summary ===")
        for line in lines:
            self._display.display(line)

        log_path = os.environ.get("ANSIBLE_TABLE_LOG_FILE")
        if log_path:
            banner = "=== Host Summary ==="
            body = banner + "\n" + "\n".join(lines) + "\n"
            write_log_file(log_path, body, self._display.warning)
