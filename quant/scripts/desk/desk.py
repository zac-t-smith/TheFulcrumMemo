#!/usr/bin/env python3
"""Case folder: read the documents of one situation and keep cited answers next to them.

A case folder lives on your own disk, outside this repository:

    my_case/
      case.json          name and mode of the case
      documents/         the source files you drop in (.htm .html .txt .md .pdf)
      desk/              everything this tool writes
        ledger/          verified facts per document (quotes with their place in the text)
        answers/         answers per document, as .json and as a readable .md memo
        asks/            answers to one-off questions
        cache/           model answers by request hash, so nothing is paid for twice
        spend.jsonl      one line per run: what was sent, to which model, what it cost

Commands:

    desk.py init  my_case --name "Acme Corp" --mode public
    desk.py fetch my_case https://www.sec.gov/Archives/edgar/data/.../ex10-1.htm
    desk.py read  my_case                      # every document, the credit agreement template
    desk.py ask   my_case "Who can release the liens on the collateral?"
    desk.py status my_case

Mode is the privacy switch. A "public" case may be sent to the Claude API. A "sealed" case is
never sent anywhere: read and ask refuse to run on it. Use sealed for anything under an NDA
until a local-model backend exists.

Routes (--route), with what a test on three credit agreements of about 250,000 tokens each
showed in December 2026 (quant/research/desk_bakeoff/report.md):

    whole_sonnet  Sonnet reads the whole document in one request. About $0.66 a document, and
                  as complete as Opus on all 60 test answers. The default for read.
    haiku_only    Haiku reads the document in parts and answers from the verified ledger.
                  About $0.06 a document: the route for screening a pile.
    cascade       Haiku reads in parts, Opus answers from the ledger. $0.33 to $0.66 a document
                  on the 20-question template; the default for ask, where one question makes a
                  small ledger.
    whole         Opus reads the whole document. About $1.28 a document.
    whole_haiku   Haiku reads the whole document. About $0.15, but a quarter of its answers
                  came back without a quote that supports them; prefer haiku_only.

Under test, not yet run on real documents (see tiered_reader.py): double_read (Haiku reads
twice), doubt (Haiku answers three times, Sonnet only on doubt), doubt_hard (the same, hard
questions straight to Sonnet), combined (all three). The aim is Sonnet's completeness at about
$0.15 a document.

Every run has a dollar cap (--budget): work that would break it is not sent, and is listed.

Environment: ANTHROPIC_API_KEY for read and ask; SEC_USER_AGENT for fetch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import tiered_reader as tr  # noqa: E402

MODES = ("public", "sealed")
SUFFIXES = (".htm", ".html", ".txt", ".md", ".pdf")
ROUTE_LABEL = {"cascade": "Haiku reads, Opus answers", "haiku_only": "Haiku reads, Haiku answers",
               "whole": "Opus reads the whole document", "whole_sonnet": "Sonnet reads the whole document",
               "whole_haiku": "Haiku reads the whole document",
               "double_read": "Haiku reads twice, Haiku answers (under test)",
               "doubt": "Haiku answers three times, Sonnet on doubt (under test)",
               "doubt_hard": "Three tries, Sonnet on doubt and on hard questions (under test)",
               "combined": "Two reads, three tries, Sonnet on doubt and on hard questions (under test)",
               "best_of_three": "Two reads, best of three Haiku tries, no Sonnet (under test)",
               "checks_only": "Two reads, three tries, Sonnet only on failed checks (under test)"}
STATUS_LABEL = {"verified": "Verified", "not_found": "Not found", "unverified": "UNVERIFIED"}


class DeskError(Exception):
    pass


def load_case(case: Path) -> dict:
    cfg = case / "case.json"
    if not cfg.exists():
        raise DeskError(f"{case} is not a case folder yet. Start it with: desk.py init {case} --name \"...\" --mode public")
    return json.loads(cfg.read_text())


def need_public(meta: dict) -> None:
    if meta.get("mode") != "public":
        raise DeskError(f"Case \"{meta.get('name')}\" is {meta.get('mode')}: its documents are never sent to an outside "
                        "service, and no local model is wired in yet. Nothing was sent.")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] or "document"


def read_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".htm", ".html"):
        return tr.html_to_text(path.read_bytes())
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise DeskError("Reading a PDF needs the pypdf package: pip install pypdf")
        pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
        text = "\n".join(" ".join(line.split()) for page in pages for line in page.splitlines())
        if len(text.strip()) < 200:
            raise DeskError(f"{path.name} has almost no text layer (a scan?). Run OCR on it first.")
        return "\n".join(line for line in text.split("\n") if line)
    return path.read_text(encoding="utf-8", errors="replace")


def documents(case: Path) -> list[tr.Doc]:
    docs = []
    for path in sorted((case / "documents").glob("*")):
        if path.suffix.lower() in SUFFIXES:
            docs.append(tr.Doc(slug(path.stem), path.stem, read_file(path)))
    if not docs:
        raise DeskError(f"No documents in {case / 'documents'} (looked for {', '.join(SUFFIXES)})")
    return docs


def make_backend(case: Path, budget: float):
    """The API backend with this case's cache. Tests replace this function."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise DeskError("ANTHROPIC_API_KEY is not set")
    return tr.AnthropicBackend(tr.Governor(budget), case / "desk" / "cache")


def log_spend(case: Path, what: str, backend: tr.Backend) -> None:
    rep = backend.gov.report()
    line = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "what": what, **rep}
    with (case / "desk" / "spend.jsonl").open("a") as f:
        f.write(json.dumps(line) + "\n")


def run_route(backend: tr.Backend, doc: tr.Doc, questions: list[dict], route: str) -> dict:
    res = tr.read(backend, doc, questions, route)
    res.pop("tries_all", None)                  # the bake-off keeps every first answer; a case folder does not need them
    return res


def memo(doc: tr.Doc, res: dict, questions: list[dict], route: str) -> str:
    """The answers as a readable page: each answer with its status, quotes and where they sit."""
    count = {s: sum(a["status"] == s for a in res["answers"]) for s in STATUS_LABEL}
    out = [f"# {doc.title}", "",
           f"Read {res['read_at'][:10]} by route \"{ROUTE_LABEL[route]}\" for ${res['usd_total']:.2f}. "
           f"{count['verified']} verified, {count['not_found']} not found, {count['unverified']} unverified.", "",
           "Verified means every quote below is in the document word for word and every number in the answer is in "
           "a quote. It is a reading aid, not a legal opinion.", ""]
    for led in res.get("ledger", {}).get("unread_parts", []):
        out += [f"**Part {led['part']} of the document was not read** ({led['problem']}). Answers may miss what it holds.", ""]
    by = {a["qid"]: a for a in res["answers"]}
    for q in questions:
        a = by[q["id"]]
        out += [f"## {q['question']}", "", f"**{STATUS_LABEL[a['status']]}.** {a['answer']}".rstrip(), ""]
        for quote, span in zip(a["quotes"], a["quote_spans"]):
            place = f"characters {span[0]:,} to {span[1]:,}" if span else "NOT FOUND IN THE DOCUMENT"
            out += [f"> \"{' '.join(quote.split())}\"", f"> ({place}{'; ' + a['where'] if a['where'] else ''})", ""]
        if a["gaps"]:
            out += [f"Still missing: {a['gaps']}", ""]
        for p in a["problems"]:
            out += [f"Check failed: {p}", ""]
    return "\n".join(out)


def cmd_init(args) -> int:
    case = args.case
    (case / "documents").mkdir(parents=True, exist_ok=True)
    (case / "desk").mkdir(exist_ok=True)
    cfg = case / "case.json"
    if cfg.exists():
        raise DeskError(f"{cfg} already exists")
    cfg.write_text(json.dumps({"name": args.name, "mode": args.mode,
                               "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1))
    print(f"Case \"{args.name}\" ({args.mode}) started in {case}. Put source files in {case / 'documents'}.")
    return 0


def cmd_fetch(args) -> int:
    from distress_text import Http
    load_case(args.case)
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        raise DeskError("SEC_USER_AGENT is not set (SEC asks for a contact in the user agent)")
    raw = Http(ua).get(args.url)
    name = args.name or args.url.rstrip("/").split("/")[-1]
    path = args.case / "documents" / (name if Path(name).suffix.lower() in SUFFIXES else name + ".htm")
    path.write_bytes(raw)
    print(f"Saved {len(raw):,} bytes to {path}")
    return 0


def cmd_read(args) -> int:
    meta = load_case(args.case)
    need_public(meta)
    template = json.loads(args.template.read_text())
    questions = template["questions"]
    out = args.case / "desk"
    (out / "ledger").mkdir(parents=True, exist_ok=True)
    (out / "answers").mkdir(exist_ok=True)
    backend = make_backend(args.case, args.budget)
    for doc in documents(args.case):
        if args.only and doc.id not in args.only:
            continue
        sha = hashlib.sha256(doc.text.encode()).hexdigest()
        target = out / "answers" / f"{doc.id}.{template['name']}.{args.route}.json"
        if target.exists() and json.loads(target.read_text()).get("sha256") == sha and not args.force:
            print(f"{doc.id}: already read with this template and route (use --force to read again)")
            continue
        res = run_route(backend, doc, questions, args.route)
        res.update(sha256=sha, title=doc.title, template=template["name"],
                   read_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        if "facts" in res:
            (out / "ledger" / f"{doc.id}.{template['name']}.json").write_text(json.dumps(
                {"doc": doc.id, "sha256": sha, "facts": res.pop("facts"), "rejected": res.pop("rejected")}, indent=1))
        target.write_text(json.dumps(res, indent=1))
        target.with_suffix(".md").write_text(memo(doc, res, questions, args.route))
        n = {s: sum(a["status"] == s for a in res["answers"]) for s in STATUS_LABEL}
        print(f"{doc.id}: {n['verified']} verified, {n['not_found']} not found, {n['unverified']} unverified, "
              f"${res['usd_total']:.3f} -> {target.with_suffix('.md')}")
    log_spend(args.case, f"read {template['name']} {args.route}", backend)
    for line in backend.gov.report()["shed"]:
        print(f"not sent, over the ${args.budget:.2f} cap: {line}")
    return 0


def cmd_ask(args) -> int:
    meta = load_case(args.case)
    need_public(meta)
    question = [{"id": "ask", "question": args.question, "hints": args.hint or re.findall(r"\"([^\"]+)\"", args.question)}]
    backend = make_backend(args.case, args.budget)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out = [f"# {args.question}", "", f"Case: {meta['name']}. Asked {stamp[:8]} by route \"{ROUTE_LABEL[args.route]}\".", ""]
    for doc in documents(args.case):
        if args.only and doc.id not in args.only:
            continue
        res = run_route(backend, doc, question, args.route)
        a = res["answers"][0]
        print(f"\n{doc.title}\n  {STATUS_LABEL[a['status']]}. {a['answer']}")
        out += [f"## {doc.title}", "", f"**{STATUS_LABEL[a['status']]}.** {a['answer']}", ""]
        for quote, span in zip(a["quotes"], a["quote_spans"]):
            place = f"characters {span[0]:,} to {span[1]:,}" if span else "NOT FOUND IN THE DOCUMENT"
            print(f"    \"{' '.join(quote.split())[:300]}\" ({place})")
            out += [f"> \"{' '.join(quote.split())}\"", f"> ({place}{'; ' + a['where'] if a['where'] else ''})", ""]
        out += [f"Check failed: {p}" for p in a["problems"]]
    (args.case / "desk" / "asks").mkdir(parents=True, exist_ok=True)
    path = args.case / "desk" / "asks" / f"{stamp}.md"
    path.write_text("\n".join(out) + "\n")
    log_spend(args.case, f"ask: {args.question[:120]}", backend)
    print(f"\n${backend.gov.spent:.3f} spent. Saved to {path}")
    return 0


def cmd_status(args) -> int:
    meta = load_case(args.case)
    print(f"Case \"{meta['name']}\" ({meta['mode']})")
    for doc in documents(args.case):
        done = sorted(p.name for p in (args.case / "desk" / "answers").glob(f"{doc.id}.*.json"))
        print(f"  {doc.id}: {len(doc.text):,} characters; read: {', '.join(done) or 'not yet'}")
    log = args.case / "desk" / "spend.jsonl"
    if log.exists():
        runs = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
        print(f"  spent so far: ${sum(r['spent_usd'] for r in runs):.2f} over {len(runs)} runs")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("case", type=Path)
    p.add_argument("--name", required=True)
    p.add_argument("--mode", required=True, choices=MODES)
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("fetch")
    p.add_argument("case", type=Path)
    p.add_argument("url")
    p.add_argument("--name")
    p.set_defaults(fn=cmd_fetch)
    for name, fn in (("read", cmd_read), ("ask", cmd_ask)):
        p = sub.add_parser(name)
        p.add_argument("case", type=Path)
        if name == "ask":
            p.add_argument("question")
            p.add_argument("--hint", action="append", help="a term to search for when the first pass finds nothing")
        else:
            p.add_argument("--template", type=Path, default=HERE / "credit_agreement_questions.json")
            p.add_argument("--force", action="store_true")
        p.add_argument("--route", choices=list(ROUTE_LABEL), default="whole_sonnet" if name == "read" else "cascade")
        p.add_argument("--budget", type=float, default=1.00 if name == "read" else 0.50, help="dollar cap for this run")
        p.add_argument("--only", action="append", help="document id to limit the run to (repeatable)")
        p.set_defaults(fn=fn)
    p = sub.add_parser("status")
    p.add_argument("case", type=Path)
    p.set_defaults(fn=cmd_status)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except DeskError as e:
        print(f"desk: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
