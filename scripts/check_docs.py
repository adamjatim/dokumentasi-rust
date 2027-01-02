#!/usr/bin/env python3
"""Static integrity checks for the Laravel for Rust tutorial documentation."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LEGACY_FILENAMES = (
    "10a-pemisahan-stok-ledger.md",
    "10b-operasional-gudang-etalase.md",
    "11a-keranjang-checkout-online.md",
    "11b-detail-pesanan-kurir.md",
    "12-laporan-dashboard.md",
    "13-pembatalan-retur-transaksi.md",
    "14-testing.md",
)
BARE_GENERIC = re.compile(r"\b(Option|Query|Valid)\s*(?=[,;)=\]}]|=|$)")
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
STALE_STATIC_AUTH = re.compile(r"\bAuth::(?:attempt|validate)\b")


def main() -> int:
    errors: list[str] = []
    markdown_files = sorted(ROOT.glob("*.md"))
    chapter_files = sorted(
        path for path in markdown_files if re.match(r"^\d{2}-.+\.md$", path.name)
    )
    chapter_numbers = [int(path.name[:2]) for path in chapter_files]

    if chapter_numbers != list(range(1, 17)):
        errors.append(
            "Chapter files must be numbered consecutively from 01 through 16; "
            f"found {chapter_numbers}."
        )

    rust_blocks = 0
    checked_links = 0

    for path in markdown_files:
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(ROOT).as_posix()

        for legacy in LEGACY_FILENAMES:
            if legacy in text:
                errors.append(f"{relative}: stale filename reference: {legacy}")

        if re.search(r"\b(?:Bab|Bagian)\s+(?:10a|10b|11a|11b)\b", text, re.IGNORECASE):
            errors.append(f"{relative}: stale split chapter label (10a/10b/11a/11b).")

        if STALE_STATIC_AUTH.search(text):
            errors.append(f"{relative}: use the Auth<User> instance method (auth.attempt/auth.validate), not Auth::attempt/Auth::validate.")

        heading = re.search(r"^# Bab (\d{2})\b", text, re.MULTILINE)
        if path in chapter_files:
            expected = int(path.name[:2])
            if not heading or int(heading.group(1)) != expected:
                errors.append(
                    f"{relative}: first heading must start with '# Bab {expected:02d}'."
                )

        for match in LINK.finditer(text):
            destination = match.group(1).strip().split(maxsplit=1)[0].strip("<>")
            parsed = urlsplit(destination)
            if parsed.scheme or parsed.netloc or destination.startswith("#"):
                continue

            target_path = unquote(parsed.path)
            if not target_path:
                continue

            target = (path.parent / target_path).resolve()
            checked_links += 1
            if not target.is_file():
                errors.append(
                    f"{relative}: broken local link '{destination}' (line "
                    f"{text.count(chr(10), 0, match.start()) + 1})."
                )

        active_fence: dict[str, object] | None = None
        for line_number, line in enumerate(text.splitlines(), start=1):
            match = FENCE.match(line)
            if not match:
                if active_fence and active_fence["language"] == "rust":
                    active_fence["lines"].append((line_number, line))
                continue

            marker, info = match.group(1), match.group(2)
            if active_fence is None:
                language = info.strip().split(maxsplit=1)[0].lower() if info.strip() else ""
                if not language:
                    errors.append(f"{relative}:{line_number}: code fence has no language tag.")
                active_fence = {
                    "marker": marker[0],
                    "length": len(marker),
                    "language": language,
                    "start": line_number,
                    "lines": [],
                }
                continue

            if (
                marker[0] == active_fence["marker"]
                and len(marker) >= active_fence["length"]
                and not info.strip()
            ):
                if active_fence["language"] == "rust":
                    rust_blocks += 1
                    for code_line_number, code_line in active_fence["lines"]:
                        generic = BARE_GENERIC.search(code_line)
                        if generic:
                            errors.append(
                                f"{relative}:{code_line_number}: bare {generic.group(1)} "
                                "type; add its generic parameter."
                            )
                active_fence = None

        if active_fence is not None:
            errors.append(
                f"{relative}:{active_fence['start']}: code fence is not closed."
            )

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for chapter in chapter_files:
        if f"]({chapter.name})" not in readme:
            errors.append(f"README.md: missing table link for {chapter.name}.")

    if errors:
        print("Documentation checks failed:")
        for error in errors:
            print(f" - {error}")
        return 1

    print(
        f"Documentation checks passed: {len(chapter_files)} chapters, "
        f"{checked_links} local links, {rust_blocks} Rust code blocks."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
