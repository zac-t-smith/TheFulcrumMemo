"""Offline tests for filing_search.py: python quant/scripts/test_filing_search.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import filing_search as fs  # noqa: E402

LONG = " ".join(f"Sentence number {i} about the credit facility." for i in range(200))


def filing(acc, company, form, filed, **rest):
    return {"accession_no": acc, "cik": "0000000042", "company": company, "form": form, "filed_date": filed, **rest}


ENTRIES = {e["accession_no"]: e for e in [
    filing("a", "Alpha Corp", "8-K", "2026-10-01", primary={"url": "u/main", "items": {
        "1.01": {"text": "The lenders agreed to a waiver of the leverage covenant."}}},
        exhibits=[{"type": "EX-99.1", "url": "u/ex", "text": LONG}],
        matched={"8k_forbearance": {"type": "EX-99.1", "url": "u/ex", "text": LONG[500:900]}},
        exhibits_listed=[{"type": "EX-10", "url": "u", "text": "never indexed zebra"}]),
    filing("b", "Beta Inc", "10-Q", "2026-11-01", primary={"url": "u/q", "going_concern": [
        "Conditions raise substantial doubt about Beta. A covenant waiver is sought."]}),
    filing("c", "Gamma Ltd", "NT 10-Q", "2026-12-01", primary={"url": "u/nt", "nt_narrative": {
        "text": "Substantial progress; no doubt at all."}}),
]}
db = fs.build(ENTRIES)
accs = lambda *a, **k: [h["acc"] for h in fs.search(db, *a, **k)]


def test_every_shape_of_text_is_indexed():
    assert accs("leverage") == ["a"] and accs("sought") == ["b"] and accs("progress") == ["c"]
    assert accs("zebra") == []
    assert fs.search(db, "leverage")[0]["section"] == "Item 1.01"
    assert fs.search(db, "sought")[0]["section"] == "Going concern"


def test_split_loses_nothing_and_excerpt_is_not_indexed_twice():
    assert " ".join(fs.split(LONG)) == LONG and max(map(len, fs.split(LONG))) <= fs.PASSAGE
    n = db.execute("select count(*) from passage where acc='a' and url='u/ex'").fetchone()[0]
    assert n == len(fs.split(LONG))


def test_phrase_and_term_ranking():
    assert accs('"substantial doubt"') == ["b"]
    assert accs("substantial doubt covenant waiver")[0] == "b"


def test_filters():
    assert accs("waiver", form="8-K") == ["a"] and accs("waiver", since="2026-10-15") == ["b"]
    assert accs("waiver", company="beta") == ["b"] and accs("waiver", company="0000000042", limit=1)


def test_odd_input_is_safe():
    for q in ('"', "NOT (x* NEAR", "a AND", "'; drop table filing; --", "the of", '""'):
        fs.search(db, q)


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for n, f in tests:
        f()
        print("ok   ", n)
    print(f"{len(tests)} passed")
