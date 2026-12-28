import json

import generator


def test_generator_output_is_reproducible(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    cases_a, corpus_a = generator.generate(a)
    cases_b, corpus_b = generator.generate(b)
    assert (a / "golden_set.json").read_text(encoding="utf-8") == (
        b / "golden_set.json"
    ).read_text(encoding="utf-8")
    assert (a / "corpus.txt").read_text(encoding="utf-8") == (b / "corpus.txt").read_text(
        encoding="utf-8"
    )
    assert cases_a == cases_b
    assert corpus_a == corpus_b


def test_generator_produces_30_cases_and_5_kb_entries(tmp_path):
    cases, corpus = generator.generate(tmp_path)
    assert len(cases) == 30
    assert len({case["id"] for case in cases}) == 30
    entries = [p.strip() for p in corpus.split("\n\n") if p.strip()]
    assert len(entries) == 5
    stored = json.loads((tmp_path / "golden_set.json").read_text(encoding="utf-8"))
    assert stored == cases
    for case in cases:
        assert set(case) == {"id", "topic", "ticket", "answer"}
        assert case["answer"] in entries
        assert case["ticket"] == generator.TICKETS[case["topic"]]


def test_importing_generator_does_not_write_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import importlib

    importlib.reload(generator)
    assert not (tmp_path / "golden_set.json").exists()
    assert not (tmp_path / "corpus.txt").exists()
