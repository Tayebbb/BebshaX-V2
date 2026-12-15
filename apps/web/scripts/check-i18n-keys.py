"""Check that every i18n key exists in both languages.

The `t()` helper is typed on `MessageKey`, so a missing key is a type error.
This script is the runtime counterpart: it proves the English and Bangla tables
carry the same key set, so no screen can render a raw key.

The strings live in one module per language, named `<module>-en.ts` and
`<module>-bn.ts`. Every English module must have a Bangla partner with the
same keys, and the merged tables must agree.

    python apps/web/scripts/check-i18n-keys.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "apps" / "web" / "src"

KEY_LINE = re.compile(r"^\s*(?:\"|')((?:[a-zA-Z0-9_]+\.)+[a-zA-Z0-9_]+)(?:\"|')\s*:")
USE = re.compile(r"(?<![A-Za-z0-9_$.])t\(\s*['\"]([a-zA-Z0-9_]+\.[a-zA-Z0-9_.]+)['\"]")

# Every English module and the Bangla module that must mirror it.
MODULE_PAIRS = (
    "integration",
    "study",
    "run",
    "journey",
    "landing",
    "app",
)


def table_keys(text: str) -> set[str]:
    found: set[str] = set()
    for line in text.split("\n"):
        match = KEY_LINE.match(line)
        if match:
            found.add(match.group(1))
    return found


def read_module(name: str) -> set[str]:
    path = SRC / f"{name}-messages-en.ts"
    if not path.exists():
        raise SystemExit(f"missing English message module: {path.name}")
    return table_keys(path.read_text(encoding="utf-8"))


def read_bangla(name: str) -> set[str]:
    path = SRC / f"{name}-messages-bn.ts"
    if not path.exists():
        raise SystemExit(f"missing Bangla message module: {path.name}")
    return table_keys(path.read_text(encoding="utf-8"))


def main() -> None:
    en: set[str] = set()
    bn: set[str] = set()
    failed = False

    for name in MODULE_PAIRS:
        module_en = read_module(name)
        module_bn = read_bangla(name)
        en |= module_en
        bn |= module_bn

        missing = sorted(module_en - module_bn)
        extra = sorted(module_bn - module_en)
        if missing:
            failed = True
            print(f"{name}: {len(missing)} key(s) missing from Bangla")
            for key in missing:
                print(f"  missing from Bangla: {key}")
        if extra:
            failed = True
            print(f"{name}: {len(extra)} key(s) in Bangla but not English")
            for key in extra:
                print(f"  in Bangla but not English: {key}")

    print(f"keys: en={len(en)} bn={len(bn)}")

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

    if failed or unknown:
        raise SystemExit(1)
    print("i18n tables agree")


if __name__ == "__main__":
    main()
