"""ARCHITECT addendum 736 item 2(d), acceptance 4: src/models/baseball.py's executable code is the base commit's.

736 item 2 corrects two TEXTS in baseball.py (the Phase 12.6 comment above recal_enabled and the docstring of
_recalibrate_favorite_prob) and nothing else; MLB v2's map is frozen and recorded (736 item 2(e)). The pin below is the
sha256 of a canonical form of the module's syntax tree with its docstrings set aside (comments are never in the tree),
taken at the base commit 1322ea9d. The form drops None and empty-list fields and every line number, so the same source
gives the same fingerprint on Python 3.10 and on 3.12+ (where ast.dump adds type_params). CI checks out one commit, so
the base file is not read from git here: the fingerprint is pinned.

The pin proves 736 item 2(d)4. A later PR that changes executable code in baseball.py replaces the pin and cites its own
ruling.
"""
import ast
import hashlib
from pathlib import Path

BASEBALL = Path(__file__).resolve().parents[1] / "src" / "models" / "baseball.py"
BASE_COMMIT = "1322ea9db93f49d331f41a2158b03a3034ad93fb"
BASE_FINGERPRINT = "c8201a9bdcfdbf093372cef22aae1d0a57414ec849c7748cd6a4257a5e12faa9"
_DOC_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _strip_docstrings(tree):
    for node in list(ast.walk(tree)):
        if isinstance(node, _DOC_OWNERS) and ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:]
    return tree


def _canon(node):
    if isinstance(node, ast.AST):
        parts = []
        for name in node._fields:
            v = getattr(node, name, None)
            if v is None or (isinstance(v, list) and not v):
                continue
            parts.append(name + "=" + _canon(v))
        return type(node).__name__ + "(" + ", ".join(parts) + ")"
    if isinstance(node, list):
        return "[" + ", ".join(_canon(x) for x in node) + "]"
    return repr(node)


def fingerprint(source):
    return hashlib.sha256(_canon(_strip_docstrings(ast.parse(source))).encode("utf-8")).hexdigest()


def test_736_baseball_executable_code_is_the_base_commits():
    """736 item 2(d)4: the head's executable code in baseball.py is the base commit's (1322ea9d), docstrings and
    comments set aside."""
    assert fingerprint(BASEBALL.read_text(encoding="utf-8")) == BASE_FINGERPRINT, (
        f"baseball.py's executable code differs from the base commit {BASE_COMMIT[:8]}'s")


def test_736_fingerprint_sets_aside_docstrings_and_comments_and_nothing_else():
    """The fingerprint's own proof: a docstring or comment edit leaves it alone; a code edit, a string that is not a
    docstring, and a flipped default each move it."""
    base = 'def f(p):\n    """old text"""\n    return p - 0.10\n'
    assert fingerprint(base) == fingerprint('def f(p):\n    """new\n    text"""\n    # a comment\n\n    return p - 0.10\n')
    assert fingerprint(base) != fingerprint('def f(p):\n    """old text"""\n    return p - 0.09\n')
    assert fingerprint('def f():\n    x = 1\n    "s"\n') != fingerprint('def f():\n    x = 1\n    "t"\n')  # not a docstring
    assert fingerprint('class C:\n    "d"\n    x: bool = True\n') != fingerprint('class C:\n    "d"\n    x: bool = False\n')
