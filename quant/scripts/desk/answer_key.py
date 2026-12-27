#!/usr/bin/env python3
"""Answer keys for the reader tests: what a complete answer has to contain.

"Verified" only says that an answer's quotes are in the document and its numbers are in
its quotes. It does not say the answer is complete. A key lists, for one document and one
question, the elements a complete answer must state, each with its figures and a quote
that locates it. An answer covers an element when it states the element's figures (the
same number however it is written, with room for rounding) or, for an element without
figures, when it quotes the same place or names the element's `must` strings.

Two kinds of key, never to be confused:

  pooled draft   built by code from the verified answers of every route in a results.json.
                 It measures each route against the union of what all routes found. It is
                 circular (a route always covers its own finds) and it cannot see what every
                 route missed. Nobody has checked it.
  hand key       written from the document by a person, or by a model and then checked by a
                 person. `blind: true` means it was written before its author saw any model
                 answer for that document. Each element says who wrote it and who checked it.

Commands

    answer_key.py pool  --results quant/research/desk_bakeoff/results.json --out quant/research/desk_bakeoff/answer_keys
    answer_key.py blank --doc red_robin --out quant/research/desk_bakeoff/answer_keys
    answer_key.py check --key KEY.json --text DOCUMENT.txt
    answer_key.py score --results quant/research/desk_bakeoff/results.json --keys quant/research/desk_bakeoff/answer_keys
    answer_key.py gap   --blind HAND.json --draft POOLED.json

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tiered_reader as tr  # noqa: E402

SKIP = ("wrong", "not_needed")          # element statuses a reviewer can set to take an element out of the score


def fig_nums(figures: list[str]) -> list[tr.Num]:
    """The numbers in a list of figures, without section references ("Section 7.11" is not a figure)."""
    return [n for n, _ in tr._nums(" ; ".join(tr._SECTION_RE.sub(" ", f) for f in figures))]


def _id(figure: str) -> tuple[str, ...]:
    """What makes two figure strings the same figure: their numbers, a rate in basis points as a percentage."""
    return tuple(sorted(n.alts[-1] for n in fig_nums([figure])))


# ----------------------------------------------------------------- building keys

def pool(run: dict) -> dict[str, dict]:
    """One draft key per document, from the verified answers of every arm in a results.json."""
    keys = {}
    for d in run["docs"]:
        qs: dict[str, dict] = {}
        for arm, results in run["results"].items():
            for res in results:
                if res["doc"] != d["id"]:
                    continue
                for a in res["answers"]:
                    slot = qs.setdefault(a["qid"], {"found": False, "elements": [], "said_not_found": []})
                    if a["status"] == "not_found":
                        slot["said_not_found"].append(arm)
                    if a["status"] != "verified":
                        continue
                    slot["found"] = True
                    figs = [f for f in a.get("figures", []) if _id(f)]
                    for f in figs:
                        el = next((e for e in slot["elements"] if e.get("id") == list(_id(f))), None)
                        if el is None:
                            quote = next((q for q in a["quotes"] if not tr.missing_numbers("", [f], [q])), a["quotes"][0])
                            el = {"id": list(_id(f)), "figures": [f], "quote": quote, "status": "unchecked", "from": []}
                            slot["elements"].append(el)
                        if arm not in el["from"]:
                            el["from"].append(arm)
                    if not figs:                # an answer in words only: its place in the document is the element
                        for q, s in zip(a["quotes"], a.get("quote_spans", [])):
                            if not s:
                                continue
                            el = next((e for e in slot["elements"] if "span" in e and e["span"][0] < s[1] and s[0] < e["span"][1]), None)
                            if el is None:
                                el = {"figures": [], "quote": q, "span": s, "status": "unchecked", "from": []}
                                slot["elements"].append(el)
                            if arm not in el["from"]:
                                el["from"].append(arm)
        for slot in qs.values():
            for e in slot["elements"]:
                e.pop("id", None)
                e["from"].sort()
        keys[d["id"]] = {
            "doc": d["id"], "title": d["title"], "sha256": d["sha256"], "template": run["template"], "kind": "pooled_draft",
            "author": "code, from the verified answers of: " + ", ".join(run["results"]),
            "checked_by": None, "blind": False,
            "note": "A draft. Each element is a figure (or, for answers in words, a quoted place) that at least one route "
                    "stated in a verified answer. Nobody has checked it against the document. It can hold figures that are "
                    "real but beside the point, and it cannot hold what every route missed. A reviewer sets an element's "
                    "status to confirmed, wrong or not_needed, and adds what is missing.",
            "questions": qs}
    return keys


def blank(doc_id: str, title: str, questions: list[dict], template: str) -> dict:
    return {"doc": doc_id, "title": title, "sha256": "", "template": template, "kind": "hand", "author": "", "checked_by": None,
            "blind": True,
            "note": "Fill this in from the document before looking at any model answer for it. One element for each thing a "
                    "complete answer must state: `say` in plain words, its `figures` as written, and a `quote` copied word for "
                    "word that contains them. For a feature the document does not have, set found to false and leave the "
                    "elements empty. Set blind to false if you saw model answers first.",
            "questions": {q["id"]: {"question": q["question"], "found": True,
                                    "elements": [{"say": "", "figures": [], "quote": "", "must": [], "status": "unchecked"}]}
                          for q in questions}}


def check_key(key: dict, doc: tr.Doc) -> list[str]:
    """The same code checks a model answer gets: each quote is in the document, each figure is
    in its quote. Sets each element's span. Returns what failed."""
    problems = []
    for qid, slot in key["questions"].items():
        for i, e in enumerate(slot["elements"], 1):
            if not e.get("quote"):
                if e.get("figures") or e.get("say"):
                    problems.append(f"{qid} element {i}: no quote")
                continue
            span = doc.ntext.find(e["quote"])
            if span is None:
                problems.append(f"{qid} element {i}: quote not in the document ({tr.quote_kind(doc.ntext, e['quote'])})")
                continue
            e["span"] = list(span)
            miss = tr.missing_numbers("", e.get("figures", []), [e["quote"]])
            if miss:
                problems.append(f"{qid} element {i}: figures not in its quote: {', '.join(miss)}")
    return problems


# ----------------------------------------------------------------- scoring

def covers(answer: dict, element: dict) -> bool:
    """The answer states this element."""
    if answer["status"] == "not_found":
        return False
    figs = fig_nums(element.get("figures", []))
    if figs:
        stated = fig_nums(answer.get("figures", []) + [answer.get("answer", "")])
        return tr._covered(figs, stated)
    if element.get("must"):
        text = tr.norm(answer.get("answer", "") + " " + " ".join(answer.get("quotes", [])))
        return all(tr.norm(m) in text for m in element["must"])
    s = element.get("span")
    return bool(s) and any(x[0] < s[1] and s[0] < x[1] for x in answer.get("quote_spans", []) if x)


def score_answer(answer: dict, slot: dict) -> dict:
    """One answer against one question of a key."""
    els = [e for e in slot["elements"] if e.get("status") not in SKIP and (e.get("figures") or e.get("must") or e.get("quote"))]
    got = [covers(answer, e) for e in els]
    known = [n for e in els for n in fig_nums(e.get("figures", []))]
    extra = [f for f in answer.get("figures", []) if fig_nums([f]) and not tr._covered(fig_nums([f]), known)]
    return {"elements": len(els), "covered": sum(got), "covered_verified": sum(got) if answer["status"] == "verified" else 0,
            "missed": [e.get("say") or ", ".join(e.get("figures", [])) or e.get("quote", "")[:80] for e, g in zip(els, got) if not g],
            "not_in_key": extra if answer["status"] != "not_found" else [],
            "absent_agrees": None if slot.get("found", True) else answer["status"] == "not_found"}


def score_run(run: dict, keys: dict[str, dict]) -> dict:
    """Every arm against every key: {arm: {"total": {...}, "by_doc": {doc: {...}}, "by_question": {doc: {qid: {...}}}}}."""
    out = {}
    for arm, results in run["results"].items():
        tot = {"elements": 0, "covered": 0, "covered_verified": 0, "not_in_key": 0, "absent": 0, "absent_agrees": 0}
        by_doc, by_q = {}, {}
        for res in results:
            key = keys.get(res["doc"])
            if not key:
                continue
            d = {k: 0 for k in tot}
            for a in res["answers"]:
                slot = key["questions"].get(a["qid"])
                if not slot:
                    continue
                sc = score_answer(a, slot)
                by_q.setdefault(res["doc"], {})[a["qid"]] = sc
                d["elements"] += sc["elements"]
                d["covered"] += sc["covered"]
                d["covered_verified"] += sc["covered_verified"]
                d["not_in_key"] += len(sc["not_in_key"])
                if sc["absent_agrees"] is not None:
                    d["absent"] += 1
                    d["absent_agrees"] += int(sc["absent_agrees"])
            by_doc[res["doc"]] = d
            for k in tot:
                tot[k] += d[k]
        if by_doc:
            out[arm] = {"total": tot, "by_doc": by_doc, "by_question": by_q}
    return out


def load_keys(folder: Path, kind: str | None = None) -> dict[str, dict]:
    """Keys in a folder by document id. A hand key wins over a pooled draft for the same document."""
    keys: dict[str, dict] = {}
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        key = json.loads(path.read_text())
        if kind and key.get("kind") != kind:
            continue
        if key["doc"] not in keys or key.get("kind") == "hand":
            keys[key["doc"]] = key
    return keys


def describe(keys: dict[str, dict]) -> str:
    kinds = sorted({k.get("kind", "?") for k in keys.values()})
    if kinds == ["hand"]:
        who = sorted({k.get("checked_by") or "nobody" for k in keys.values()})
        return "hand keys, checked by " + ", ".join(who)
    if kinds == ["pooled_draft"]:
        return "pooled draft keys: the union of what the routes found, checked by nobody"
    return "a mix of hand keys and pooled drafts"


def table(scores: dict, labels: dict[str, str] | None = None) -> list[str]:
    L = ["| Route | Key elements | Covered by a verified answer | Share | Covered by any answer | Figures in no key element |",
         "|---|---:|---:|---:|---:|---:|"]
    for arm, s in scores.items():
        t = s["total"]
        share = f"{100 * t['covered_verified'] / t['elements']:.0f}%" if t["elements"] else ""
        L.append(f"| {(labels or {}).get(arm, arm)} | {t['elements']} | {t['covered_verified']} | {share} | {t['covered']} | {t['not_in_key']} |")
    return L


def gap(blind: dict, draft: dict) -> dict:
    """What a key written blind has that a draft built from model answers lacks, and the reverse.
    The first list is what reviewing drafts alone would have hidden."""
    out = {"only_in_blind": {}, "only_in_draft": {}}
    for qid, slot in blind["questions"].items():
        other = draft["questions"].get(qid, {"elements": []})
        theirs = [n for e in other["elements"] for n in fig_nums(e.get("figures", []))]
        mine = [n for e in slot["elements"] for n in fig_nums(e.get("figures", []))]
        a = [e.get("say") or ", ".join(e["figures"]) for e in slot["elements"]
             if fig_nums(e.get("figures", [])) and not tr._covered(fig_nums(e["figures"]), theirs)]
        b = [", ".join(e["figures"]) for e in other["elements"]
             if fig_nums(e.get("figures", [])) and not tr._covered(fig_nums(e["figures"]), mine)]
        if a:
            out["only_in_blind"][qid] = a
        if b:
            out["only_in_draft"][qid] = b
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pool", help="draft keys from the verified answers in a results.json")
    p.add_argument("--results", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("blank", help="an empty hand key to fill in from the document")
    p.add_argument("--doc", required=True)
    p.add_argument("--title", default="")
    p.add_argument("--template", type=Path, default=HERE / "credit_agreement_questions.json")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("check", help="check a key's quotes and figures against the document text")
    p.add_argument("--key", type=Path, required=True)
    p.add_argument("--text", type=Path, required=True)
    p = sub.add_parser("score", help="score every route in a results.json against the keys in a folder")
    p.add_argument("--results", type=Path, required=True)
    p.add_argument("--keys", type=Path, required=True)
    p.add_argument("--kind", choices=["hand", "pooled_draft"])
    p = sub.add_parser("gap", help="what a blind hand key has that a draft key lacks")
    p.add_argument("--blind", type=Path, required=True)
    p.add_argument("--draft", type=Path, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "pool":
        args.out.mkdir(parents=True, exist_ok=True)
        for doc_id, key in pool(json.loads(args.results.read_text())).items():
            n = sum(len(s["elements"]) for s in key["questions"].values())
            (args.out / f"{doc_id}.pooled.json").write_text(json.dumps(key, indent=1) + "\n")
            print(f"{doc_id}: {n} elements over {len(key['questions'])} questions -> {args.out / (doc_id + '.pooled.json')}")
    elif args.cmd == "blank":
        template = json.loads(args.template.read_text())
        args.out.mkdir(parents=True, exist_ok=True)
        target = args.out / f"{args.doc}.hand.json"
        if target.exists():
            print(f"{target} exists; not overwritten")
            return 1
        target.write_text(json.dumps(blank(args.doc, args.title, template["questions"], template["name"]), indent=1) + "\n")
        print(f"wrote {target}")
    elif args.cmd == "check":
        key = json.loads(args.key.read_text())
        problems = check_key(key, tr.Doc(key["doc"], key.get("title", ""), args.text.read_text()))
        args.key.write_text(json.dumps(key, indent=1) + "\n")
        print("\n".join(problems) if problems else "every quote is in the document and every figure is in its quote")
        return 1 if problems else 0
    elif args.cmd == "score":
        keys = load_keys(args.keys, args.kind)
        if not keys:
            print("no keys found")
            return 1
        print(f"Scored against {describe(keys)}.\n")
        print("\n".join(table(score_run(json.loads(args.results.read_text()), keys))))
    elif args.cmd == "gap":
        print(json.dumps(gap(json.loads(args.blind.read_text()), json.loads(args.draft.read_text())), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
