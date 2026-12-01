"""Boolean job search: carbon AND (MRV OR "soil carbon") NOT intern, -senior, "exact phrase".

Parsed into a small tree and compiled to Postgres full-text operators, so user input never becomes SQL text.
Words next to each other without an operator are ANDed, like a search engine.
"""
import re
from dataclasses import dataclass

from sqlalchemy import ColumnElement, func

MAX_LEN, MAX_TERMS = 300, 30
TOKEN = re.compile(r'\s*(?:(\()|(\))|"([^"]*)"|(-)(?=\S)|([^\s()"]+))')


class QueryError(ValueError):
    pass


@dataclass
class Term:
    text: str
    phrase: bool = False


@dataclass
class Op:
    kind: str  # and | or | not
    args: list


def tokenize(q: str) -> list[tuple[str, str]]:
    if len(q) > MAX_LEN:
        raise QueryError(f"Search is too long (max {MAX_LEN} characters)")
    out, pos = [], 0
    while pos < len(q):
        if q[pos:].strip() == "":
            break
        m = TOKEN.match(q, pos)
        if not m or m.end() == pos:
            raise QueryError("Could not read the search")
        pos = m.end()
        lp, rp, phrase, minus, word = m.groups()
        if lp:
            out.append(("(", lp))
        elif rp:
            out.append((")", rp))
        elif phrase is not None:
            if phrase.strip():
                out.append(("PHRASE", phrase.strip()))
        elif minus:
            out.append(("NOT", "-"))
        elif word.upper() in ("AND", "OR", "NOT"):
            out.append((word.upper(), word))
        else:
            out.append(("WORD", word))
    if sum(1 for t, _ in out if t in ("WORD", "PHRASE")) > MAX_TERMS:
        raise QueryError(f"Too many terms (max {MAX_TERMS})")
    return out


def parse(q: str):
    toks = tokenize(q)
    i = 0

    def peek():
        return toks[i][0] if i < len(toks) else None

    def take():
        nonlocal i
        i += 1
        return toks[i - 1]

    def p_or():
        args = [p_and()]
        while peek() == "OR":
            take()
            args.append(p_and())
        return args[0] if len(args) == 1 else Op("or", args)

    def p_and():
        args = [p_not()]
        while peek() in ("AND", "NOT", "WORD", "PHRASE", "("):
            if peek() == "AND":
                take()
            args.append(p_not())
        return args[0] if len(args) == 1 else Op("and", args)

    def p_not():
        if peek() == "NOT":
            take()
            return Op("not", [p_not()])
        return p_atom()

    def p_atom():
        t = peek()
        if t == "(":
            take()
            node = p_or()
            if peek() != ")":
                raise QueryError("A bracket is not closed")
            take()
            return node
        if t in ("WORD", "PHRASE"):
            kind, text = take()
            return Term(text, phrase=kind == "PHRASE")
        if t is None:
            raise QueryError("The search ends with an operator")
        raise QueryError(f"Unexpected '{toks[i][1]}'")

    if not toks:
        return None
    node = p_or()
    if i != len(toks):
        raise QueryError(f"Unexpected '{toks[i][1]}'")
    if isinstance(node, Op) and node.kind == "not":
        raise QueryError("A search can't be only a NOT. Add a word to look for.")
    return node


def to_tsquery(node) -> ColumnElement:
    if isinstance(node, Term):
        fn = func.phraseto_tsquery if node.phrase else func.plainto_tsquery
        return fn("english", node.text)
    parts = [to_tsquery(a) for a in node.args]
    if node.kind == "not":
        return func.tsquery_not(parts[0])
    combine = func.tsquery_and if node.kind == "and" else func.tsquery_or
    expr = parts[0]
    for p in parts[1:]:
        expr = combine(expr, p)
    return expr


def terms(node) -> list[str]:
    """Positive terms, for highlighting."""
    if node is None:
        return []
    if isinstance(node, Term):
        return [node.text]
    if node.kind == "not":
        return []
    return [t for a in node.args for t in terms(a)]
