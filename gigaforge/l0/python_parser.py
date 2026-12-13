"""Lazy, thread-local Python grammar. Missing grammar fails on actual AST use.

No approximate parser fallback: structural validation retains its semantics.
Read-only non-AST tools can run without loading the grammar, and concurrent
subagents no longer share a mutable tree-sitter Parser instance.
"""
from threading import local

_local = local()


def parse_python(source: bytes):
    parser = getattr(_local, "parser", None)
    if parser is None:
        import tree_sitter_python
        from tree_sitter import Language, Parser
        parser = Parser(Language(tree_sitter_python.language()))
        _local.parser = parser
    return parser.parse(source)
