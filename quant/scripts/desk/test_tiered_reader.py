#!/usr/bin/env python3
"""Offline tests for tiered_reader.py. No network, no API key, no cost.

    python quant/scripts/desk/test_tiered_reader.py

The model is replaced by MockBackend: a small rule-based "reader" that finds
planted sentences in a made-up agreement, and an "analyst" that answers from
whatever the ledger or the passages contain. Faults are planted on purpose:
the reader invents one quote, the analyst's first answer on the margin can
carry a number that is not in its quote, and its first answer on the
cross-default can be marked incomplete.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiered_reader as tr  # noqa: E402

FILLER = ("The Borrower shall deliver such certificates, notices and other documents as the Administrative Agent "
          "may reasonably request from time to time in connection with the foregoing provisions.")

PLANTED = {
    "date": "CREDIT AGREEMENT dated as of March 3, 2031, among ACME WIDGETS, INC., as Borrower, and the Lenders party hereto.",
    "facilities": "The aggregate principal amount of the Term Loan Commitments on the Closing Date is $350,000,000 in total.",
    "maturity": "\u201cMaturity Date\u201d means March 3, 2036, the fifth anniversary of the Closing Date for all purposes hereof.",
    "pricing": "\u201cApplicable Margin\u201d means, for any day, 4.50% per annum in the case of Term SOFR Loans under this Agreement.",
    "cross_default": "any default under other Indebtedness in an aggregate principal amount exceeding $25,000,000 shall occur and be continuing.",
}
QUESTIONS = [
    {"id": "date", "question": "What is the date of the agreement?", "hints": ["dated as of"]},
    {"id": "facilities", "question": "What facilities and amounts?", "hints": ["aggregate principal amount"]},
    {"id": "maturity", "question": "What is the maturity date?", "hints": ["Maturity Date"]},
    {"id": "pricing", "question": "What is the margin?", "hints": ["Applicable Margin"]},
    {"id": "cross_default", "question": "What is the cross-default threshold?", "hints": ["other Indebtedness"]},
    {"id": "ecf_sweep", "question": "Is there an excess cash flow sweep?", "hints": ["Excess Cash Flow"]},
]


def make_agreement() -> str:
    """About 45,000 characters: planted sentences spread through filler, with section headings."""
    lines, plant = [], list(PLANTED.values())
    for sec in range(1, 41):
        lines.append(f"Section {sec}.01 General Provisions")
        lines += [FILLER] * 6
        if sec % 8 == 1 and plant:
            lines.append(plant.pop(0))
    return "\n".join(lines)


def responder(state: dict):
    """A stand-in model. state['bad_margin'] makes the analyst's ledger answer on pricing wrong once."""

    def find(text: str) -> list[dict]:
        out = []
        for qid, sentence in PLANTED.items():
            if tr.norm(sentence) in tr.norm(text):
                out.append({"qid": qid, "fact": sentence, "quote": sentence, "where": "planted"})
        return out

    def answer(qid: str, text: str, from_ledger: bool) -> dict:
        hit = next((f for f in find(text) if f["qid"] == qid), None)
        if hit is None:
            return {"qid": qid, "found": False, "answer": "The text does not say.", "figures": [], "quotes": [],
                    "where": "", "confidence": "high"}
        figures = re.findall(r"\$[\d,]+|\d+\.\d+%|[A-Z][a-z]+ \d+, \d{4}", hit["quote"])
        ans = {"qid": qid, "found": True, "answer": "It is " + ", ".join(figures) + ".", "figures": figures,
               "quotes": [hit["quote"]], "where": "planted", "confidence": "high"}
        if qid == "pricing" and from_ledger and state.get("bad_margin"):
            ans["answer"], ans["figures"] = "It is 5.25%.", ["5.25%"]
        if qid == "cross_default" and state.get("thin"):
            if from_ledger:
                ans["gaps"] = "when the default is triggered"
            elif state["thin"] == "repair_fails":
                ans["answer"], ans["figures"] = "It is $30,000,000.", ["$30,000,000"]
            else:
                ans["answer"] += " It applies while the default is continuing."
        return ans

    def respond(call: tr.Call):
        if call.stage == "extract":
            facts = find(call.user)
            if 'part="1 of' in call.user:
                facts.append({"qid": "ecf_sweep", "fact": "There is a 50% sweep.", "where": "invented",
                              "quote": "The Borrower shall prepay the Loans with 50% of Excess Cash Flow each year."})
            return {"facts": facts}
        qids = call.schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"]
        if state.get("skip") and call.stage == state["skip"]:
            return "schema_enforcement_failed"
        return {"answers": [answer(q, call.user, call.stage == "synth") for q in qids]}

    return respond


def run_cascade(cap: float = 5.0, cache: Path | None = None, **state):
    gov = tr.Governor(cap)
    backend = tr.MockBackend(gov, responder(state), cache)
    doc = tr.Doc("acme", "Acme test agreement", make_agreement())
    old = tr.CHUNK_CHARS
    tr.CHUNK_CHARS = 12_000
    try:
        res = tr.read_cascade(backend, doc, QUESTIONS, tr.ROUTES["cascade"])
    finally:
        tr.CHUNK_CHARS = old
    return res, gov, backend, doc


def test_html_to_text():
    raw = ("<html><head><title>x</title><style>p{}</style></head><body><p>A<font size=1>RTICLE</font> I</p>"
           "<div>&ldquo;<b>Maturity&nbsp;Date</b>&rdquo; means\n the  date.</div><table><tr><td>Level I</td>"
           "<td>2.50%</td></tr><tr><td>Level II</td><td>2.75%</td></tr></table></body></html>").encode()
    assert tr.html_to_text(raw) == "ARTICLE I\n\u201cMaturity Date\u201d means the date.\nLevel I 2.50%\nLevel II 2.75%"
    assert "caf\u00e9" in tr.html_to_text("<p>caf\xe9</p>".encode("cp1252"))


def test_norm_text_maps_back():
    text = "Intro.\n\n\u201cMaturity   Date\u201d means\nMarch 3, 2036 \u2013 the  fifth anniversary."
    nt = tr.NormText(text)
    span = nt.find('"maturity date" means march 3, 2036 - the fifth anniversary')
    assert span and text[span[0]:span[1]] == text[9:-1], text[span[0]:span[1]]   # without the quote marks and the full stop
    assert nt.find("means March 4, 2036 - the fifth") is None
    assert nt.find("March 3") is None                      # shorter than MIN_QUOTE_CHARS: proves nothing
    assert nt.hits("march", 5) == [text.index("March")]


def test_chunks_cover_text():
    text = make_agreement()
    chunks = tr.chunk_text(text, 12_000, 500)
    assert chunks[0].start == 0 and chunks[-1].end == len(text)
    for a, b in zip(chunks, chunks[1:]):
        assert a.end - 500 <= b.start <= a.end, (a.end, b.start)       # no gap, bounded overlap
        assert text[a.end:a.end + 8] == "Section ", text[a.end:a.end + 20]  # cut at a heading
    assert all(len(c.text) <= 12_000 and c.text == text[c.start:c.end] for c in chunks)
    assert len(tr.chunk_text("short", 12_000, 500)) == 1


def test_numbers():
    assert tr.numbers("$350 million") == tr.numbers("$350,000,000") == {"350000000"}
    assert tr.numbers("$1.35 billion") == {"1350000000"}
    assert tr.numbers("2.50% and 4.50:1.00") == {"2.5", "4.5", "1"}
    assert {"250", "2.5"} <= tr.numbers("250 bps")
    assert "45" in tr.numbers("within forty-five days", words=True)
    assert tr.missing_numbers("Margin is 4.50% (Section 2.05).", ["4.50%"], ["4.50% per annum in the case of"]) == []
    assert tr.missing_numbers("The 2 loans total $400 million.", [], ["an amount of $350,000,000"]) == ["400000000"]
    assert tr.missing_numbers("Sweep of 50%.", ["50%"], ["fifty percent of Excess Cash Flow"]) == []
    assert tr.missing_numbers("Matures March 3, 2037.", ["March 3, 2037"], ["means March 3, 2036"]) == ["2037"]


def test_governor_prices_and_sheds():
    g = tr.Governor
    assert abs(g.price(tr.HAIKU, 90_000, 2_000) - (0.009 + 0.001)) < 1e-9
    assert abs(g.price(tr.HAIKU, 120_000, 2_000) - (0.06 + 0.005)) < 1e-9        # past 100,000 tokens: dearer card
    assert abs(g.price(tr.OPUS, 230_000, 5_000) - (0.92 + 0.10)) < 1e-9
    assert abs(g.price(tr.OPUS, 0, 0, cr=1_000_000) - 0.20) < 1e-9
    gov = tr.Governor(0.05)
    assert gov.admit("whole", tr.OPUS, "k", gov.estimate("whole", tr.OPUS, 600_000)) is False
    assert gov.admit("extract", tr.HAIKU, "k", gov.estimate("extract", tr.HAIKU, 80_000)) is True
    assert gov.report()["shed"] and gov.spent == 0.0


def test_cascade_clean_run():
    res, gov, backend, doc = run_cascade()
    by = {a["qid"]: a for a in res["answers"]}
    for qid in PLANTED:
        assert by[qid]["status"] == "verified" and by[qid]["path"] == "ledger", (qid, by[qid])
        s, e = by[qid]["quote_spans"][0]
        assert tr.norm(doc.text[s:e]) == tr.norm(PLANTED[qid]).strip('"')      # the span leaves out a leading quote mark
    assert "$350,000,000" in by["facilities"]["answer"]
    # The invented quote never reaches the ledger, and the question it was for ends as "not found".
    assert res["ledger"]["rejected_quotes"] == 1 and res["ledger"]["facts"] == len(PLANTED)
    assert by["ecf_sweep"]["status"] == "not_found"
    assert any("no ledger fact and no keyword hit" in p for p in by["ecf_sweep"]["notes"])
    assert not any(c.stage == "escalate" for c in backend.calls)
    assert res["ledger"]["parts"] >= 4 and not res["ledger"]["unread_parts"]
    assert abs(res["usd_total"] - gov.spent) < 1e-3 and gov.spent > 0


def test_wrong_number_is_caught_and_repaired():
    res, _, backend, _ = run_cascade(bad_margin=True)
    a = next(x for x in res["answers"] if x["qid"] == "pricing")
    assert a["first_status"] == "unverified" and a["status"] == "verified" and a["path"] == "ledger+raw", a
    assert a["figures"] == ["4.50%"]
    esc = [c for c in backend.calls if c.stage == "escalate"]
    assert len(esc) == 1 and "Applicable Margin" in esc[0].user and len(esc[0].user) < 60_000
    assert esc[0].schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"] == ["pricing"]


def test_incomplete_answer_is_deepened_from_raw_text():
    res, _, backend, _ = run_cascade(thin=True)
    a = next(x for x in res["answers"] if x["qid"] == "cross_default")
    assert a["first_status"] == "verified" and a["status"] == "verified" and a["path"] == "ledger+raw", a
    assert "continuing" in a["answer"]
    esc = next(c for c in backend.calls if c.stage == "escalate")
    assert "[the first answer lacked: when the default is triggered]" in esc.user
    assert "<ledger>\n[F" in esc.user and "exceeding $25,000,000" in esc.user.split("<passages>")[0]


def test_deepening_that_fails_keeps_the_verified_answer():
    res, _, _, _ = run_cascade(thin="repair_fails")
    a = next(x for x in res["answers"] if x["qid"] == "cross_default")
    assert a["status"] == "verified" and a["path"] == "ledger" and a["answer"] == "It is $25,000,000."
    assert not a["problems"] and any("did not verify" in n and "30000000" in n for n in a["notes"])


def test_failed_repair_keeps_the_answer_flagged():
    res, _, _, _ = run_cascade(bad_margin=True, skip="escalate")
    a = next(x for x in res["answers"] if x["qid"] == "pricing")
    assert a["status"] == "unverified" and a["answer"] == "It is 5.25%."
    assert any("numbers not in the quotes: 5.25" in p for p in a["problems"])
    assert any("repair did not verify" in p for p in a["problems"])


def test_failed_synthesis_is_reported_not_hidden():
    res, _, _, _ = run_cascade(skip="synth")
    assert all(a["first_status"] == "unverified" for a in res["answers"])
    assert sum(a["status"] == "verified" for a in res["answers"]) == len(PLANTED)   # repaired from raw passages


def test_budget_cap_sheds_work():
    res, gov, backend, _ = run_cascade(cap=0.004)
    assert gov.spent <= 0.004
    assert gov.report()["shed"]
    assert res["ledger"]["unread_parts"] or any("shed" in " ".join(a["problems"]) for a in res["answers"])


def test_cache_means_nothing_is_paid_twice():
    with tempfile.TemporaryDirectory() as d:
        first, gov1, _, _ = run_cascade(cache=Path(d))
        second, gov2, backend2, _ = run_cascade(cache=Path(d))
        assert gov1.spent > 0 and gov2.spent == 0.0 and not backend2.calls
        assert [a["status"] for a in first["answers"]] == [a["status"] for a in second["answers"]]


def test_whole_document_arm():
    gov = tr.Governor(5.0)
    doc = tr.Doc("acme", "Acme test agreement", make_agreement())
    res = tr.read_whole(tr.MockBackend(gov, responder({})), doc, QUESTIONS)
    assert sum(a["status"] == "verified" for a in res["answers"]) == len(PLANTED)
    assert next(a for a in res["answers"] if a["qid"] == "ecf_sweep")["status"] == "not_found"


def test_section_references_are_not_figures():
    quotes = ["The Applicable Margin is 3.50% per annum."]
    assert tr.missing_numbers("The margin is 3.50%. Section 2.01(a) conflicts with Section 2.02(a); 2.01(a) applies.", [], quotes) == []
    assert tr.missing_numbers("Margin 3.50% under Section 2.13 or 8.03 and Sections 7.02, 2.16(c).", [], quotes) == []
    assert tr.missing_numbers("Margin 3.50%; see Section 7.02, 2.75% applies later.", [], quotes) == ["2.75"]
    assert tr.missing_numbers("Margin 3.50% under Section 6.10 or 5.50 to 1.00.", [], quotes) == ["1", "5.5"]
    assert tr.missing_numbers("Margin 3.50%, Section 6.05(h) sweeps 95% within 360 days.", [], quotes) == ["95", "360"]
    assert tr.missing_numbers("Margin 3.50%. Milestones are in Schedule 6.23 and Exhibit 10.1.", [], quotes) == []


def test_whole_document_routes():
    for route, model in (("whole", tr.OPUS), ("whole_sonnet", tr.SONNET), ("whole_haiku", tr.HAIKU)):
        assert tr.ROUTES[route] == {"whole": model}
    gov = tr.Governor(5.0)                       # 300,000 tokens in one prompt: Haiku pays its long-prompt prices
    assert abs(gov.price(tr.HAIKU, 300_000, 10_000) - (300_000 * 0.50 + 10_000 * 2.50) / 1e6) < 1e-9
    assert abs(gov.price(tr.SONNET, 300_000, 10_000) - (300_000 * 2.00 + 10_000 * 10.00) / 1e6) < 1e-9
    doc = tr.Doc("acme", "Acme Credit Agreement", make_agreement())
    backend = tr.MockBackend(tr.Governor(5.0), responder({}))
    res = tr.read_whole(backend, doc, QUESTIONS, tr.ROUTES["whole_sonnet"]["whole"], "whole_sonnet")
    assert res["arm"] == "whole_sonnet" and res["route"] == {"whole": tr.SONNET}
    assert backend.calls[0].model == tr.SONNET and len(res["answers"]) == len(QUESTIONS)


def _case(tmp: Path, mode: str = "public") -> Path:
    import desk
    case = tmp / "acme"
    assert desk.main(["init", str(case), "--name", "Acme Widgets", "--mode", mode]) == 0
    html = "<html><body>" + "".join(f"<p>{line}</p>" for line in make_agreement().split("\n")) + "</body></html>"
    (case / "documents" / "Acme Credit Agreement.htm").write_text(html)
    return case


def test_case_folder_read_and_ask():
    import desk
    made = []

    def fake_backend(case: Path, budget: float):
        made.append(tr.MockBackend(tr.Governor(budget), responder({}), case / "desk" / "cache"))
        return made[-1]

    real, old = desk.make_backend, tr.CHUNK_CHARS
    desk.make_backend, tr.CHUNK_CHARS = fake_backend, 12_000
    template = Path(tempfile.mkdtemp()) / "t.json"
    template.write_text('{"name": "mini", "questions": ' + __import__("json").dumps(QUESTIONS) + "}")
    try:
        with tempfile.TemporaryDirectory() as d:
            case = _case(Path(d))
            assert desk.main(["read", str(case), "--template", str(template), "--route", "cascade"]) == 0
            page = (case / "desk" / "answers" / "acme_credit_agreement.mini.cascade.md").read_text()
            assert "**Verified.** It is $350,000,000." in page and "(characters " in page
            assert "**Not found.**" in page and "5 verified, 1 not found, 0 unverified" in page
            ledger = (case / "desk" / "ledger" / "acme_credit_agreement.mini.json").read_text()
            assert "$25,000,000" in ledger
            assert desk.main(["read", str(case), "--template", str(template), "--route", "cascade"]) == 0   # unchanged: skipped
            assert not made[-1].calls
            assert desk.main(["read", str(case), "--template", str(template), "--route", "cascade", "--force"]) == 0
            assert not made[-1].calls and made[-1].gov.spent == 0.0                      # forced: answered from the cache
            assert desk.main(["ask", str(case), "What is the margin?"]) == 0
            assert len(list((case / "desk" / "asks").glob("*.md"))) == 1
            assert desk.main(["read", str(case), "--template", str(template)]) == 0      # default route: Sonnet, whole document
            assert made[-1].calls[0].model == tr.SONNET and made[-1].calls[0].stage == "whole"
            assert (case / "desk" / "answers" / "acme_credit_agreement.mini.whole_sonnet.md").exists()
            assert len((case / "desk" / "spend.jsonl").read_text().splitlines()) == 5
            assert desk.main(["status", str(case)]) == 0
    finally:
        desk.make_backend, tr.CHUNK_CHARS = real, old


def test_sealed_case_is_never_sent():
    import desk
    called = []
    real = desk.make_backend
    desk.make_backend = lambda case, budget: called.append(1)
    try:
        with tempfile.TemporaryDirectory() as d:
            case = _case(Path(d), "sealed")
            assert desk.main(["read", str(case)]) == 2
            assert desk.main(["ask", str(case), "What is the margin?"]) == 2
            assert not called and not (case / "desk" / "answers").exists()
    finally:
        desk.make_backend = real


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"ok    {name}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL  {name}: {e}")
    print(f"{len(tests) - failed} of {len(tests)} passed")
    sys.exit(1 if failed else 0)
