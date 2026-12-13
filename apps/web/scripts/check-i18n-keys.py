"""Check that every i18n key used in the source exists in both languages.

The `t()` helper is typed on `MessageKey`, so a missing key is a type error.
This script is the runtime counterpart: it proves the English and Bangla tables
carry the same key set, so no screen can render a raw key.

    python apps/web/scripts/check-i18n-keys.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "apps" / "web" / "src"

KEY_LINE = re.compile(r"^\s*(?:\"|')((?:[a-zA-Z0-9_]+\.)+[a-zA-Z0-9_]+)(?:\"|')\s*:")
USE = re.compile(r"(?<![A-Za-z0-9_$.])t\(\s*['\"]([a-zA-Z0-9_]+\.[a-zA-Z0-9_.]+)['\"]")

MESSAGE_FILES = (
    "i18n.ts",
    "study-messages.ts",
    "run-messages.ts",
    "integration-messages.ts",
    "journey-messages.ts",
    "landing-messages.ts",
)


def table_keys(text: str, after: str | None) -> set[str]:
    if after is not None:
        index = text.find(after)
        text = text[index:] if index != -1 else ""
    found: set[str] = set()
    for line in text.split("\n"):
        match = KEY_LINE.match(line)
        if match:
            found.add(match.group(1))
    return found


def main() -> None:
    en: set[str] = set()
    bn: set[str] = set()
    for name in MESSAGE_FILES:
        text = (SRC / name).read_text(encoding="utf-8")
        # i18n.ts nests both tables inside one object as `en: {` and `bn: {`.
        # The message files declare a top-level `const bn`.
        if "const bn" in text:
            en |= table_keys(text, None)
            bn |= table_keys(text, "const bn")
        else:
            split = text.find("bn: {")
            head = text[:split] if split != -1 else text
            tail = text[split:] if split != -1 else ""
            en |= table_keys(head, None)
            bn |= table_keys(tail, None)

    missing_bn = sorted(en - bn)
    extra_bn = sorted(bn - en)
    print(f"keys: en={len(en)} bn={len(bn)}")
    for key in missing_bn:
        print(f"  missing from Bangla: {key}")
    for key in extra_bn:
        print(f"  in Bangla but not English: {key}")

    used: set[str] = set()
    for path in SRC.rglob("*.ts*"):
        if path.name.endswith(".d.ts"):
            continue
        for match in USE.finditer(path.read_text(encoding="utf-8")):
            used.add(match.group(1))

    unknown = sorted(key for key in used if key not in en)
    for key in unknown:
        print(f"  used in code but not defined: {key}")
    if not unknown:
        print("every key used in code is defined")

    if missing_bn or extra_bn or unknown:
        raise SystemExit(1)
    print("i18n tables agree")


if __name__ == "__main__":
    main()
