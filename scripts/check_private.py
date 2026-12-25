"""Block a push if private terms appear anywhere Git or the public site could expose them.

Scans: every object in Git history and the index (file contents, commit messages, author and
committer details), all file paths, branch and tag names, untracked files that are not ignored,
and everything under site/. Matches are reported by location and term number, never by the term
itself, so this output is safe to share.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_FILE = ROOT / "private" / "private_terms.txt"
SEPARATORS = r"[\s\-_:.]"


def git(*args, stdin=None):
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], input=stdin, capture_output=True, check=True
    ).stdout


def load_terms(terms_file=TERMS_FILE, env_file=ROOT / ".env"):
    if not terms_file.exists():
        sys.exit("BLOCKED: private/private_terms.txt is missing, so nothing can be checked.")
    lines = terms_file.read_text(encoding="utf-8-sig").splitlines()
    terms = [s.strip() for s in lines if s.strip() and not s.lstrip().startswith("#")]
    if env_file.exists():  # secrets and private IDs in .env are blocked automatically
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            value = value.strip().strip("\"'")
            if sep and not name.lstrip().startswith("#") and len(value) >= 6:
                terms.append(value)
    if not terms:
        sys.exit("BLOCKED: private/private_terms.txt has no terms in it.")
    return terms


def compile_terms(terms):
    """Match regardless of case and of which separators are used between the parts."""
    patterns = []
    for term in terms:
        parts = [re.escape(p) for p in re.split(SEPARATORS + "+", term) if p]
        if not parts:
            sys.exit("BLOCKED: a private term contains only separators.")
        patterns.append(re.compile((SEPARATORS + "*").join(parts), re.IGNORECASE))
    return patterns


def find(patterns, data):
    """Return the 1-based numbers of the terms found in some bytes."""
    texts = [data.decode("utf-8", "replace")]
    if b"\0" in data:  # may be UTF-16 text or metadata, at either alignment
        texts += [data[i:].decode("utf-16-le", "replace") for i in (0, 1)]
        texts.append(data.decode("utf-16-be", "replace"))
    return [n for n, p in enumerate(patterns, 1) if any(p.search(t) for t in texts)]


def git_objects():
    """Yield every object in the repo, including staged blobs and unreachable commits."""
    listing = git("cat-file", "--batch-all-objects", "--batch-check").decode().split("\n")
    names = dict(
        line.split(" ", 1)
        for line in git("rev-list", "--objects", "--all").decode("utf-8", "replace").split("\n")
        if " " in line
    )
    for line in filter(None, listing):
        sha, kind, _ = line.split()
        if kind != "tree":
            yield f"{kind} {sha[:10]} {names.get(sha, '')}".rstrip(), git("cat-file", kind, sha)


def sources():
    yield from git_objects()
    yield "branch and tag names", git("for-each-ref", "--format=%(refname)")
    yield "current branch name", git("symbolic-ref", "-q", "HEAD")
    yield "paths in history", git("log", "--all", "--name-only", "--format=")
    yield "tracked and new paths", git("ls-files", "-co", "--exclude-standard")
    files = {
        ROOT / p
        for p in git("ls-files", "-coz", "--exclude-standard").decode("utf-8").split("\0")
        if p
    }
    files |= {p for p in (ROOT / "site").rglob("*") if p.is_file()}
    for path in sorted(files):
        if path.is_file():
            yield f"file {path.relative_to(ROOT).as_posix()}", path.read_bytes()


def main():
    patterns = compile_terms(load_terms())
    checked, problems = 0, []
    for where, data in sources():
        checked += 1
        problems += [(where, n) for n in find(patterns, data)]
    if problems:
        print("BLOCKED: private terms found.")
        for where, n in problems:
            # A path could itself contain the term, so mask any match before printing.
            for p in patterns:
                where = p.sub("***", where)
            print(f"  {where}: private term #{n}")
        return 1
    print(f"Privacy check passed: {len(patterns)} terms, {checked} items scanned.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
