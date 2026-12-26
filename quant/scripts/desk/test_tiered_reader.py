#!/usr/bin/env python3
"""Offline tests for tiered_reader.py. No network, no API key, no cost.

    python quant/scripts/desk/test_tiered_reader.py

The model is replaced by MockBackend: a small rule-based "reader" that finds
planted sentences in a made-up agreement, and an "analyst" that answers from
whatever the ledger or the passages contain. Faults are planted on purpose:
the reader invents one quote, the analyst's first answer on the margin can
carry a number that is not in its quote, and its first answer on the
cross-default can be marked incomplete. For the routes under test, a second
reader catches a sentence the first one misses, and one of three first answers
can be made to disagree with the other two.
"""

from __future__ import annotations

import json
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


# A sentence only the second reader (the inventory pass) catches.
SECOND_ONLY = {"facilities": "No Incremental Facility may exceed $75,000,000 in aggregate principal amount at any time outstanding."}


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
        if call.stage in ("extract", "extract_whole"):
            facts = find(call.user)
            if 'part="1 of' in call.user:
                facts.append({"qid": "ecf_sweep", "fact": "There is a 50% sweep.", "where": "invented",
                              "quote": "The Borrower shall prepay the Loans with 50% of Excess Cash Flow each year."})
            return {"facts": facts}
        if call.stage == "inventory":           # the second reader: shorter quotes, one extra catch, one miss, some noise
            facts = [dict(f, quote=f["quote"][12:]) for f in find(call.user) if f["qid"] != "date"]
            for qid, sentence in SECOND_ONLY.items():
                if tr.norm(sentence) in tr.norm(call.user):
                    facts.append({"qid": qid, "fact": sentence, "quote": sentence, "where": "planted"})
            if tr.norm(FILLER) in tr.norm(call.user):
                facts.append({"qid": "other", "fact": "Delivery of documents.", "quote": FILLER[:90], "where": "filler"})
            return {"facts": facts}
        qids = call.schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"]
        if state.get("skip") and call.stage == state["skip"]:
            return "schema_enforcement_failed"
        out = {q: answer(q, call.user, call.stage == "synth") for q in qids}
        if call.key.endswith(":try2") and state.get("split_found") in out:      # one of three says "not found"
            out[state["split_found"]] = answer(state["split_found"], "", True)
        if call.key.endswith(":try3") and state.get("split_figure") in out:     # one of three gives another number
            out[state["split_figure"]].update(answer="It is 5.25%.", figures=["5.25%"])
        return {"answers": list(out.values())}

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


def run_route(name: str, questions: list[dict] | None = None, text: str | None = None, cap: float = 5.0, **state):
    gov = tr.Governor(cap)
    backend = tr.MockBackend(gov, responder(state))
    doc = tr.Doc("acme", "Acme test agreement", text or make_agreement())
    old = tr.CHUNK_CHARS
    tr.CHUNK_CHARS = 12_000
    try:
        res = tr.read(backend, doc, questions or QUESTIONS, name)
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
        # The cache remembers what each reply cost, so a read served from it still knows its own price.
        assert second["usd_total"] == 0.0 and second["usd_alone"] == first["usd"] == first["usd_alone"]
        assert second["usd_alone_total"] == first["usd_total"] > 0
        for path in Path(d).glob("*.json"):                              # cache files from before the cost was kept
            path.write_text(json.dumps(json.loads(path.read_text())["reply"]))
        third, gov3, backend3, _ = run_cascade(cache=Path(d))
        assert gov3.spent == 0.0 and not backend3.calls and third["usd_alone_total"] == 0.0
        assert [a["status"] for a in first["answers"]] == [a["status"] for a in third["answers"]]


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


def test_number_check_rounding_and_basis_points():
    ok = lambda answer, quote: tr.number_check(answer, [], [quote])      # noqa: E731
    assert tr.number_check("", ["$1.2 billion"], ["Commitments of 1,200 million"]) == ([], [])          # same number
    assert ok("about $1.2 billion", "a total of $1,235,000,000") == ([], ["1200000000 stands for 1235000000"])
    assert ok("$1.4 billion", "a total of $1,340,000,000") == (["1400000000"], [])                      # 1.34 rounds to 1.3
    assert ok("$1 billion", "a total of $1,400,000,000") == (["1000000000"], [])                        # rounds, but 40% away
    assert ok("approximately 4.5x", "shall not exceed 4.47 to 1.00")[0] == []
    assert ok("about 100 days", "within 60 days") == (["100"], [])
    assert ok("$350,000,000", "$350.4 million")[0] == ["350000000"]                                     # exact figures stay exact
    assert ok("a margin of 350 bps", "plus 3.50% per annum") == ([], [])
    assert ok("a margin of 3.50%", "plus 350 basis points") == ([], [])
    assert ok("a margin of 350 bps", "plus 3.75% per annum") == (["350"], [])


def test_quote_kinds():
    doc = tr.Doc("acme", "Acme", make_agreement())
    a, b = PLANTED["maturity"], PLANTED["pricing"]
    assert tr.quote_kind(doc.ntext, "March 3") == "too_short"
    assert tr.quote_kind(doc.ntext, a[:40] + " ... " + b[20:70]) == "stitched"
    assert tr.quote_kind(doc.ntext, "... " + b[20:70]) == "stitched"
    assert tr.quote_kind(doc.ntext, a.replace("fifth", "5th")) == "reworded"
    assert tr.quote_kind(doc.ntext, "The Borrower shall prepay the Loans with 50% of Excess Cash Flow each year.") == "invented"


def test_unsupported_numbers_are_split_from_invented_ones():
    doc = tr.Doc("acme", "Acme", make_agreement())
    raw = {"qid": "pricing", "found": True, "answer": "The margin is 4.50%, the facility is $350,000,000 and the floor is 0.75%.",
           "figures": ["4.50%", "$350,000,000", "0.75%"], "quotes": [PLANTED["pricing"], "A floor of 0.75% applies to all Loans."]}
    ans = tr.check_answer(raw, doc, "test")
    assert ans["status"] == "unverified" and ans["bad_quotes"] == ["invented"], ans
    assert ans["unsupported"] == {"elsewhere": ["350000000"], "nowhere": ["0.75"]}, ans["unsupported"]


def test_chapman_and_merge_reads():
    c = tr.chapman(20, 18, 12)
    assert c["seen"] == 26 and 29 < c["estimated_total"] < 30 and c["reliable"], c
    assert tr.chapman(3, 2, 0)["estimated_total"] == 11 and not tr.chapman(3, 2, 0)["reliable"]       # defined at zero overlap
    fact = lambda qid, a, b: {"qid": qid, "fact": "f", "quote": "q", "where": "w", "part": 1, "span": [a, b]}   # noqa: E731
    first = [fact("pricing", 100, 200), fact("maturity", 500, 600), fact("date", 900, 950)]
    second = [fact("facilities", 120, 220),       # overlaps the pricing quote: the same catch, whatever its tag
              fact("maturity", 590, 700),         # shares 10 characters with the maturity quote: not the same catch
              fact("other", 2000, 2100),          # bears on no question: outside the counts
              fact("pricing", 3000, 3100)]        # only the second read caught it
    joined = merge = tr.merge_reads(first, second, ["pricing", "maturity", "date", "facilities"])
    assert joined["stats"]["all"] | {"sd": 0, "estimated_total": 0, "estimated_missed": 0} == {
        "read_1": 3, "read_2": 3, "both": 1, "seen": 5, "estimated_total": 0, "estimated_missed": 0, "sd": 0,
        "reliable": False}, joined["stats"]["all"]
    assert joined["stats"]["by_question"]["pricing"]["both"] == 1 and joined["stats"]["by_question"]["pricing"]["read_2"] == 2
    assert joined["stats"]["added_by_second_read"] == {"facilities": 1, "maturity": 1, "pricing": 1}
    assert [f["span"][0] for f in merge["facts"]] == [100, 120, 500, 590, 900, 3000]                   # "other" is left out
    assert [f["n"] for f in merge["facts"]] == [1, 2, 3, 4, 5, 6] and [f["read"] for f in merge["facts"]] == [1, 2, 1, 2, 1, 2]


def test_double_read_route():
    text = make_agreement() + "\n" + SECOND_ONLY["facilities"] + "\n" + FILLER
    res, gov, backend, doc = run_route("double_read", text=text)
    stages = [c.stage for c in backend.calls]
    first = [c for c in backend.calls if c.stage == "extract"]
    second = [c for c in backend.calls if c.stage == "inventory"]
    assert second and "extract" in stages and stages.count("synth") == 1
    assert len(second[0].user) < len(first[0].user) * 0.7                # the second read starts on a shorter first chunk
    tags = lambda c: c.schema["properties"]["facts"]["items"]["properties"]["qid"]["enum"]      # noqa: E731
    assert "other" in tags(second[0]) and "other" not in tags(first[0])
    stats = res["ledger"]["double_read"]
    assert stats["all"]["read_1"] == 5 and stats["all"]["read_2"] == 5 and stats["all"]["both"] == 4, stats["all"]
    assert not stats["all"]["reliable"]                                  # four facts caught by both: too few to act on
    assert stats["added_by_second_read"] == {"facilities": 1}, stats
    added = [f for f in res["facts"] if f["read"] == 2]
    assert len(added) == 1 and "$75,000,000" in added[0]["quote"]
    assert "$75,000,000" in next(c for c in backend.calls if c.stage == "synth").user
    ev = {e["qid"]: e for e in res["events"] if e["step"] == "second_read"}
    assert ev["facilities"]["changed"] and not ev["pricing"]["changed"] and len(ev) == len(QUESTIONS)
    assert res["usd"]["inventory"] > 0 and abs(res["usd_total"] - gov.spent) < 1e-3


def test_three_tries_that_agree_are_not_escalated():
    res, gov, backend, doc = run_route("doubt")
    tries = [c for c in backend.calls if c.stage == "synth"]
    assert len(tries) == 3 and len({c.user for c in tries}) == 3         # three requests, the ledger in three orders
    assert {c.model for c in tries} == {tr.HAIKU} and "verdict" in str(tries[0].schema)
    assert not [c for c in backend.calls if c.stage == "escalate"]
    by = {a["qid"]: a for a in res["answers"]}
    assert all(a["tries"]["agree"] and not a["escalated"] for a in by.values())
    assert by["pricing"]["status"] == "verified" and by["ecf_sweep"]["status"] == "not_found"
    extra = [e for e in res["events"] if e["step"] == "extra_tries"]
    assert len(extra) == len(QUESTIONS) and not any(e["changed"] for e in extra)   # the two extra tries bought nothing


def test_tries_that_disagree_go_to_the_stronger_model():
    res, gov, backend, doc = run_route("doubt", split_found="maturity", split_figure="pricing")
    esc = [c for c in backend.calls if c.stage == "escalate"]
    assert len(esc) == 1 and esc[0].model == tr.SONNET
    assert esc[0].schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"] == ["maturity", "pricing"]
    assert "the first answers disagreed: some gave 4.50%, 5.25% and others did not" in esc[0].user
    assert "settle exactly that from the text" in esc[0].user
    by = {a["qid"]: a for a in res["answers"]}
    assert by["maturity"]["tries"]["doubts"] == ["the first answers disagree on whether the text settles it"]
    assert by["pricing"]["tries"]["doubts"] == ["the first answers disagree on the figures"]
    assert by["pricing"]["tries"]["statuses"] == ["verified", "verified", "unverified"]
    assert by["pricing"]["status"] == "verified" and by["pricing"]["path"] == "ledger+raw" and "4.50%" in by["pricing"]["figures"]
    assert by["date"]["path"] == "ledger" and not by["date"]["escalated"]
    ev = {(e["step"], e["qid"]): e for e in res["events"]}
    assert ev[("extra_tries", "pricing")]["changed"] and not ev[("extra_tries", "date")]["changed"]
    assert not ev[("escalate", "pricing")]["changed"]                    # the stronger model confirmed the first answer
    assert ("escalate", "date") not in ev and abs(res["usd_total"] - gov.spent) < 1e-3


def test_hard_questions_go_straight_to_the_stronger_model():
    hard = [dict(q, hard=True) if q["id"] == "cross_default" else q for q in QUESTIONS]
    res, gov, backend, doc = run_route("doubt", questions=hard)
    assert not [c for c in backend.calls if c.stage == "escalate"]       # the plain doubt route ignores the mark
    res, gov, backend, doc = run_route("doubt_hard", questions=hard)
    esc = [c for c in backend.calls if c.stage == "escalate"]
    assert len(esc) == 1 and esc[0].schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"] == ["cross_default"]
    a = next(a for a in res["answers"] if a["qid"] == "cross_default")
    assert a["escalated"] == ["the question is marked hard"] and a["status"] == "verified" and a["path"] == "ledger+raw"
    res, gov, backend, doc = run_route("combined", questions=hard, split_figure="pricing")
    assert {c.stage for c in backend.calls} == {"extract", "inventory", "synth", "escalate"}


def test_routes_that_cut_the_stronger_model_back():
    # pricing: no try passes the checks. maturity: one try of three says "not found".
    res, gov, backend, doc = run_route("checks_only", bad_margin=True, split_found="maturity")
    esc = [c for c in backend.calls if c.stage == "escalate"]
    assert len(esc) == 1 and esc[0].model == tr.SONNET
    assert esc[0].schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"] == ["pricing"]
    assert {c.stage for c in backend.calls} == {"extract", "inventory", "synth", "escalate"}
    by = {a["qid"]: a for a in res["answers"]}
    assert by["pricing"]["first_status"] == "unverified" and by["pricing"]["status"] == "verified"
    assert by["pricing"]["path"] == "ledger+raw" and "4.50%" in by["pricing"]["figures"]
    assert by["maturity"]["escalated"] == ["the first answers disagree on whether the text settles it"]
    assert by["maturity"]["path"] == "ledger" and by["maturity"]["status"] == "verified" and by["maturity"]["tries"]["picked"] == 1
    assert by["maturity"]["notes"] == ["not escalated: this route does not send that kind of doubt to a stronger model"]
    assert not by["date"]["escalated"] and not by["date"]["notes"]
    # Every first answer is handed back, as it stood before anything was settled.
    assert [t["status"] for t in res["tries_all"]["pricing"]] == ["unverified"] * 3
    assert [t["status"] for t in res["tries_all"]["maturity"]] == ["verified", "not_found", "verified"]
    assert all("tries" not in t and "escalated" not in t for ts in res["tries_all"].values() for t in ts)

    res, gov, backend, doc = run_route("best_of_three", bad_margin=True, split_found="maturity")
    assert {c.stage for c in backend.calls} == {"extract", "inventory", "synth"} and {c.model for c in backend.calls} == {tr.HAIKU}
    by = {a["qid"]: a for a in res["answers"]}
    assert by["pricing"]["status"] == "unverified" and by["pricing"]["escalated"] == ["no first answer passed the checks"]
    assert by["pricing"]["notes"][-1].startswith("not escalated: this route does not send")
    assert by["maturity"]["status"] == "verified" and not [e for e in res["events"] if e["step"] == "escalate"]
    assert abs(res["usd_total"] - gov.spent) < 1e-3


def test_raw_text_budget_goes_to_the_highest_priority_questions():
    hard = [dict(q, hard=True) if q["id"] == "cross_default" else q for q in QUESTIONS]
    old = tr.ESCALATE_CHARS
    tr.ESCALATE_CHARS = 8_000            # room for one question's passages
    try:
        res, gov, backend, doc = run_route("doubt_hard", questions=hard, split_found="date")
    finally:
        tr.ESCALATE_CHARS = old
    esc = [c for c in backend.calls if c.stage == "escalate"]
    assert esc[0].schema["properties"]["answers"]["items"]["properties"]["qid"]["enum"] == ["cross_default"]
    date = next(a for a in res["answers"] if a["qid"] == "date")
    assert date["notes"] == ["not escalated: the raw-text budget was used up"] and date["status"] == "verified"


def test_doubts_are_found_in_code():
    def ans(figures, spans, found=True, verdict="n/a"):
        return {"found": found, "figures": figures, "quote_spans": spans, "verdict": verdict, "status": "verified"}
    assert tr.doubts([ans(["$1.2 billion"], [[10, 90]]), ans(["1,200 million"], [[40, 120]]), ans(["$1,200,000,000"], [[0, 50]])]) == []
    assert tr.doubts([ans(["$1.2 billion"], [[10, 90]]), ans(["$1,235,000,000"], [[40, 120]])]) == []            # rounding room
    assert tr.doubts([ans(["350 bps"], [[10, 90]]), ans(["3.50%"], [[40, 120]])]) == []
    assert tr.doubts([ans(["50%"], [[10, 90]]), ans(["50%", "25%"], [[40, 120]])]) == ["the first answers disagree on the figures"]
    assert tr.doubts([ans([], [[10, 90]], verdict="yes"), ans([], [[40, 120]], verdict="no")]) == ["the first answers disagree on yes or no"]
    assert tr.doubts([ans(["50%"], [[10, 90]]), ans(["50%"], [[400, 520]])]) == ["the first answers quote different places"]
    assert tr.doubts([ans([], [], found=False), ans([], [], found=False)]) == []
    assert tr.same_answer(ans(["$1.2 billion"], [[10, 90]]), ans(["1,200 million"], [[400, 500]]))
    assert not tr.same_answer(ans([], [[10, 90]]), ans([], [[400, 500]]))           # no figures: the place decides


def test_second_look_finds_the_definition_a_first_answer_lacked():
    floor = "\u201cFloor\u201d means a rate of interest equal to 0.00% per annum."
    text = "\n".join([FILLER] * 300 + [floor] + [FILLER] * 300 + [PLANTED["pricing"]] + [FILLER] * 50)
    doc = tr.Doc("acme", "Acme", text)
    q = {"id": "pricing", "question": "What is the margin?", "hints": ["Applicable Margin"]}
    assert tr.terms_in("the first answer lacked: the definition of Floor and of \u201cBenchmark Replacement\u201d") == [
        "Floor", "Benchmark Replacement"]
    plain = tr.passages_for(doc, q, [], 7_000)
    assert not any("0.00%" in doc.text[a:b] for a, b in plain)
    wins = tr.passages_for(doc, q, [], 7_000, tr.terms_in("the first answer lacked: the level of the Floor"))
    assert "0.00% per annum" in doc.text[wins[0][0]:wins[0][1]]                     # the definition comes first
    assert any("4.50% per annum" in doc.text[a:b] for a, b in wins)                 # and the question's own term is still there


def test_control_routes():
    res, gov, backend, doc = run_route("parts_unchecked")
    synth = next(c for c in backend.calls if c.stage == "synth")
    assert "50% of Excess Cash Flow each year" in synth.user                        # the invented quote was not filtered out
    assert "have not been checked" in synth.system and "was checked by code" not in synth.system
    assert not [c for c in backend.calls if c.stage == "escalate"]
    assert res["ledger"]["rejected_kinds"] == {"invented": 1}
    assert [f["qid"] for f in res["facts"] if f["span"] is None] == ["ecf_sweep"]    # kept, and marked as not located
    res, gov, backend, doc = run_route("whole_ledger", bad_margin=True)
    whole = [c for c in backend.calls if c.stage == "extract_whole"]
    assert len(whole) == 1 and len(whole[0].user) > len(doc.text) and res["ledger"]["parts"] == 1
    assert [c.stage for c in backend.calls] == ["extract_whole", "synth"]            # no second look, even for a failed check
    assert next(a for a in res["answers"] if a["qid"] == "pricing")["status"] == "unverified"
    assert "was checked by code" in tr.SYNTH_SYSTEM                                  # the sentence the control swaps out


def test_answer_key_pool_score_and_gap():
    import answer_key as ak
    doc = tr.Doc("acme", "Acme test agreement", make_agreement())
    full = tr.read_whole(tr.MockBackend(tr.Governor(5.0), responder({})), doc, QUESTIONS)
    thin = tr.read_whole(tr.MockBackend(tr.Governor(5.0), responder({})), doc, QUESTIONS)
    by = {a["qid"]: a for a in thin["answers"]}
    by["maturity"].update(found=False, figures=[], answer="The text does not say.")                          # one arm misses it
    by["pricing"].update(answer="The margin is 450 bps.", figures=["450 bps"])                                # the same rate, written another way
    by["facilities"].update(answer="About $0.35 billion and $9,000,000.", figures=["about $0.35 billion", "$9,000,000"])
    thin["answers"] = [tr.check_answer(a, doc, "whole document") for a in thin["answers"]]
    assert [a["status"] for a in thin["answers"]] == ["verified", "unverified", "not_found", "verified", "verified", "not_found"]
    run = {"docs": [{"id": "acme", "title": doc.title, "sha256": "x"}], "template": "mini",
           "results": {"full": [full], "thin": [thin]}}
    keys = ak.pool(run)
    key = keys["acme"]
    assert key["kind"] == "pooled_draft" and key["checked_by"] is None and not key["blind"]
    assert [e["figures"] for e in key["questions"]["pricing"]["elements"]] == [["4.50%"]]                    # 450 bps is not a second element
    assert key["questions"]["maturity"]["elements"][0]["from"] == ["full"] and key["questions"]["maturity"]["said_not_found"] == ["thin"]
    assert not key["questions"]["ecf_sweep"]["found"] and not key["questions"]["ecf_sweep"]["elements"]
    scores = ak.score_run(run, keys)
    assert scores["full"]["total"]["covered_verified"] == scores["full"]["total"]["elements"] == 5
    t = scores["thin"]["total"]
    # The flagged facilities answer states the $350,000,000 (as "$0.35 billion"), so it counts under "any answer" only;
    # its $9,000,000 is in no element.
    assert (t["covered_verified"], t["covered"], t["not_in_key"], t["absent_agrees"]) == (3, 4, 1, 1), t
    assert scores["thin"]["by_question"]["acme"]["maturity"]["missed"] == ["March 3, 2036"]
    assert "| thin | 5 | 3 | 60% | 4 | 1 |" in "\n".join(ak.table(scores))
    # A hand key gets the same code checks as a model answer, and wins over a pooled draft.
    hand = ak.blank("acme", doc.title, QUESTIONS, "mini")
    assert ak.score_run(run, {"acme": hand})["full"]["total"]["elements"] == 0                             # empty elements score nothing
    hand["questions"]["pricing"]["elements"] = [
        {"say": "Term SOFR margin", "figures": ["4.50%"], "quote": PLANTED["pricing"], "status": "unchecked"},
        {"say": "Base rate margin", "figures": ["3.50%"], "quote": "3.50% per annum in the case of Base Rate Loans", "status": "unchecked"}]
    hand["questions"]["maturity"]["elements"] = [{"say": "Maturity", "figures": ["March 3, 2037"], "quote": PLANTED["maturity"]}]
    problems = ak.check_key(hand, doc)
    assert problems == ["maturity element 1: figures not in its quote: 2037",
                        "pricing element 2: quote not in the document (invented)"], problems
    assert hand["questions"]["pricing"]["elements"][0]["span"] == list(doc.ntext.find(PLANTED["pricing"]))
    g = ak.gap(hand, key)
    assert g["only_in_blind"] == {"maturity": ["Maturity"], "pricing": ["Base rate margin"]}, g      # what the drafts would have hidden
    assert g["only_in_draft"]["maturity"] == ["March 3, 2036"] and "pricing" not in g["only_in_draft"], g
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "acme.pooled.json").write_text(json.dumps(key))
        (Path(d) / "acme.hand.json").write_text(json.dumps(hand))
        assert ak.load_keys(Path(d))["acme"]["kind"] == "hand" and ak.load_keys(Path(d), "pooled_draft")["acme"]["kind"] == "pooled_draft"


def test_reused_answers_are_checked_again():
    import bakeoff
    doc = tr.Doc("acme", "Acme test agreement", make_agreement())
    res = tr.read_whole(tr.MockBackend(tr.Governor(5.0), responder({})), doc, QUESTIONS)
    by = {a["qid"]: a for a in res["answers"]}
    for a in res["answers"]:                                 # as the first run saved them: without the newer fields
        a.pop("bad_quotes"), a.pop("unsupported"), a.pop("notes"), a.pop("gaps")
    shed = "repair did not verify: request failed: shed: budget cap reached"
    by["pricing"].update(answer="The margin is 450 bps.", figures=["450 bps"], status="unverified",
                         problems=["numbers not in the quotes: 450", shed])      # what the earlier number check said
    by["facilities"].update(figures=["$350,000,000", "$75,000,000"])             # and one it would have caught either way
    by["maturity"].update(answer=by["maturity"]["answer"] + " The fee is 9.99%.", status="unverified",
                          problems=["numbers not in the quotes: 9.99", shed])    # still fails: the old trouble stays a problem
    by["date"].update(found=False, status="unverified", problems=["request failed: overloaded"])
    assert bakeoff.recheck(res, doc) == 2
    by = {a["qid"]: a for a in res["answers"]}
    assert by["pricing"]["status"] == "verified" and by["pricing"]["problems"] == []
    assert by["pricing"]["notes"] == ["in the run it came from: " + shed, "was unverified under the checks of the run it came from"]
    assert by["facilities"]["status"] == "unverified" and by["facilities"]["unsupported"] == {"elsewhere": [], "nowhere": ["75000000"]}
    assert by["maturity"]["status"] == "unverified" and by["maturity"]["problems"] == ["numbers not in the quotes: 9.99", shed]
    assert by["date"]["status"] == "unverified" and by["date"]["problems"] == ["request failed: overloaded"]
    assert all(k in a for a in res["answers"] for k in ("bad_quotes", "unsupported", "first_status", "notes", "gaps"))
    assert bakeoff.tally([res])["made_up"] is not None       # every reused answer now carries what the report reads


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
