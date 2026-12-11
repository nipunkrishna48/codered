import pytest

from app.analysis.languages import Detection, detect_language


@pytest.mark.parametrize("language,variant,names", [
    ("Python", "python", "main.py module.pyi gui.pyw"),
    ("JavaScript", "javascript", "app.js app.mjs app.cjs"),
    ("JavaScript", "jsx", "view.jsx"),
    ("TypeScript", "typescript", "app.ts app.d.ts app.mts app.cts"),
    ("TypeScript", "tsx", "view.tsx"),
    ("Java", "java", "Main.java"),
    ("C", "c", "main.c"),
    ("C++", "cpp", "main.C main.cc main.cpp main.cxx api.hpp api.hh api.hxx"),
    ("C#", "c_sharp", "Main.cs"),
    ("Go", "go", "main.go"),
    ("Rust", "rust", "main.rs"),
    ("PHP", "php", "app.php view.phtml"),
    ("Ruby", "ruby", "main.rb task.rake lib.gemspec"),
    ("Kotlin", "kotlin", "App.kt build.kts"),
    ("Swift", "swift", "App.swift"),
    ("COBOL", "cobol", "BATCH.CBL lib.cob common.cpy"),
    ("FORTRAN", "fortran", "a.F a.for a.ftn a.f77 a.F90 a.f95 a.f03 a.f08"),
])
def test_extension_groups(language, variant, names):
    for name in names.split():
        assert detect_language("src/" + name) == Detection(language, variant, "extension", "detected")


@pytest.mark.parametrize("name,language,variant", [
    ("Gemfile", "Ruby", "ruby"), ("Rakefile", "Ruby", "ruby"),
    ("Vagrantfile", "Ruby", "ruby"), ("Podfile", "Ruby", "ruby"),
    ("SConstruct", "Python", "python"), ("SConscript", "Python", "python"),
])
def test_exact_filenames_precede_shebang(name, language, variant):
    assert detect_language("a/" + name, b"#!/usr/bin/node\n") == Detection(language, variant, "filename", "detected")


@pytest.mark.parametrize("line,language,variant", [
    (b"#!/usr/bin/python3.12 -I", "Python", "python"),
    (b"#! /usr/bin/env python2\r\n", "Python", "python"),
    (b"#!/usr/bin/env -S node --no-warnings\n", "JavaScript", "javascript"),
    (b"#!/bin/nodejs\n", "JavaScript", "javascript"),
    (b"#!/usr/bin/ruby\n", "Ruby", "ruby"),
    (b"#!/usr/bin/env php\n", "PHP", "php"),
    (b"#!/bin/kotlin\n", "Kotlin", "kotlin"),
    (b"#!/usr/bin/swift\n", "Swift", "swift"),
])
def test_literal_shebang(line, language, variant):
    assert detect_language("bin/task", line) == Detection(language, variant, "shebang", "detected")


@pytest.mark.parametrize("sample", [
    b"", b"print('python')", b"\n#!/usr/bin/python\n", b"#!", b"#!/usr/bin/env",
    b"#!/usr/bin/env bash -c python", b"#!/usr/bin/env foo=python",
    b"#!/usr/bin/env $(python)", b"#!/bin/python3-custom", b"#!node",
    b"#!/bin/\xffpython", b"#!/usr/bin/env -S 'node -v'",
])
def test_unknown_without_defensible_signal(sample):
    assert detect_language("readme", sample) == Detection(None, None, "none", "unknown")


def test_prefix_must_not_split_the_interpreter_name():
    assert detect_language("task", b"#!/bin/node", at_eof=False).status == "unknown"
    assert detect_language("task", b"#!/bin/node\n", at_eof=False).language == "JavaScript"


@pytest.mark.parametrize("path", ["src/types.h", "lib/x.H", "algorithm.m", "type.M"])
def test_ambiguous_suffix_never_guesses(path):
    assert detect_language(path, b"#!/bin/python\n") == Detection(None, None, "extension", "ambiguous")
