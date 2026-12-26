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

Arms under test (see tiered_reader.py for how each works):

  double_read      Haiku reads twice, the second time as a section-by-section inventory; the
                   overlap of the two reads estimates how many facts both missed.
  doubt            Haiku answers three times; code compares the three; Sonnet 5.6 gets only the
                   questions that fail a check, disagree or say they are incomplete.
  doubt_hard       the same, and questions marked hard in the template always go to Sonnet.
  combined         double_read and doubt_hard together.
  parts_unchecked  control: in parts, the ledger's quote check off, no second look.
  whole_ledger     control: Haiku pulls facts from the whole document in one request, the
                   ledger's quote check on, no second look.

Every answer from every arm goes through the same code checks (quotes in the document,
numbers in the quotes). The report shows what each arm cost, how many answers verified, how
much of the answer key each arm covers (answer_key.py; keys live in answer_keys/ next to the
results), what was made up as opposed to left out, what was spent on checks that changed
nothing, and where the arms disagree with the reference arm ("reference" in the request,
"whole" by default). Disagreements are for a person to settle by reading the passages, which
are saved next to the results.

The run is described by a request file and capped in dollars. An arm named under "reuse" is
not run again: its answers are taken from the last results.json, as long as the documents are
unchanged, so a change to the cheap arms can be compared with the costly one without paying
for it twice. Reused answers are put through the checks again as the code stands now.

Request keys: budget_usd, arms, docs; optional arm_caps (dollars per arm), reuse, reference,
template, and routes, which changes a route's settings for this run only, for example
{"doubt": {"raw_chars": 40000}} to send the stronger model less raw text.

    python quant/scripts/desk/bakeoff.py --request quant/research/desk_bakeoff/run_request.json

Environment: ANTHROPIC_API_KEY, SEC_USER_AGENT (documents come from www.sec.gov).
"""

from __future__ import annotations

import argparse
import copy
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
import answer_key as ak  # noqa: E402
import tiered_reader as tr  # noqa: E402
from distress_text import FetchError, Http  # noqa: E402

REPO = HERE.parents[2]
OUT = REPO / "quant" / "research" / "desk_bakeoff"
# The arms that read in parts come first and share one reading pass through the cache.
ARM_ORDER = ("cascade", "haiku_only", "double_read", "doubt", "doubt_hard", "combined", "best_of_three", "checks_only",
             "parts_unchecked", "whole_ledger", "whole", "whole_sonnet", "whole_haiku")
ARM_SHARE = {"whole": 0.62, "cascade": 0.31, "haiku_only": 0.07, "whole_sonnet": 0.31, "whole_haiku": 0.09,
             "double_read": 0.07, "doubt": 0.10, "doubt_hard": 0.10, "combined": 0.12, "parts_unchecked": 0.03,
             "whole_ledger": 0.10, "best_of_three": 0.08, "checks_only": 0.09}     # of the budget, when no arm_caps are given
ARM_LABEL = {"whole": "Opus reads the whole document", "cascade": "Haiku reads, Opus answers",
             "haiku_only": "Haiku reads, Haiku answers", "whole_sonnet": "Sonnet reads the whole document",
             "whole_haiku": "Haiku reads the whole document",
             "double_read": "Haiku reads twice, Haiku answers",
             "doubt": "Haiku answers three times, Sonnet on doubt",
             "doubt_hard": "Three tries, Sonnet on doubt and on hard questions",
             "combined": "Two reads, three tries, Sonnet on doubt and on hard questions",
             "best_of_three": "Two reads, best of three Haiku tries, no Sonnet",
             "checks_only": "Two reads, three tries, Sonnet only on failed checks",
             "parts_unchecked": "Control: in parts, ledger quotes not checked",
             "whole_ledger": "Control: whole document, ledger quotes checked"}


def say(msg: str) -> None:
    print(msg, flush=True)


def smoke(cache: Path, models: list[str], verdict: bool = False) -> tuple[list[str], bool]:
    """One tiny request per model, to prove the call shapes before real money is spent.
    With verdict=True the answer format carries the yes / no field the doubt routes use.
    Returns the problems and whether the API accepted the fallback setting."""
    doc = tr.Doc("smoke", "Smoke test letter",
                 "This Letter Agreement is dated as of January 5, 2030 between Alpha Holdings LLC and Beta Bank, N.A.")
    q = [{"id": "date", "question": "What is the date of the agreement?"}]
    gov = tr.Governor(0.10)
    backend = tr.AnthropicBackend(gov, cache)
    problems = []
    for model in models:
        user = tr.WHOLE_USER.format(title=doc.title, text=doc.text, questions="date: " + q[0]["question"])
        system = tr.READ_SYSTEM + (tr.VERDICT_RULE if verdict else "")
        reply = backend.run([tr.Call("smoke", "smoke", model, system, user, tr.answer_schema(["date"], verdict), 4000)])["smoke"]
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


def recheck(res: dict, doc: tr.Doc) -> int:
    """Answers reused from an earlier run were checked by the code as it stood then. Check them
    again as it stands now, so every arm in one report is held to the same checks and carries
    the same fields. Costs nothing. Returns how many answers changed status."""
    changed = 0
    for i, old in enumerate(res["answers"]):
        old.setdefault("notes", [])             # the first run saved neither notes nor gaps
        old.setdefault("gaps", "")
        old.setdefault("first_status", old["status"])
        if old["status"] == "unverified" and not old["found"]:       # a failed request, not an answer
            old.setdefault("bad_quotes", [])
            old.setdefault("unsupported", {"elsewhere": [], "nowhere": []})
            continue
        new = tr.check_answer(old, doc, old["path"])
        carried = [p for p in old["problems"] if p.startswith(("repair did not verify", "request failed"))]
        new["notes"] = old["notes"] + new["notes"]
        if new["status"] == "unverified":       # what the second look ran into still explains the flag
            new["problems"] += [p for p in carried if p not in new["problems"]]
        else:                                   # it passes today's checks: the old trouble is history
            new["notes"] += [f"in the run it came from: {p}" for p in carried]
        if new["status"] != old["status"]:
            changed += 1
            new["notes"].append(f"was {old['status'].replace('_', ' ')} under the checks of the run it came from")
        for k in ("first_status", "tries", "escalated"):
            if k in old:
                new[k] = old[k]
        res["answers"][i] = new
    return changed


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
            "seconds": round(sum(r["seconds"] for r in results), 1),
            "made_up": made_up(results), "checks": checks(results)}


def made_up(results: list[dict]) -> dict | None:
    """What was made up, counted apart from what was left out: quotes that are not in the
    document, by kind, and numbers that sit in no quote, split into those the document has
    somewhere else and those it has nowhere. None for results saved before this was recorded."""
    answers = [a for r in results for a in r["answers"]]
    if not answers or any("bad_quotes" not in a for a in answers):
        return None
    quotes: dict[str, int] = {}
    for a in answers:
        for kind in a["bad_quotes"]:
            quotes[kind] = quotes.get(kind, 0) + 1
    reader: dict[str, int] = {}
    for r in results:
        for kind, n in r.get("ledger", {}).get("rejected_kinds", {}).items():
            reader[kind] = reader.get(kind, 0) + n
    return {"answer_quotes": quotes, "reader_quotes": reader,
            "numbers_elsewhere": sum(len(a["unsupported"]["elsewhere"]) for a in answers),
            "numbers_nowhere": sum(len(a["unsupported"]["nowhere"]) for a in answers)}


def checks(results: list[dict]) -> dict:
    """Every check beyond a first answer, by step: how often it ran, how often it changed the
    answer, what it cost, and what was spent where it changed nothing."""
    out: dict[str, dict] = {}
    for r in results:
        for e in r.get("events", []):
            c = out.setdefault(e["step"], {"times": 0, "changed": 0, "usd": 0.0, "usd_unchanged": 0.0})
            c["times"] += 1
            c["changed"] += int(e["changed"])
            c["usd"] += e["usd"]
            c["usd_unchanged"] += 0.0 if e["changed"] else e["usd"]
    return {step: {k: round(v, 4) if isinstance(v, float) else v for k, v in c.items()} for step, c in out.items()}


def kinds(d: dict[str, int]) -> str:
    return ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(d.items())) or "0"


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
    L += ["", "Cost is what the arm would cost on its own. Arms share requests through the cache (one reading pass serves "
              "every arm that reads in parts), so a request an arm got from the cache is counted here at the price paid for "
              "it the first time. \"Deepened\" counts verified answers that were replaced by a fuller verified answer from "
              "the raw text.", ""]
    if run.get("key_scores"):
        L += ["## Against the answer key", "", f"Scored against {run['keys_are']}. An element is one thing a complete answer "
              "must state; an answer covers it by stating its figures (however written, with room for rounding) or, for an "
              "element in words, by quoting the same place. \"Figures in no key element\" are figures an arm gave that the "
              "key does not have: a find the key lacks, or something made up.", ""]
        L += ak.table({arm: run["key_scores"][arm] for arm in arms if arm in run["key_scores"]}, ARM_LABEL) + [""]
    if any(run["tally"][arm].get("made_up") for arm in arms if arm in run["tally"]):
        L += ["## Made up, as opposed to left out", "",
              "A quote that is not in the document is sorted by code: stitched (real passages joined or cut with an ellipsis), "
              "reworded (most of its wording is there), invented (most of it is not), too short. A number in no quote is "
              "either somewhere else in the document (the answer failed to quote it) or nowhere in it (invented or computed).", "",
              "| Arm | Answer quotes not in the document | Numbers in no quote, but in the document | Numbers nowhere in the document | Reader quotes rejected |",
              "|---|---|---:|---:|---|"]
        for arm in arms:
            m = run["tally"].get(arm, {}).get("made_up")
            if m:
                L.append(f"| {ARM_LABEL[arm]} | {kinds(m['answer_quotes'])} | {m['numbers_elsewhere']} | {m['numbers_nowhere']} | "
                         f"{kinds(m['reader_quotes'])} |")
        L.append("")
    if any(run["tally"][arm].get("checks") for arm in arms if arm in run["tally"]):
        L += ["## Checks that changed nothing", "",
              "Every second read, extra try, second look and escalation, with how often it changed the answer. For a second "
              "read, \"changed\" means it added a fact for that question; for extra tries, that they showed a doubt the "
              "first try alone did not.", "",
              "| Arm | Step | Times | Changed the answer | Changed nothing | Spent | Spent where nothing changed |",
              "|---|---|---:|---:|---:|---:|---:|"]
        for arm in arms:
            for step, c in run["tally"].get(arm, {}).get("checks", {}).items():
                L.append(f"| {ARM_LABEL[arm]} | {step.replace('_', ' ')} | {c['times']} | {c['changed']} | {c['times'] - c['changed']} | "
                         f"${c['usd']:.3f} | ${c['usd_unchanged']:.3f} |")
        L.append("")
    doubles = [(arm, r) for arm in arms for r in run["results"].get(arm, []) if r.get("ledger", {}).get("double_read")]
    if doubles:
        L += ["## Two reads: what both caught, and the estimate of what both missed", "",
              "Facts are matched by where their quotes sit in the document. The estimate is Chapman's capture-recapture "
              "formula. Two reads by the same model tend to miss the same clauses, so it is a floor. It is marked unreliable "
              f"when fewer than {tr.MIN_RECAPTURES} facts were caught by both. The counts for each question are in `results.json`.", "",
              "| Arm | Document | First read | Second read | Both | Seen in all | Estimated missed by both | Plus or minus | Reliable | Facts the second read added |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|---:|"]
        for arm, r in doubles:
            d = r["ledger"]["double_read"]
            a = d["all"]
            L.append(f"| {ARM_LABEL[arm]} | {r['doc']} | {a['read_1']} | {a['read_2']} | {a['both']} | {a['seen']} | "
                     f"{a['estimated_missed']} | {a['sd']} | {'yes' if a['reliable'] else 'no'} | {sum(d['added_by_second_read'].values())} |")
        L.append("")
    ref = run.get("reference", "whole")
    if ref in run["tally"]:
        L += [f"## Agreement with the reference arm ({ARM_LABEL[ref]})", "",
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
        L += [f"## {d['title']}", "", "| Question | " + " | ".join(ARM_LABEL[a] for a in arms if a in run["results"]) + f" | vs {ref} |",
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
    ref = req.get("reference", "whole")          # the arm the others are compared with
    for name, change in req.get("routes", {}).items():
        tr.ROUTES[name] = {**tr.ROUTES[name], **change}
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
    (args.out / "tries").mkdir(exist_ok=True)
    cache = Path(tempfile.mkdtemp(prefix="desk_cache_"))
    say(f"Bake-off: arms {arms}, {len(wanted)} documents, {len(questions)} questions, cap ${budget:.2f}")

    say("Smoke test")
    used = {m for a in arms for m in tr.ROUTES[a].values() if isinstance(m, str)}
    problems, fallbacks = smoke(cache, [m for m in (tr.HAIKU, tr.SONNET, tr.OPUS) if m in used],
                                verdict=any(tr.ROUTES[a].get("tries") for a in arms))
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
    notes_keys = []
    keys = ak.load_keys(args.out / "answer_keys")
    for doc_id, key in list(keys.items()):
        row = next((d for d in doc_rows if d["id"] == doc_id), None)
        if row is None:
            keys.pop(doc_id)
        elif key.get("sha256") and key["sha256"] != row["sha256"]:
            notes_keys.append(f"answer key for {doc_id} was made for another version of the text: not used")
            keys.pop(doc_id)
        elif key.get("kind") == "hand":         # a hand key gets the same code checks as a model answer
            notes_keys += [f"answer key for {doc_id}: {p}" for p in ak.check_key(key, docs[doc_id])]
    if keys:
        say(f"Answer keys for {len(keys)} of {len(docs)} documents ({ak.describe(keys)})")

    results: dict[str, list] = {}
    spend, notes, ledger, reused = {}, list(notes_keys), {}, {}
    same_docs = {d["id"]: d["sha256"] for d in prior.get("docs", [])} == {d["id"]: d["sha256"] for d in doc_rows}
    for arm in reuse:
        if arm in prior.get("results", {}) and same_docs:
            results[arm], spend[arm] = prior["results"][arm], prior["spend"][arm]
            reused[arm] = prior.get("reused", {}).get(arm) or prior["finished"]
            if arm == "cascade":                # its fact ledgers are still on disk from that run
                ledger.update(prior.get("ledger", {}))
            say(f"Arm {arm}: reusing the answers from the run of {reused[arm]}")
            try:                                # on a copy: a bug here must not stop a paid run or half-change the answers
                fresh = copy.deepcopy(results[arm])
                moved = sum(recheck(res, docs[res["doc"]]) for res in fresh)
                results[arm] = fresh
            except Exception:
                notes.append(f"{arm}: the reused answers could not be checked again, so they stand as that run checked them:\n"
                             f"{traceback.format_exc()}")
                say(notes[-1])
                continue
            if moved:
                notes.append(f"{arm}: {moved} reused answers changed status under the current checks (each says so in its notes)")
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
        agreement = {arm: {} for arm in done if arm != ref}
        if ref in done:
            for arm in agreement:
                for res in results[arm]:
                    base = next((r for r in results[ref] if r["doc"] == res["doc"]), None)
                    if not base:
                        continue
                    ref_by = {a["qid"]: a for a in base["answers"]}
                    for a in res["answers"]:
                        c = compare(ref_by[a["qid"]], a)
                        agreement[arm][c["kind"]] = agreement[arm].get(c["kind"], 0) + 1
                        agreement[arm]["same_passage"] = agreement[arm].get("same_passage", 0) + int(c["same_passage"])
                        slot = review.setdefault(res["doc"], {}).setdefault(a["qid"], {"compare": {}, "context": {}})
                        slot["compare"][arm] = c
                        if c["kind"] not in ("same_figures", "both_not_found"):
                            slot["context"][ref] = context(docs[res["doc"]], ref_by[a["qid"]])
                            slot["context"][arm] = context(docs[res["doc"]], a)
        # What each arm costs on its own. Arms share requests through the cache, and a reply from the
        # cache cost that arm nothing, so each result also says what its requests cost when they were
        # paid for. Results saved before that was recorded get the reading pass added back instead.
        paid: dict[tuple[str, str], float] = {}
        for arm in done:
            for r in results[arm]:
                paid[r["doc"], "extract"] = max(paid.get((r["doc"], "extract"), 0.0), r["usd"].get("extract", 0.0))
        standalone = {arm: round(sum(r["usd_alone_total"] if "usd_alone_total" in r else
                                     r["usd_total"] + (paid[r["doc"], "extract"] - r["usd"]["extract"] if "extract" in r["usd"] else 0.0)
                                     for r in results[arm]), 4) for arm in done}
        run = {"finished": datetime.now(timezone.utc).isoformat(timespec="seconds"), "request": req, "budget_usd": budget,
               "spent_usd": round(sum(s["spent_usd"] for arm, s in spend.items() if arm not in reused), 4),
               "template": template["name"], "arms": done, "arms_requested": arms, "reused": reused, "reference": ref,
               "key_scores": ak.score_run({"results": {arm: results[arm] for arm in done}}, keys) if keys else {},
               "keys_are": ak.describe(keys) if keys else "",
               "docs": doc_rows, "ledger": ledger,
               "tally": {arm: tally(results[arm]) for arm in done}, "standalone_usd": standalone, "agreement": agreement,
               "spend": spend, "notes": notes, "results": {arm: results[arm] for arm in done}, "review": review}
        (args.out / "results.json").write_text(json.dumps(run, indent=1))
        (args.out / "report.md").write_text(write_report(run, docs, questions))
        return run

    broke = False
    for arm in arms:
        gov = tr.Governor(caps[arm])
        backend = tr.AnthropicBackend(gov, cache, fallbacks=fallbacks)
        results[arm] = []
        say(f"Arm {arm} (cap ${gov.cap:.2f})")
        for doc in docs.values():
            try:
                res = tr.read(backend, doc, questions, arm)
                if "tries_all" in res:          # every first answer, kept out of results.json for its size
                    (args.out / "tries" / f"{doc.id}.{arm}.json").write_text(
                        json.dumps({"doc": doc.id, "arm": arm, "tries": res.pop("tries_all")}, indent=1))
                if "facts" in res:
                    route = tr.ROUTES[arm]
                    plain = route.get("reads", 1) == 1 and route.get("verify", True) and route.get("split", True)
                    saved = {"doc": doc.id, "title": doc.title, "facts": res.pop("facts"), "rejected": res.pop("rejected")}
                    if not plain:               # a ledger built another way is kept beside the plain one
                        (args.out / "ledgers" / f"{doc.id}.{arm}.json").write_text(json.dumps(saved, indent=1))
                    elif arm == "cascade" or doc.id not in ledger:
                        ledger[doc.id] = res["ledger"]
                        (args.out / "ledgers" / f"{doc.id}.json").write_text(json.dumps(saved, indent=1))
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
        try:
            write_out()
        except Exception:                       # a bug in the report must not lose answers that were paid for
            broke = True
            notes.append(f"the report could not be written after {arm}:\n{traceback.format_exc()}")
            say(notes[-1])
            (args.out / "results_raw.json").write_text(json.dumps({"results": results, "spend": spend, "notes": notes}, indent=1))
    paid = sum(s["spent_usd"] for arm, s in spend.items() if arm not in reused)
    say(f"Done: ${paid:.2f} of ${budget:.2f}. Report: {args.out / 'report.md'}")
    return 1 if broke else 0

if __name__ == "__main__":
    sys.exit(main())
