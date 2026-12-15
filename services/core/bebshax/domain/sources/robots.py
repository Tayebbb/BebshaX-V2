"""Match robots.txt directives for the Source fetcher's declared user agent."""

from fnmatch import fnmatchcase
import re
from urllib.parse import quote

# Crawlers may impose a robots parsing limit of at least 500 KiB.
_PARSE_BYTES = 500 * 1024
_PERCENT_BYTE = re.compile(r"%([a-fA-F0-9]{2})")
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _normalize_path(path: str) -> str:
    def normalize_escape(match: re.Match[str]) -> str:
        octet = chr(int(match[1], 16))
        return octet if octet in _UNRESERVED else match[0].upper()

    return _PERCENT_BYTE.sub(normalize_escape, quote(path, safe="/?:@!$&'()*+,;=[]%"))


def _match_rule(target: str, path: str) -> int:
    anchored = path.endswith("$")
    path = _normalize_path(path.removesuffix("$"))
    specificity = len(path.replace("*", ""))
    if specificity > len(target):
        return -1
    if "*" not in path:
        matched = target == path if anchored else target.startswith(path)
    else:
        pattern = path.replace("[", "[[]").replace("?", "[?]")
        matched = fnmatchcase(target, pattern if anchored else pattern + "*")
    return specificity if matched else -1


def robots_allows(content: bytes, *, user_agent: str, target: str) -> bool:
    """Combine matching groups and honor the most specific matching directive."""
    prefix = content[:_PARSE_BYTES]
    if len(content) > _PARSE_BYTES:
        prefix = prefix.rpartition(b"\n")[0]
    groups: dict[str, list[list[tuple[bool, str]]]] = {}
    agents: set[str] = set()
    rules: list[tuple[bool, str]] = []
    rules_started = False
    for line in prefix.decode("utf-8-sig", errors="replace").splitlines():
        name, _, value = line.partition("#")[0].partition(":")
        directive, value = name.strip().lower(), value.strip()
        if directive == "user-agent" and value:
            if rules_started:
                agents.clear()
                rules = []
                rules_started = False
            agent = value.lower()
            if agent not in agents:
                groups.setdefault(agent, []).append(rules)
                agents.add(agent)
        elif directive in {"allow", "disallow"} and agents:
            rules_started = True
            if value.startswith("/"):
                rules.append((directive == "allow", value))

    target = _normalize_path(target)
    best = (-1, True)
    for rules in groups.get(user_agent.lower(), groups.get("*", [])):
        for allow, path in rules:
            matched = _match_rule(target, path)
            if matched >= 0:
                best = max(best, (matched, allow))
    return best[1]
