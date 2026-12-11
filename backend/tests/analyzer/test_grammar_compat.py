"""Offline wheel/ABI/query checks; these do not test language adapters."""

import pytest
import tree_sitter_java as java
import tree_sitter_javascript as js
import tree_sitter_python as py
import tree_sitter_typescript as ts
from tree_sitter import Language, Parser, Query, QueryCursor


@pytest.mark.parametrize("factory,source,declaration", [
    (py.language, b"def probe():\n    pass\n", "function_definition"),
    (js.language, b"function probe() {}", "function_declaration"),
    (js.language, b"function probe() { return <b/> }", "function_declaration"),
    (ts.language_typescript, b"function probe(x: number) { return x }", "function_declaration"),
    (ts.language_tsx, b"function probe(x: number) { return <b/> }", "function_declaration"),
    (java.language, b"class A { int probe() { return 0; } }", "method_declaration"),
], ids=["python", "js", "jsx", "ts", "tsx", "java"])
def test_installed_grammar_matches_declaration(factory, source, declaration):
    language = Language(factory())
    tree = Parser(language).parse(source)
    assert not tree.root_node.has_error
    query = Query(language, f"({declaration} name: (identifier) @name) @definition")
    [(_, captures)] = QueryCursor(query).matches(tree.root_node)
    [name] = captures["name"]
    [definition] = captures["definition"]
    assert name.text == b"probe"
    assert definition.child_by_field_name("name") == name
