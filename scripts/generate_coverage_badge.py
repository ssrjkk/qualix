"""Generate a deterministic SVG coverage badge without image-processing dependencies."""

import argparse
import json
from pathlib import Path
from shutil import copymode
from tempfile import TemporaryDirectory


def coverage_percent(data: object) -> float:
    """Use the combined line and branch counters, as in Cobertura coverage."""
    if not isinstance(data, dict) or not isinstance(data.get("totals"), dict):
        raise ValueError("coverage report must contain totals")
    totals = data["totals"]

    def count(key: str, default: int | None = None) -> int:
        value = totals.get(key, default)
        if type(value) is not int or value < 0:
            raise ValueError(f"invalid coverage count: {key}")
        return value

    covered_lines = count("covered_lines")
    lines = count("num_statements")
    branch_keys = {"covered_branches", "num_branches"}
    meta = data.get("meta")
    tracks_branches = isinstance(meta, dict) and meta.get("branch_coverage") is True
    if (tracks_branches or branch_keys.intersection(totals)) and not branch_keys.issubset(totals):
        raise ValueError("coverage report has incomplete branch counts")
    covered_branches = count("covered_branches", 0)
    branches = count("num_branches", 0)
    if covered_lines > lines or covered_branches > branches:
        raise ValueError("covered counts cannot exceed available counts")
    total = lines + branches
    return (covered_lines + covered_branches) / total * 100 if total else 0.0


def badge_svg(percent: float) -> str:
    """Render a local SVG with the original badge label and coverage thresholds."""
    if not 0 <= percent <= 100:
        raise ValueError("coverage percentage must be between 0 and 100")
    if percent < 50:
        color = "#e05d44"
    elif percent < 75:
        color = "#fe7d37"
    elif percent < 90:
        color = "#97ca00"
    else:
        color = "#4b0"
    value = f"{percent:.2f}%"
    value_width = 7 * len(value) + 11
    width = 61 + value_width
    center = 61 + value_width / 2
    title = f"coverage: {value}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" '
        f'role="img" aria-label="{title}"><title>{title}</title>'
        '<linearGradient id="s" x2="0" y2="100%">'
        '<stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
        '<stop offset="1" stop-opacity=".1"/></linearGradient>'
        f'<clipPath id="r"><rect width="{width}" height="20" rx="3"/></clipPath>'
        '<g clip-path="url(#r)"><rect width="61" height="20" fill="#555"/>'
        f'<rect x="61" width="{value_width}" height="20" fill="{color}"/>'
        f'<rect width="{width}" height="20" fill="url(#s)"/></g>'
        '<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        'font-size="11">'
        '<text x="30.5" y="14">coverage</text>'
        f'<text x="{center}" y="14">{value}</text></g></svg>'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    destination = args.output.resolve()
    if args.report.resolve() == destination:
        parser.error("badge destination is the source coverage report")
    percent = coverage_percent(json.loads(args.report.read_text(encoding="utf-8")))
    # Keep the previous valid badge until the replacement SVG has been
    # fully written; a failed generation must not publish a truncated file.
    with TemporaryDirectory(dir=destination.parent) as staging:
        staged = Path(staging) / "coverage.svg"
        staged.write_text(badge_svg(percent), encoding="utf-8")
        if destination.exists():
            copymode(destination, staged)
        staged.replace(destination)


if __name__ == "__main__":
    main()
