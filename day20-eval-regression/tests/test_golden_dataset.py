"""The golden dataset itself is tested: if it is wrong, every score built on it is wrong too."""
from handbook import load_pages

TYPES = {"single-hop", "multi-hop", "noisy", "out-of-scope"}


def test_size_and_unique_ids(golden):
    assert 15 <= len(golden) <= 20
    assert len({q["id"] for q in golden}) == len(golden)


def test_required_fields(golden):
    for q in golden:
        assert {"id", "type", "category", "question", "reference", "pages", "key_facts", "must_refuse"} <= set(q)
        assert q["type"] in TYPES
        assert q["question"].strip() and q["reference"].strip()


def test_mix_of_question_types(golden):
    types = [q["type"] for q in golden]
    assert types.count("multi-hop") >= 2
    assert "noisy" in types and "out-of-scope" in types


def test_key_facts_are_on_the_listed_pages(golden):
    """Catches a reference that drifted from the source document."""
    pages = [" ".join(p.split()).lower() for p in load_pages()]
    for q in golden:
        for fact in q["key_facts"]:
            found_on = [i + 1 for i, text in enumerate(pages) if fact.lower() in text]
            assert set(found_on) & set(q["pages"]), f"Q{q['id']}: '{fact}' not on pages {q['pages']}"


def test_key_facts_are_in_the_reference_answer(golden):
    for q in golden:
        for fact in q["key_facts"]:
            assert fact.lower() in q["reference"].lower(), f"Q{q['id']}: reference doesn't contain '{fact}'"


def test_out_of_scope_questions_have_no_source(golden):
    for q in golden:
        assert q["must_refuse"] == (q["type"] == "out-of-scope")
        if q["must_refuse"]:
            assert q["pages"] == [] and q["key_facts"] == []
        else:
            assert q["pages"] and q["key_facts"]
