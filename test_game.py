import pytest
from game import (
    validate_time, strip_html, truncate_summary,
    build_digest, search_stories, load_quiz_questions, TOPICS
)

def test_validate_time():
    assert validate_time("07:00") == "07:00"
    assert validate_time("7:00") == "07:00"
    assert validate_time("18:30") == "18:30"
    assert validate_time("23:59") == "23:59"
    assert validate_time("00:00") == "00:00"
    assert validate_time("25:99") is None
    assert validate_time("12:60") is None
    assert validate_time("abc") is None
    assert validate_time("") is None
    assert validate_time(None) is None

def test_strip_html():
    assert strip_html("<p>Hello <b>World</b></p>") == "Hello World"
    assert strip_html("No html here") == "No html here"
    assert strip_html("") == ""
    assert strip_html(None) == ""

def test_truncate_summary():
    long_text = "A" * 300
    truncated = truncate_summary(long_text, 250)
    assert len(truncated) <= 253 # 250 + '...'
    assert truncated.endswith("...")

    short_text = "Short summary"
    assert truncate_summary(short_text, 250) == "Short summary"

def test_build_digest_rules():
    digest, is_sample = build_digest(["science", "tech"])
    assert isinstance(digest, list)
    assert len(digest) <= 6
    if len(digest) > 0:
        # Check topic constraint: not more than 2 from one topic in a row
        for i in range(2, len(digest)):
            t1 = digest[i-2]["topic"]
            t2 = digest[i-1]["topic"]
            t3 = digest[i]["topic"]
            if t1 == t2:
                assert t3 != t1

def test_digest_deduplication():
    digest, _ = build_digest(TOPICS)
    links = [s["link"] for s in digest]
    assert len(links) == len(set(links))

def test_search_stories():
    results = search_stories(["science", "tech"], "Quantum")
    assert isinstance(results, list)

def test_load_quiz_questions():
    questions = load_quiz_questions()
    assert isinstance(questions, list)
    assert len(questions) == 5
    for q in questions:
        assert "headline" in q
        assert "is_real" in q
        assert "explanation" in q
