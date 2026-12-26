#!/usr/bin/env python3
"""Bake-off: the tiered reader against the strong model reading the whole document.

Ways of answering the same question template about the same documents:

  whole         Claude Opus 5.6 reads the whole document in one request (the simple way).
  cascade       Claude Haiku 5.5 reads every chunk, code verifies the quotes, Opus 5.6 answers
                from the verified ledger, failed answers get one repair pass on raw passages.
  haiku_only    the cascade with Haiku 5.5 in every seat.
  whole_sonnet  Claude Sonnet 5.6 reads the whole document in one request (half Opus's price).
  whole_haiku   Claude Haiku 5.5 reads the whole document in one request, at its dearer
                price for prompts over 100,000 tokens (an eighth of Opus's price).

Every answer from every arm goes through the same code checks (quotes in the document,
numbers in the quotes). The report shows what each arm cost, how many answers verified, and
where the arms disagree; disagreements are for a person to settle by reading the passages,
which are saved next to the results.

The run is described by a request file and capped in dollars. An arm named under "reuse" is
not run again: its answers are taken from the last results.json, as long as the documents are
unchanged, so a change to the cheap arms can be compared with the costly one without paying
for it twice.

    python quant/scripts/desk/bakeoff.py --request quant/research/desk_bakeoff/run_request.json

Environment: ANTHROPIC_API_KEY, SEC_USER_AGENT (documents come from www.sec.gov).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import tiered_reader as tr  # noqa: E402
from distress_text import FetchError, Http  # noqa: E402

REPO = HERE.parents[2]
OUT = REPO / "quant" / "research" / "desk_bakeoff"
ARM_ORDER = ("cascade", "haiku_only", "whole", "whole_sonnet", "whole_haiku")     # cascade first: it fills the cache
ARM_SHARE = {"whole": 0.62, "cascade": 0.31, "haiku_only": 0.07, "whole_sonnet": 0.31, "whole_haiku": 0.09}   # of the budget
ARM_LABEL = {"whole": "Opus reads the whole document", "cascade": "Haiku reads, Opus answers",
             "haiku_only": "Haiku reads, Haiku answers", "whole_sonnet": "Sonnet reads the whole document",
             "whole_haiku": "Haiku reads the whole document"}


def say(msg: str) -> None:
    print(msg, flush=True)


def smoke(cache: Path, models: list[str]) -> tuple[list[str], bool]:
    """One tiny request per model, to prove the call shapes before real money is spent.
    Returns the problems and whether the API accepted the fallback setting."""
    doc = tr.Doc("smoke", "Smoke test letter",
                 "This Letter Agreement is dated as of January 5, 2030 between Alpha Holdings LLC and Beta Bank, N.A.")
    q = [{"id": "date", "question": "What is the date of the agreement?"}]
    gov = tr.Governor(0.10)
    backend = tr.AnthropicBackend(gov, cache)
    problems = []
    for model in models:
        user = tr.WHOLE_USER.format(title=doc.title, text=doc.text, questions="date: " + q[0]["question"])
        reply = backend.run([tr.Call("smoke", "smoke", model, tr.READ_SYSTEM, user, tr.answer_schema(["date"]), 4000)])["smoke"]
        if reply.data is None:
            problems.append(f"{model}: {reply.problem}")
            continue
        ans = tr.check_answer(reply.data["answers"][0], doc, "smoke")
        say(f"  smoke {model}: {ans['status']} \"{ans['answer'][:80]}\" (served by {reply.served_by}, ${reply.usd:.4f})")
        if ans["status"] != "verified":     # the call shape worked; a failed check here is worth seeing, not fatal
            say(f"    checks: {ans['problems']}")
    for note in backend.notes:
        say(f"  note: {note}")
    return problems, backend.fallbacks


def compare(a: dict, b: dict) -> dict:
    """How two answers to the same question relate, as far as code can tell."""
    none_a, none_b = a["status"] == "not_found", b["status"] == "not_found"
    spans_a = [s for s in a["quote_spans"] if s]
    spans_b = [s for s in b["quote_spans"] if s]
    same_passage = any(x[0] < y[1] and y[0] < x[1] for x in spans_a for y in spans_b)
    if none_a and none_b:
        kind = "both_not_found"
    elif none_a != none_b:
        kind = "one_not_found"
    else:
        fa, fb = tr.numbers(" ".join(a["figures"])), tr.numbers(" ".join(b["figures"]))
        if not fa and not fb:
            kind = "text_only"
        elif fa == fb:
            kind = "same_figures"
        elif fa <= fb or fb <= fa:
            kind = "figures_subset"
        elif fa & fb:
            kind = "figures_overlap"
        else:
            kind = "figures_differ"
    return {"kind": kind, "same_passage": same_passage}


def context(doc: tr.Doc, ans: dict, pad: int = 500) -> list[str]:
    return [doc.text[max(0, s[0] - pad):s[1] + pad] for s in ans["quote_spans"] if s][:2]


def tally(results: list[dict]) -> dict:
    answers = [a for r in results for a in r["answers"]]
    return {"answers": len(answers),
            "verified_first_pass": sum(a["first_status"] == "verified" for a in answers),
            "verified": sum(a["status"] == "verified" for a in answers),
            "not_found": sum(a["status"] == "not_found" for a in answers),
            "unverified": sum(a["status"] == "unverified" for a in answers),
            "repaired": sum(a["status"] == "verified" and a["first_status"] != "verified" for a in answers),
            "deepened": sum(a["status"] == "verified" and a["first_status"] == "verified" and a["path"] == "ledger+raw"
                            for a in answers),
            "usd": round(sum(r["usd_total"] for r in results), 4),
            "seconds": round(sum(r["seconds"] for r in results), 1)}


def short(a: dict, n: int = 170) -> str:
    mark = {"verified": "OK", "unverified": "UNVERIFIED", "not_found": "not found"}[a["status"]]
    text = " ".join(a["answer"].split()).replace("|", "/")
    if a["status"] == "not_found":
        return f"*{mark}*"
    tail = "" if a["path"] != "ledger+raw" else " (repaired)" if a["first_status"] != "verified" else " (deepened)"
    return f"**{mark}**{tail}: {text[:n]}{'...' if len(text) > n else ''}"


def write_report(run: dict, docs: dict[str, tr.Doc], questions: list[dict]) -> str:
    arms = run["arms"]
    L = [f"# Desk reader bake-off, {run['finished'][:10]}", "",
         "Generated by `quant/scripts/desk/bakeoff.py`. Full answers, quotes and passages are in `results.json`; "
         "the verified fact ledgers are in `ledgers/`.", "",
         f"Budget cap ${run['budget_usd']:.2f}, spent ${run['spent_usd']:.2f} in this run. "
         f"Question template `{run['template']}` ({len(questions)} questions).", "",
         "## Documents", "", "| Document | Characters | Parts read by Haiku | Ledger facts | Quotes rejected |", "|---|---:|---:|---:|---:|"]
    for d in run["docs"]:
        led = run["ledger"].get(d["id"], {})
        L.append(f"| {d['title']} | {d['chars']:,} | {led.get('parts', '')} | {led.get('facts', '')} | {led.get('rejected_quotes', '')} |")
    L += ["", "## Result by arm", "",
          "| Arm | Answers | Verified first pass | Verified after repair | Deepened from raw text | Not found | Unverified | Cost | Cost per document | Minutes |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in arms:
        t = run["tally"].get(arm)
        if not t:
            continue
        n = max(1, len(run["results"][arm]))
        cost = run["standalone_usd"][arm]
        label = ARM_LABEL[arm] + (f" (reused from the run of {run['reused'][arm][:10]})" if arm in run["reused"] else "")
        L.append(f"| {label} | {t['answers']} | {t['verified_first_pass']} | {t['verified']} | {t.get('deepened', 0)} | "
                 f"{t['not_found']} | {t['unverified']} | ${cost:.2f} | ${cost / n:.3f} | {t['seconds'] / 60:.1f} |")
    L += ["", "Cost is what the arm would cost on its own. The Haiku-only arm reuses the cascade's reading pass from the "
              "cache, so its reading cost is added back here. \"Deepened\" counts verified answers the analyst marked "
              "incomplete that were then replaced by a fuller verified answer from the raw text.", ""]
    if "whole" in run["tally"]:
        L += ["## Agreement with the whole-document arm", "",
              "What code can tell: `same_figures` and `both_not_found` agree; `text_only` answers have no numbers to compare; "
              "the rest need a person. \"Same passage\" counts answers whose quotes overlap in the document.", "",
              "| Arm | same_figures | both_not_found | text_only | figures_subset | figures_overlap | figures_differ | one_not_found | Same passage |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for arm in arms:
            c = run["agreement"].get(arm)
            if c:
                L.append(f"| {ARM_LABEL[arm]} | " + " | ".join(str(c.get(k, 0)) for k in (
                    "same_figures", "both_not_found", "text_only", "figures_subset", "figures_overlap", "figures_differ",
                    "one_not_found", "same_passage")) + " |")
        L.append("")
    L += ["## Spend by stage", "", "| Arm | Stage | Model | Requests | From cache | Shed | Input tokens | Output tokens | Cost |",
          "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for arm in arms:
        for line in run["spend"].get(arm, {}).get("lines", []):
            L.append(f"| {arm} | {line['stage']} | {line['model']} | {line['requests']} | {line['cached']} | {line['shed']} | "
                     f"{line['in']:,} | {line['out']:,} | ${line['usd']:.4f} |")
    L.append("")
    trouble = [f"- {arm}: {s}" for arm in arms for s in run["spend"].get(arm, {}).get("shed", [])]
    trouble += [f"- {arm} / {r['doc']}: part {u['part']} not read ({u['problem']})" for arm in arms
                for r in run["results"].get(arm, []) for u in r.get("ledger", {}).get("unread_parts", [])]
    trouble += [f"- note: {n}" for n in run["notes"]]
    if trouble:
        L += ["## Work that was shed or failed", ""] + trouble + [""]
    for d in run["docs"]:
        L += [f"## {d['title']}", "", "| Question | " + " | ".join(ARM_LABEL[a] for a in arms if a in run["results"]) + " | vs whole |",
              "|---|" + "---|" * (len([a for a in arms if a in run["results"]]) + 1)]
        by = {arm: {a["qid"]: a for r in run["results"][arm] if r["doc"] == d["id"] for a in r["answers"]}
              for arm in arms if arm in run["results"]}
        for q in questions:
            cells = [short(by[arm][q["id"]]) if q["id"] in by[arm] else "(not run)" for arm in by]
            rel = run["review"].get(d["id"], {}).get(q["id"], {})
            L.append(f"| `{q['id']}` | " + " | ".join(cells) + " | " +
                     ", ".join(f"{arm}: {v['kind']}" for arm, v in rel.get("compare", {}).items()) + " |")
        L.append("")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--request", type=Path, default=OUT / "run_request.json")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    req = json.loads(args.request.read_text())
    budget = float(req["budget_usd"])
    arms = [a for a in ARM_ORDER if a in req["arms"]]
    reuse = [a for a in req.get("reuse", []) if a not in arms]
    prior = json.loads((args.out / "results.json").read_text()) if reuse and (args.out / "results.json").exists() else {}
    template = json.loads((HERE / req.get("template", "credit_agreement_questions.json")).read_text())
    questions = template["questions"]
    catalog = {d["id"]: d for d in json.loads((HERE / "bakeoff_docs.json").read_text())}
    wanted = [catalog[i] for i in req["docs"]]
    if not os.environ.get("ANTHROPIC_API_KEY"):
        say("ANTHROPIC_API_KEY is not set")
        return 2
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        say("SEC_USER_AGENT is not set")
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "ledgers").mkdir(exist_ok=True)
    cache = Path(tempfile.mkdtemp(prefix="desk_cache_"))
    say(f"Bake-off: arms {arms}, {len(wanted)} documents, {len(questions)} questions, cap ${budget:.2f}")

    say("Smoke test")
    used = {m for a in arms for m in tr.ROUTES[a].values()}
    problems, fallbacks = smoke(cache, [m for m in (tr.HAIKU, tr.SONNET, tr.OPUS) if m in used])
    if problems:
        say("Smoke test failed, nothing else was sent:\n  " + "\n  ".join(problems))
        return 2

    http, docs, doc_rows = Http(ua), {}, []
    for d in wanted:
        try:
            raw = http.get(d["url"])
        except FetchError as e:
            say(f"  could not fetch {d['id']}: {e}")
            continue
        text = tr.html_to_text(raw)
        docs[d["id"]] = tr.Doc(d["id"], d["title"], text)
        doc_rows.append({"id": d["id"], "title": d["title"], "url": d["url"], "chars": len(text),
                         "sha256": hashlib.sha256(text.encode()).hexdigest()})
        say(f"  {d['id']}: {len(text):,} characters, {len(tr.chunk_text(text, tr.CHUNK_CHARS, tr.OVERLAP_CHARS))} parts")
    if not docs:
        say("No document could be fetched")
        return 2

    results: dict[str, list] = {}
    spend, notes, ledger, reused = {}, [], {}, {}
    same_docs = {d["id"]: d["sha256"] for d in prior.get("docs", [])} == {d["id"]: d["sha256"] for d in doc_rows}
    for arm in reuse:
        if arm in prior.get("results", {}) and same_docs:
            results[arm], spend[arm] = prior["results"][arm], prior["spend"][arm]
            reused[arm] = prior.get("reused", {}).get(arm) or prior["finished"]
            if arm == "cascade":                # its fact ledgers are still on disk from that run
                ledger.update(prior.get("ledger", {}))
            say(f"Arm {arm}: reusing the answers from the run of {reused[arm]}")
        else:
            notes.append(f"{arm}: asked to reuse, but there is no earlier result for the same documents")
    share = sum(ARM_SHARE[a] for a in arms)
    caps = {a: round(budget * ARM_SHARE[a] / share, 2) for a in arms}
    if req.get("arm_caps"):                     # explicit split; it may not add up to more than the budget
        caps = {a: float(req["arm_caps"].get(a, 0)) for a in arms}
        if sum(caps.values()) > budget + 1e-9:
            say(f"arm_caps add up to ${sum(caps.values()):.2f}, more than the budget of ${budget:.2f}")
            return 2

    def write_out() -> dict:
        """Compare the arms run so far and write results.json and report.md. Called after every
        arm, so a run that dies half way still leaves what it paid for."""
        done = [arm for arm in ARM_ORDER if arm in spend]
        review: dict[str, dict] = {}
        agreement = {arm: {} for arm in done if arm != "whole"}
        if "whole" in done:
            for arm in agreement:
                for res in results[arm]:
                    ref = next((r for r in results["whole"] if r["doc"] == res["doc"]), None)
                    if not ref:
                        continue
                    ref_by = {a["qid"]: a for a in ref["answers"]}
                    for a in res["answers"]:
                        c = compare(ref_by[a["qid"]], a)
                        agreement[arm][c["kind"]] = agreement[arm].get(c["kind"], 0) + 1
                        agreement[arm]["same_passage"] = agreement[arm].get("same_passage", 0) + int(c["same_passage"])
                        slot = review.setdefault(res["doc"], {}).setdefault(a["qid"], {"compare": {}, "context": {}})
                        slot["compare"][arm] = c
                        if c["kind"] not in ("same_figures", "both_not_found"):
                            slot["context"]["whole"] = context(docs[res["doc"]], ref_by[a["qid"]])
                            slot["context"][arm] = context(docs[res["doc"]], a)
        standalone = {arm: round(sum(r["usd_total"] for r in results[arm]), 4) for arm in done}
        if "haiku_only" in done and "cascade" in done:
            standalone["haiku_only"] = round(standalone["haiku_only"] + sum(r["usd"]["extract"] for r in results["cascade"])
                                             - sum(r["usd"]["extract"] for r in results["haiku_only"]), 4)
        run = {"finished": datetime.now(timezone.utc).isoformat(timespec="seconds"), "request": req, "budget_usd": budget,
               "spent_usd": round(sum(s["spent_usd"] for arm, s in spend.items() if arm not in reused), 4),
               "template": template["name"], "arms": done, "arms_requested": arms, "reused": reused,
               "docs": doc_rows, "ledger": ledger,
               "tally": {arm: tally(results[arm]) for arm in done}, "standalone_usd": standalone, "agreement": agreement,
               "spend": spend, "notes": notes, "results": {arm: results[arm] for arm in done}, "review": review}
        (args.out / "results.json").write_text(json.dumps(run, indent=1))
        (args.out / "report.md").write_text(write_report(run, docs, questions))
        return run

    run = {"spent_usd": 0.0}
    for arm in arms:
        gov = tr.Governor(caps[arm])
        backend = tr.AnthropicBackend(gov, cache, fallbacks=fallbacks)
        results[arm] = []
        say(f"Arm {arm} (cap ${gov.cap:.2f})")
        for doc in docs.values():
            try:
                if "whole" in tr.ROUTES[arm]:
                    res = tr.read_whole(backend, doc, questions, tr.ROUTES[arm]["whole"], arm)
                else:
                    res = tr.read_cascade(backend, doc, questions, tr.ROUTES[arm], arm)
                    if arm == "cascade" or doc.id not in ledger:
                        ledger[doc.id] = res["ledger"]
                        (args.out / "ledgers" / f"{doc.id}.json").write_text(json.dumps(
                            {"doc": doc.id, "title": doc.title, "facts": res["facts"], "rejected": res["rejected"]}, indent=1))
                    res.pop("facts"), res.pop("rejected")
            except Exception:                   # a bug on one document must not lose the rest of a paid run
                notes.append(f"{arm} / {doc.id} crashed:\n{traceback.format_exc()}")
                say(notes[-1])
                continue
            results[arm].append(res)
            t = tally([res])
            say(f"  {doc.id}: {t['verified']}/{t['answers']} verified ({t['verified_first_pass']} first pass), "
                f"{t['not_found']} not found, {t['unverified']} unverified, ${res['usd_total']:.3f}, {res['seconds']:.0f}s")
        spend[arm] = gov.report()
        for line in spend[arm]["shed"]:
            say(f"  shed: {line}")
        notes += [f"{arm}: {n}" for n in backend.notes]
        run = write_out()
    say(f"Done: ${run['spent_usd']:.2f} of ${budget:.2f}. Report: {args.out / 'report.md'}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
