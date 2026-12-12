"""Minimal S-expression reader/writer for KiCad files.

Parsed form: nested lists. Bare tokens are ``str``; quoted strings are ``Q``
(a ``str`` subclass) so that they are written back with quotes.
"""


class Q(str):
    """A string that was (or must be) written in double quotes."""

    __slots__ = ()


def loads(text):
    pos = 0
    n = len(text)
    stack = [[]]
    while pos < n:
        c = text[pos]
        if c in " \t\r\n":
            pos += 1
        elif c == "(":
            new = []
            stack[-1].append(new)
            stack.append(new)
            pos += 1
        elif c == ")":
            stack.pop()
            if not stack:
                raise ValueError("unbalanced ')' at %d" % pos)
            pos += 1
        elif c == '"':
            pos += 1
            buf = []
            while True:
                c = text[pos]
                if c == "\\":
                    nxt = text[pos + 1]
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                    pos += 2
                elif c == '"':
                    pos += 1
                    break
                else:
                    buf.append(c)
                    pos += 1
            stack[-1].append(Q("".join(buf)))
        else:
            start = pos
            while pos < n and text[pos] not in ' \t\r\n()"':
                pos += 1
            stack[-1].append(text[start:pos])
    if len(stack) != 1:
        raise ValueError("unbalanced '('")
    return stack[0][0] if len(stack[0]) == 1 else stack[0]


def _atom(a):
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(a, bool):
        return "yes" if a else "no"
    if isinstance(a, float):
        s = ("%.6f" % a).rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(a)


def dumps(node, indent=0, _depth=0):
    """Serialise; short lists stay on one line."""
    if not isinstance(node, list):
        return _atom(node)
    flat = "(" + " ".join(dumps(x, indent, _depth + 1) if isinstance(x, list) else _atom(x) for x in node) + ")"
    if len(flat) <= 100 or not any(isinstance(x, list) for x in node):
        return flat
    pad = "\n" + "  " * (_depth + 1)
    out = ["(" + _atom(node[0])] if node and not isinstance(node[0], list) else ["("]
    rest = node[1:] if node and not isinstance(node[0], list) else node
    head_done = False
    for x in rest:
        if isinstance(x, list):
            head_done = True
            out.append(pad + dumps(x, indent, _depth + 1))
        elif not head_done:
            out.append(" " + _atom(x))
        else:
            out.append(pad + _atom(x))
    return "".join(out) + "\n" + "  " * _depth + ")"


def find(node, key):
    """First child list whose head is ``key``."""
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def findall(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]
