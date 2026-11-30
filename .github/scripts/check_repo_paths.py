'''Audit tracked paths and reject new paths that are hard to check out on Windows.'''

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import subprocess
import sys


PATH_BUDGET = 180
INVALID_CHAR = re.compile(r'[<>:"\\|?*\x00-\x1f\udc80-\udcff]')
DEVICE_NAME = re.compile(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', re.IGNORECASE)


def git_paths(root: Path, *args: str) -> set[str]:
    output = subprocess.check_output(["git", *args], cwd=root)
    return set(output.decode("utf-8", errors="surrogateescape").rstrip("\0").split("\0")) - {""}


def prefixes(path: str) -> list[str]:
    components = path.split("/")
    return ["/".join(components[:end]) for end in range(1, len(components) + 1)]


def inspect_paths(paths: set[str], candidates: set[str], budget: int) -> dict[str, dict[str, str]]:
    spellings: dict[str, set[str]] = defaultdict(set)
    for path in paths:
        for prefix in prefixes(path):
            spellings[prefix.casefold()].add(prefix)

    findings = {}
    for path in sorted(candidates):
        problems = {}
        length = len(path.encode("utf-16-le", errors="surrogatepass")) // 2
        if length > budget:
            problems["length"] = f"{length} UTF-16 code units exceeds {budget}"
        for component in path.split("/"):
            stem = component.partition(".")[0].rstrip(" ")
            if (INVALID_CHAR.search(component) or component.endswith((".", " "))
                    or DEVICE_NAME.fullmatch(stem)):
                problems["windows_name"] = f"Windows-incompatible component {component!r}"
                break
        for prefix in prefixes(path):
            alternatives = spellings.get(prefix.casefold(), set()) - {prefix}
            if alternatives:
                problems["case_collision"] = f"{prefix!r} conflicts with {min(alternatives)!r}"
                break
        if problems:
            findings[path] = problems
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--all", action="store_true", help="Report all tracked paths without blocking legacy files.")
    scope.add_argument("--staged", action="store_true", help="Check staged additions and rename destinations (default).")
    scope.add_argument("--base", help="Check paths added between this Git revision and --head.")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--max-length", type=int, default=PATH_BUDGET)
    parser.add_argument("--limit", type=int, default=15, help="Maximum number of findings to display.")
    args = parser.parse_args()
    if args.max_length < 1 or args.limit < 0:
        parser.error("Use a positive path budget and a non-negative display limit.")

    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"]).decode("utf-8").strip())
    # Without rename detection, a rename destination appears as an addition.
    diff = ("diff", "--name-only", "-z", "--no-renames", "--diff-filter=A")
    if args.base:
        paths = git_paths(root, "ls-tree", "-rz", "--name-only", args.head)
        candidates = git_paths(root, *diff, args.base, args.head, "--")
    else:
        paths = git_paths(root, "ls-files", "--cached", "-z")
        candidates = paths if args.all else git_paths(root, *diff, "--cached", "--")

    findings = inspect_paths(paths, candidates, args.max_length)
    count = Counter(kind for issues in findings.values() for kind in issues)
    print(f"Checked {len(candidates)} paths against {len(paths)} tracked paths. {len(findings)} with findings.")
    if not findings:
        return 0
    print(", ".join(f"{kind}={value}" for kind, value in sorted(count.items())))
    for path, problems in list(findings.items())[:args.limit]:
        print(f"{path!r}: " + "; ".join(problems.values()))
    if len(findings) > args.limit:
        print(f"{len(findings) - args.limit} more. Increase --limit to display them.")
    return 0 if args.all else 1


if __name__ == "__main__":
    sys.exit(main())
