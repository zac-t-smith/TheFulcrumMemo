"""
opportunity_lists.py: builds quant/research/opportunity_lists.md. Read-only research.

Inputs: quant/data/distress_{scores,filings,issuers}.csv, the cached filing text in
quant/data/distress_text/, the site's company levels (public/radar/companies.json, written by
`node scripts/build-radar-data.mjs`) and quant/research/opportunity_raw.json (EDGAR lookups made by
opportunity_fetch.py in GitHub Actions). No model calls, no changes to any data file.
"""
import collections
import csv
import json
import re
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
import os
os.chdir(REPO)
FIRMS={
'Financial / restructuring advisor':["Alvarez & Marsal","FTI Consulting","AlixPartners","Ankura","Berkeley Research Group","BRG","Huron Consulting","Portage Point","M3 Partners","M3 Advisory","CR3 Partners","Province","Triple P","SierraConstellation","Paladin Management","Carl Marks","Getzler Henrich","Development Specialists","MACCO","Force Ten","Riveron","Accordion","Teneo","Kroll","Uzzi & Lall","G2 Capital","Mackinac Partners","Novo Advisors","Conway MacKenzie","Meru","Gordian Group","Armory","Opportune","Glass Ratner","B. Riley Advisory","GlassRatner","Stapleton Group","Winter Harbor","Rock Creek Advisors","Chilmark","CohnReznick","EisnerAmper","Grant Thornton","Emerald Capital Advisors","Silverman Consulting","Larx Advisors","Harney Partners","Stretto Advisory","Oxford Restructuring","Rumberger","ToneyKorf","SOLIC","Mesirow","Focus Management","r2 advisors","Applied Business Strategy","Aurora Management","Tiger Capital","Hilco","Gordon Brothers","SB360","Great American Group","Ducera","Houlihan Lokey","PJT Partners","Evercore","Moelis","Lazard","Guggenheim Securities","Perella Weinberg","Centerview","Jefferies","Greenhill","Rothschild","Miller Buckfire","Stifel","Raymond James","Piper Sandler","TD Cowen","Cowen","B. Riley Securities","SSG Capital","SSG Advisors","Configure Partners","Stout","Oppenheimer","Cantor Fitzgerald","Intrepid","Solomon Partners","Lincoln International","William Blair","Canaccord","Roth Capital","Maxim Group","Seaport","Livingstone","Capstone Partners","Armanino","Baird","KPMG","Deloitte","PwC","PricewaterhouseCoopers","Ernst & Young"],
'Claims / noticing agent':["Epiq","Stretto","Kurtzman Carson","KCC","Verita","Omni Agent","Donlin Recano","Donlin, Recano","Prime Clerk","Kroll Restructuring","BMC Group","Reliable Companies"],
'Law firm':["Kirkland & Ellis","Weil, Gotshal","Latham & Watkins","Paul, Weiss","Akin Gump","Akin","Milbank","Davis Polk","Skadden","Sidley Austin","Ropes & Gray","Gibson, Dunn","Gibson Dunn","White & Case","Jones Day","Willkie Farr","Cleary Gottlieb","Simpson Thacher","Sullivan & Cromwell","Proskauer","Paul Hastings","Vinson & Elkins","Haynes and Boone","Haynes Boone","Pachulski","Young Conaway","Richards, Layton","Cole Schotz","Morris, Nichols","Lowenstein Sandler","McDermott Will","DLA Piper","Greenberg Traurig","King & Spalding","Baker Botts","Porter Hedges","Jackson Walker","Foley & Lardner","Hunton Andrews","Katten Muchin","Quinn Emanuel","Debevoise","Cravath","Wachtell","Mayer Brown","Morgan, Lewis","Goodwin Procter","Cooley LLP","Dechert","O’Melveny","O'Melveny","Stroock","Kramer Levin","Brown Rudnick","Arnold & Porter","Womble Bond","Troutman Pepper","Polsinelli","Bracewell","Norton Rose","Squire Patton","Holland & Knight","Reed Smith","Venable","Blank Rome","Fox Rothschild","Saul Ewing","Potter Anderson","Landis Rath","Chipman Brown","Gray Reed","Munsch Hardt","Togut","Kelley Drye","Faegre Drinker","Bryan Cave","Dentons","Hogan Lovells","Baker McKenzie","BakerHostetler","Baker & Hostetler","McGuireWoods","Alston & Bird","Thompson Hine","Benesch","Bass, Berry","Burr & Forman","Bradley Arant","Maynard Nexsen","Nelson Mullins","Smith Gambrell","Parker Hudson","Kilpatrick Townsend","Moore & Van Allen","Winston & Strawn","Schulte Roth","Stinson","Husch Blackwell","Perkins Coie","Sheppard Mullin","Pillsbury","Orrick","Morrison & Foerster","Fried, Frank","Cahill Gordon","Shearman","Allen Overy","A&O Shearman","Seward & Kissel","Chapman and Cutler","Mintz","Choate","Otterbourg","Hahn & Hessen","Klehr Harrison","Bayard","Ashby & Geddes","Womble","Okin Adams","Sidley","Glenn Agre","Selendy","Herbert Smith","Thompson Coburn","Dykema","Honigman","Taft Stettinius","Frost Brown","Dinsmore","Vorys","Jenner & Block","Kasowitz","Olshan","Ellenoff Grossman","Sichenzia","Lucosky Brookman","Loeb & Loeb","Sheppard, Mullin","Pryor Cashman","Carlton Fields","Akerman","Berger Singerman","Genovese Joblove","Stearns Weaver","Bilzin Sumberg","Shutts & Bowen","GrayRobinson","Trenam","Holland & Hart","Snell & Wilmer","Lewis Roca","Ballard Spahr","Duane Morris","Morris James","Gellert","Cozen O’Connor","Cozen O'Connor","Armstrong Teasdale","Lathrop","Spencer Fane","Foley Hoag","Nixon Peabody","Hodgson Russ","Phillips Lytle","Barclay Damon","Bond, Schoeneck","Rimon","Greenspoon Marder","Sherman & Howard","Davis Graham","Brownstein Hyatt","Kutak Rock","McCarter & English","Gibbons P.C.","Riker Danzig","Sills Cummis","Porzio","Tucker Ellis","Jones Walker","Phelps Dunbar","Baker Donelson","Butler Snow","Adams and Reese","Balch & Bingham","Sirote","Waller Lansden","Holland & Knight","King & Spalding","Arnall Golden","Scroggins","Rogers & Hardin","Troutman","Smith Anderson","Robinson Bradshaw","Parker Poe","K&L Gates","Haynsworth","Williams Mullen","Hirschler","Kaufman & Canoles"]}
ROLE={}
for role,names in FIRMS.items():
    for n in names: ROLE.setdefault(n,role)
AMBIG={"Province","Akin","Stout","Baird","Mintz","Choate","Intrepid","Seaport","Kroll","Stretto","Cowen","Jefferies","Evercore","Lazard","Stifel","Raymond James","Oppenheimer","Cantor Fitzgerald","Rothschild","Moelis","KCC","BRG","Verita","Epiq","Accordion","Armory","Meru","Opportune","Teneo","Ankura","Riveron","Hilco","Womble","Sidley","Troutman","Bayard","Venable","Dechert","Milbank","Skadden","Debevoise","Cravath","Wachtell","Stroock","Proskauer","Polsinelli","Bracewell","Dentons","Pillsbury","Orrick","Stinson","Benesch","Togut","Pachulski","Rimon","Akerman","Trenam","Lathrop","Porzio","Sirote","Scroggins","Hirschler","Haynsworth","Olshan","Kasowitz","Sichenzia","Dykema","Honigman","Dinsmore","Vorys","Selendy","Canaccord","Livingstone","Armanino","KPMG","Deloitte","PwC","Greenhill","Ducera","Triple P","MACCO","SOLIC","Mesirow","Kroll Restructuring"}
names=sorted(ROLE,key=len,reverse=True)
big=re.compile(r"(?<![A-Za-z])("+"|".join(re.escape(n) for n in names)+r")(?![A-Za-z])")
sc={r['accession_no']:r for r in csv.DictReader(open('quant/data/distress_scores.csv'))}
feed=collections.defaultdict(list)
for r in csv.DictReader(open('quant/data/distress_filings.csv')): feed[r['accession_no']].append(r)
SIG={'8k_cro','8k_restructuring_advisor','8k_rsa','8k_1.03','8k_missed_payment','8k_2.04','t3','8k_forbearance','8k_consent_solicitation','8k_supplemental_indenture'}
TAG={'cro_appointment','rsa','dip_or_chapter11','forbearance','distressed_exchange','uptier_priming','drop_down','double_dip','pari_plus','non_pro_rata_exchange','missed_coupon'}
def texts(e):
    p=e.get('primary') or {}
    for k,v in (p.get('items') or {}).items():
        yield f"8-K Item {k}", (v.get('text') if isinstance(v,dict) else v) or ''
    for k in ('going_concern','nt_narrative','head'):
        v=p.get(k)
        if isinstance(v,list):
            for w in v: yield e['form'], (w.get('text') if isinstance(w,dict) else w) or ''
        elif isinstance(v,dict): yield e['form'], v.get('text') or ''
        elif isinstance(v,str): yield e['form'], v
    for x in e.get('exhibits') or []:
        yield f"Exhibit {x.get('type','')}", (x.get('text',{}).get('text') if isinstance(x.get('text'),dict) else x.get('text')) or ''
CTX=[('Chief Restructuring Officer / CRO firm',r"(?i)chief restructuring officer|\bCRO\b"),
 ('Claims / noticing agent',r"(?i)claims(?: and noticing)? agent|noticing agent|solicitation agent|cases\.|restructuring\.ra\.kroll|dm\.epiq|veritaglobal|case website|claims and noticing"),
 ('Investment banker',r"(?i)investment banker|financial advisor and investment|placement agent|dealer manager"),
 ('Financial / restructuring advisor',r"(?i)financial advis|restructuring advis|turnaround"),
 ('Counsel (named in text)',r"(?i)\b(legal )?(counsel|advis\w+)\b|law firm|attorneys"),
 ('Counsel (notice block)',r"(?i)with a copy|attention|attn|e-?mail|notices")]

BAD=re.compile(r"(?i)administrative agent|collateral agent|underwrit|book-?running|co-managers|lead arranger|bookrunner|fronting lender|independent registered|auditor|audit partner|rating agency|Province of|any Province|laws of the|Accordion (Facility|Increase)|Trust Company|participating banks|State Province|previously served|has served as the|/s/ |at-the-market|Equity Distribution|Placement Agents?|offer and sale")
SPEC=[('Chief Restructuring Officer / CRO firm',r"(?i)chief restructuring officer"),
 ('Liquidation trustee / proposal trustee',r"(?i)liquidation trustee|proposal trustee|plan administrator|receiver"),
 ('Liquidation / store-closing consultant',r"(?i)consulting agreement|store.closing|liquidation consultant"),
 ('Exchange / information / solicitation agent',r"(?i)exchange agent|information agent|tabulation agent|solicitation agent|subscription agent|dealer manager"),
 ('Claims / noticing agent',r"(?i)claims|noticing agent|case website|cases\.stretto|ra\.kroll|veritaglobal|epiq11|omniagent"),
 ('Investment banker / financial advisor',r"(?i)investment bank|financial advis|strategic (options|alternatives|advisor)|sale process|potential buyers|engagement letter|restructuring advis|report from|review and validate|BRG Report"),
 ('Legal counsel',r"(?i)counsel|legal advis|LLP")]
def side(near):
    if re.search(r"(?i)ad hoc|consenting|to (certain|the) (holders|lenders)|lenders’ advis|noteholder|the agent|Agent \(or its counsel\)|DIP lender|to the (administrative )?agent|crossholder|secured part",near): return 'Creditor / lender side'
    return 'Company side (or not stated)'
PERSON=re.compile(r"((?:Mr\.|Ms\.|Mrs\.)\s+[A-Z][a-zA-Z’'\-]+|[A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-zA-Z’'\-]+)(?:,[^,]{0,40},)?\s+(?:of|at|from)\s+$")
rows=[]
for acc,s in sc.items():
    if s['verdict'] not in ('real_distress','lme_or_restructuring_move'): 
        sig=set(s['signals'].split(';'))
        if not sig&{'8k_cro','8k_restructuring_advisor','8k_rsa','8k_1.03'}: continue
    f0=feed[acc][0] if feed[acc] else {}
    e=json.load(open(f'quant/data/distress_text/{acc}.json'))
    seen={}
    for src,t in texts(e):
        if not src.startswith('Exhibit') and not s['form'].startswith('8-K'): src=s['form']
        for m in big.finditer(t):
            n=m.group(1); near=t[max(0,m.start()-130):m.end()+130]; tight=t[max(0,m.start()-60):m.end()+60]
            if BAD.search(tight): continue
            base=ROLE[n]
            if n in AMBIG and not re.search(r"(?i)LLP|LLC|L\.P\.|Inc|& Co|advis|counsel|agent|consult|partners|securities|attention|copy to|PLLC|P\.C\.|Group|Global|Issuer Services",tight): continue
            role=None
            order=SPEC if base!='Law firm' else [SPEC[0],('Legal counsel',r".")]
            for lab,rx in order:
                if re.search(rx,near): role=lab;break
            if base=='Law firm': role='Legal counsel'
            if role is None or (role=='Legal counsel' and base!='Law firm'): role=base if base!='Law firm' else role
            if base=='Law firm' and re.search(r"(?i)with a copy|attention:|attn|e-?mail:",near): role='Legal counsel (notice block)'
            pm=PERSON.search(t[max(0,m.start()-90):m.start()])
            person=pm.group(1) if pm and not re.search(r'Loan|Agreement|Documents|Section|Company',pm.group(1)) else ''
            key=(n.replace('Gibson, Dunn','Gibson Dunn'),role)
            c=re.sub(r"\s+"," ",t[max(0,m.start()-160):m.end()+160])
            if key not in seen or (person and not seen[key]['person']): seen[key]=dict(src=src,ctx=c,side=side(near),person=person)
    for (n,role),v in seen.items():
        rows.append(dict(firm=n,role=role,company=s['company'],cik=s['cik'],date=s['filed_date'],form=s['form'],acc=acc,verdict=s['verdict'],url=f0.get('filing_url',''),**v))
# generic: firms not on the list, named with a role
GEN=re.compile(r"([A-Z][A-Za-z0-9&.,’'\- ]{2,70}?(?:LLC|LLP|L\.P\.|Inc\.|PLLC|P\.C\.|LP|Ltd\.))(?:\s*\([^)]{0,40}\))?,?\s+(?:is|are|as|will|has|have|was|were)\s[^.;]{0,50}?(financial advisor|restructuring advisor|investment banker|legal counsel|legal advisor|claims and noticing agent|claims agent|chief restructuring officer|special counsel|bankruptcy counsel|restructuring counsel)")
gen=[]
for acc,s in sc.items():
    if s['verdict'] not in ('real_distress','lme_or_restructuring_move'): continue
    e=json.load(open(f'quant/data/distress_text/{acc}.json'))
    for src,t in texts(e):
        for m in GEN.finditer(t):
            nm=m.group(1).strip()
            nm=re.sub(r"^(?:.*\b(?:and|or|by|with|of|to|engaged|retained|appointed|counsel|advisor[s]?),?\s+)(?=[A-Z])","",nm)
            if big.search(nm) or len(nm)<6: continue
            gen.append(dict(firm=nm,role=m.group(2),company=s['company'],date=s['filed_date'],acc=acc,ctx=re.sub(r"\s+"," ",t[max(0,m.start()-60):m.end()+60])))

# ---- tables below
MD = []
w = MD.append
esc = lambda x: str(x or "").replace("|", "/").replace("\n", " ")
link = lambda url, label="filing": f"[{label}]({url})" if url else ""
TODAY = max(s["filed_date"] for s in sc.values())

# ------------------------------------------------------------------ table 1
ORDER = ["Chief Restructuring Officer / CRO firm", "Liquidation trustee / proposal trustee", "Financial / restructuring advisor",
         "Investment banker / financial advisor", "Liquidation / store-closing consultant", "Claims / noticing agent",
         "Exchange / information / solicitation agent", "Legal counsel", "Legal counsel (notice block)"]
CANON = {"Akin": "Akin Gump", "BRG": "Berkeley Research Group", "PwC": "PricewaterhouseCoopers", "Kroll Restructuring": "Kroll",
         "Gibson, Dunn": "Gibson Dunn", "O'Melveny": "O’Melveny"}
FIX_ROLE = {("AlixPartners", "Cornerstone Building Brands, Inc."): "Financial / restructuring advisor",
            ("Ankura", "LiveWire Group, Inc."): "Chief Restructuring Officer / CRO firm"}
FIX_PERSON = {("Ankura", "LiveWire Group, Inc."): "Roy Gallagher (Senior Managing Director, named Chief Restructuring Officer)"}
merged = {}
for r in rows:
    firm = CANON.get(r["firm"], r["firm"])
    role = FIX_ROLE.get((firm, r["company"]), r["role"])
    k = (firm, role, r["company"])
    m = merged.setdefault(k, dict(r, firm=firm, role=role, dates=set()))
    m["dates"].add(r["date"])
    if r["date"] < m["date"]:
        keep = m["dates"], m["person"]
        m.update(r, firm=firm, role=role)
        m["dates"], m["person"] = keep[0], r["person"] or keep[1]
    m["person"] = FIX_PERSON.get((firm, r["company"]), m["person"] or r["person"])
for g in gen:
    if g["firm"] in ("Stephens Inc.", "Sangra Moller LLP"):
        role = "Investment banker / financial advisor" if "banker" in g["role"] else "Legal counsel"
        s = sc[g["acc"]]
        merged.setdefault((g["firm"], role, g["company"]), dict(firm=g["firm"], role=role, company=g["company"], date=g["date"], dates={g["date"]},
                          person="", side="Company side (or not stated)", src="press release", ctx=g["ctx"], acc=g["acc"],
                          url=feed[g["acc"]][0]["filing_url"], verdict=s["verdict"]))
t1 = sorted(merged.values(), key=lambda r: (ORDER.index(r["role"]), r["firm"].lower(), r["date"]))

w("# Opportunity lists from the scored distress filings\n")
w(f"Built {date.today().isoformat()} from the {len(sc):,} filings scored through {TODAY} (filed since 2026-09-17). "
  "Read-only research: no pipeline, data file or page was changed. Generator: `quant/scripts/research/opportunity_lists.py`.\n")
w("## 1. Advisors, CRO firms, claims agents and law firms named in filings\n")
w(f"**What this is.** A text search of the cached filing text for about 330 known restructuring advisors, investment banks, "
  f"claims agents and law firms, plus a pattern for unlisted firms named with a role. It covers filings the model scored as real "
  f"distress or a restructuring move, and every filing with a bankruptcy, RSA, CRO or restructuring-advisor signal. "
  f"{len(t1)} firm-and-company pairs from {len({r['acc'] for r in t1})} filings.\n")
w("**Limits, plainly.**\n")
w("- The cache holds 8-K item text and up to six exhibits per filing, each cut at 15,000 characters. A firm named deep in a long "
  "credit agreement or RSA is missed. Treat the list as a floor.")
w("- A firm that is not on the name list and is not introduced with a phrase like \"is serving as financial advisor\" is missed.")
w("- Role and side are read from the 130 characters around the name by rule. The quoted context is there so each row can be checked.")
w("- A person is given only where the text names one next to the firm. Most filings name the firm only.")
w("- Only four filings name a Chief Restructuring Officer, listed first below. The feed's CRO signal fired on 7 filings, and most were "
  "director biographies or definitions.\n")
w("### People named in restructuring roles\n")
w("| Person | Role | Firm | Company | Date | Filing |\n|---|---|---|---|---|---|")
PEOPLE = [("Roy Gallagher", "Chief Restructuring Officer", "Ankura Consulting Group", "LiveWire Group, Inc.", "0001898795-26-000141"),
          ("Samir Saleem", "Chief Restructuring Officer, then President and Secretary (firm not named in the cached text)", "", "BioXcel Therapeutics, Inc.", "0001104659-26-120737"),
          ("Scott Canna", "Liquidation Trustee", "Portage Point Partners", "BX Liquidation, Inc. (formerly BioXcel)", "0001104659-26-139112"),
          ("Paul Keglevic", "New director on a special committee reviewing strategic alternatives (former CRO of Energy Future Holdings)", "", "Cable One, Inc.", "0000950157-26-001140")]
for p, role, firm, co, acc in PEOPLE:
    w(f"| {p} | {role} | {firm} | {co} | {sc[acc]['filed_date']} | {link(feed[acc][0]['filing_url'])} |")
w("\n### Firms\n")
w("| Role | Firm | Person | Company | Side | First filing | Other dates | Where | Context | Link |\n|---|---|---|---|---|---|---|---|---|---|")
for r in t1:
    i = r["ctx"].find(r["firm"].split(",")[0])
    ctx = r["ctx"][max(0, i - 70):i + len(r["firm"]) + 90] if i >= 0 else r["ctx"][:160]
    others = ", ".join(sorted(r["dates"] - {r["date"]}))
    w(f"| {r['role']} | {r['firm']} | {esc(r['person'])} | {esc(r['company'])} | {r['side'].split(' (')[0]} | {r['date']} | {others} | "
      f"{esc(r['src'])} | …{esc(ctx)}… | {link(r['url'])} |")
by_firm = collections.Counter(r["firm"] for r in t1)
w("\n**Most-named firms:** " + ", ".join(f"{f} ({n})" for f, n in by_firm.most_common(15)) + ".\n")

# ------------------------------------------------------------------ table 2
LEVELS = {1: "Watch", 2: "Elevated", 3: "Acute"}
SOUTHEAST = ["AL", "FL", "GA", "MS", "TN", "SC", "NC", "LA", "KY", "VA", "AR"]
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
MAT_RE = re.compile(rf"(?i)\b(matur\w*)[^.;]{{0,60}}?\b((?:{MONTHS})\s+\d{{1,2}},\s+20\d\d)")
PAST_RE = re.compile(r"(?i)(?<!no )(?<!not )(?<!any )(?<!that )\b(?:(?:is|are|was|were|remains?|currently) (?:past due|in default)|past its maturity|"
                     r"matured and (?:remains?|is|are) (?:unpaid|outstanding)|failed to (?:make|pay)|did not (?:make|pay) the|"
                     r"received (?:a |written )?notice of (?:default|acceleration)|notes? (?:are|is) past due|in default and accruing)")
MONTH_SET = set(MONTHS.split("|"))


def clean_name(n):
    """Tidy a name read from a signature page; return '' when it is clearly not a name."""
    if not n:
        return ""
    note = " (from the text, not the signature page)" if "(from the text" in n else ""
    words = n.split(" (from")[0].split()
    while words and (words[-1] in MONTH_SET or words[-1] in {"Dated", "General", "Date", "Its", "By", "Vice", "Senior", "Executive"}):
        words.pop()
    if len(words) > 2 and words[-1].lower() == words[0].lower():
        words.pop()
    if len(words) < 2 or {"Related", "Parties", "Risk", "Our", "Company", "Factors", "The", "Audit", "Committee", "Board"} & set(words):
        return ""
    return " ".join(w.title() if w.isupper() and len(w) > 2 and w not in ("III", "II", "IV") else w for w in words) + note


def primary_text(acc):
    e = json.load(open(f"quant/data/distress_text/{acc}.json"))
    return " ".join(t for src, t in texts(e) if not src.startswith("Exhibit"))


companies = json.loads(Path("public/radar/companies.json").read_text())
raw_path = Path("quant/research/opportunity_raw.json")
raw = json.loads(raw_path.read_text())["companies"] if raw_path.exists() else {}
issuer_flags = collections.defaultdict(set)
by_cik = collections.defaultdict(list)
for acc, rws in feed.items():
    for r in rws:
        issuer_flags[r["cik"]].update(x for x in r["risk_flags"].split(";") if x)
for s in sc.values():
    by_cik[s["cik"]].append(s)


def all_text(acc):
    e = json.load(open(f"quant/data/distress_text/{acc}.json"))
    return " ".join(t for _, t in texts(e))


def maturity_notes(cik):
    """Dated maturities within 12 months and past-due language, from the company's cached filings."""
    today = date.fromisoformat(TODAY)
    dates, past = {}, None
    for s in sorted(by_cik[cik], key=lambda s: s["filed_date"], reverse=True):
        if s["verdict"] == "likely_false_alarm":
            continue
        t = primary_text(s["accession_no"])
        for m in MAT_RE.finditer(t):
            try:
                dt = datetime.strptime(re.sub(r"\s+", " ", m.group(2)).title(), "%B %d, %Y").date()
            except ValueError:
                continue
            if -200 <= (dt - today).days <= 365 and dt not in dates:
                dates[dt] = re.sub(r"\s+", " ", t[max(0, m.start() - 90):m.end() + 40])
        if past is None:
            m = PAST_RE.search(t)
            if m:
                past = re.sub(r"\s+", " ", t[max(0, m.start() - 100):m.end() + 80])
    return dates, past


def band(d):
    return "<$25M" if d < 25 else "$25–100M" if d < 100 else "$100–500M"


pool = [c for c in companies if c["lv"] in LEVELS and c["debt"] and 3 <= c["debt"] <= 500
        and not ({"spac_or_shell", "early_stage_going_concern"} & issuer_flags[c["c"]])]
t2, no_rev, low_rev = [], [], 0
for c in pool:
    x = raw.get(c["c"], {})
    rev = (x.get("revenue") or {})
    if not rev:
        no_rev.append(c["n"])
        continue
    if rev["value"] < 5e6:
        low_rev += 1
        continue
    dates, past = maturity_notes(c["c"])
    cd = x.get("current_debt") or {}
    gc = x.get("going_concern") or {}
    k = x.get("latest_10k") or {}
    nearest = min(dates) if dates else None
    t2.append(dict(c=c, x=x, rev=rev, dates=dates, past=past, cd=cd, gc=gc, k=k, nearest=nearest))


def sort_key(r):
    st = r["x"].get("state")
    cur = r["cd"].get("current_debt") or 0
    return (0 if st in SOUTHEAST else 1, 0 if r["past"] else 1, r["nearest"] or date(2099, 1, 1), -(cur / (r["c"]["debt"] * 1e6)))


t2.sort(key=sort_key)
w("## 2. Watch, Elevated and Acute companies with $3M–$500M of funded debt and $5M+ of trailing revenue\n")
w(f"**Filter, step by step.** {sum(1 for c in companies if c['lv'] in LEVELS):,} companies sit at Watch, Elevated or Acute on the site's level ladder "
  f"(Restructuring and In court are left out). {len(pool)} of them have $3M–$500M of funded debt and carry neither the `spac_or_shell` nor the "
  f"`early_stage_going_concern` flag on any filing. {len(t2)} of those report at least $5M of trailing revenue in XBRL. "
  f"{low_rev} report less than $5M and {len(no_rev)} have no usable revenue tag (listed at the end, not silently dropped).\n")
w("**How to read the columns.**\n")
w("- **Level** is the site's rule-based level, not a rating. **Debt** is funded debt from XBRL in $M (the feed's figure, else the ratio watchlist's).")
w("- **Revenue** is trailing twelve months from XBRL company facts; \"FY\" marks the cases where only the last fiscal year could be built.")
w("- **Worst model verdict** is the most severe verdict the model gave any of the company's filings in the last 90 days. It read the text; the streak next to it did not.")
w("- **GC streak** counts the latest consecutive 10-K and 10-Q filings whose text contains \"substantial doubt\" (EDGAR full-text search), with the "
  "date the streak began. It is a phrase match, so it also counts filings that say doubt was raised and then alleviated. EDGAR lists only "
  "recent filings per company in one request, so a very long streak can be undercounted.")
w("- **Due within 12 months (XBRL)** is debt the latest balance sheet classifies as current, in $M. It includes debt reclassified to current "
  "after a covenant breach, so it is not always a contractual maturity.")
w("- **Maturity or past-due language** comes from the cached text of the company's scored filings (8-K items and the going-concern passages of "
  "10-Ks and 10-Qs, not exhibits): a date within 60 characters after the word maturity, from about 200 days ago to 12 months ahead, and wording such "
  "as past due, in default or notice of default. The full debt footnote is not in the cache, so most rows are blank. Blank means not found in the cached text, not that none exists.")
w("- **CEO / CFO** are read from the signature page of the latest 10-K. Blank means the parser could not read it. Check before using a name.")
w(f"- **Sort:** Southeast first ({', '.join(SOUTHEAST)}), then companies with past-due or default language, then by nearest dated maturity, "
  "then by the share of debt classified as current.\n")
w("| # | Company | Ticker | HQ | Level | Debt $M | Band | Revenue $M | Worst model verdict, 90 days | GC streak | Due ≤12m $M (XBRL) | Maturity or past-due language | CEO | CFO | Industry | Latest filing |\n"
  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for n, r in enumerate(t2, 1):
    c, x = r["c"], r["x"]
    st = x.get("state") or "?"
    hq = f"{(x.get('city') or '').title()}, {st}" + (" ★" if st in SOUTHEAST else "")
    rev = f"{r['rev']['value'] / 1e6:,.1f}" + (" (suspect: likely a unit error in XBRL)" if r['rev']['value'] > 2e10 else "") + (" (FY)" if r["rev"]["basis"].startswith("last fiscal year only") else "")
    gc = r["gc"]
    streak = f"{gc['consecutive_latest']} (since {gc['streak_from']})" if gc.get("consecutive_latest") else ("0" if gc else "n/a")
    cur = r["cd"].get("current_debt")
    cur = f"{cur / 1e6:,.1f}" if cur else ""
    bits = []
    if r["past"]:
        bits.append("**Default / past-due wording:** …" + esc(r["past"])[:200] + "…")
    for dt in sorted(r["dates"])[:2]:
        bits.append(f"**{dt.isoformat()}:** …" + esc(r["dates"][dt])[:170] + "…")
    ceo, cfo = clean_name(r['k'].get('ceo')), clean_name(r['k'].get('cfo'))
    if ceo and ceo == cfo:
        cfo = ceo + ' (same name read for both; verify)'
    last = max(by_cik[c["c"]], key=lambda s: s["filed_date"]) if by_cik[c["c"]] else None
    lk = link(feed[last["accession_no"]][0]["filing_url"], f"{last['form']} {last['filed_date']}") if last else ""
    w(f"| {n} | {esc(c['n'])} | {c.get('tk') or ''} | {hq} | {LEVELS[c['lv']]} | {c['debt']:,.1f} | {band(c['debt'])} | {rev} | {(c.get('worst') or 'none').replace('_', ' ')} | {streak} | {cur} | "
      f"{' '.join(bits)} | {esc(ceo)} | {esc(cfo)} | {esc(c['ind'])} | {lk} |")
se = [r for r in t2 if r["x"].get("state") in SOUTHEAST]
w(f"\n{len(se)} of the {len(t2)} are headquartered in the Southeast. By band: " +
  ", ".join(f"{b} {sum(1 for r in t2 if band(r['c']['debt']) == b)}" for b in ("<$25M", "$25–100M", "$100–500M")) +
  f". CEO name read for {sum(1 for r in t2 if clean_name(r['k'].get('ceo')))}, CFO for {sum(1 for r in t2 if clean_name(r['k'].get('cfo')))}.\n")
if no_rev:
    w(f"**No usable revenue tag in XBRL ({len(no_rev)}), so not tested against the $5M floor:** " + ", ".join(sorted(no_rev)) + ".\n")
w("**Known data problems that touch this table.** A few large companies appear because the feed's debt figure for them is too low "
  "(Sylvamo shows $41M of debt against $3.3B of revenue). Funded debt comes from the highest of several XBRL debt tags over four quarters and has unit "
  "errors for a few small names (NEXGEL and Healthcare Triangle look mis-scaled). 383 companies at these levels have no debt figure at all "
  "and are not in the pool. The ratio watchlist scores coverage from the last full fiscal year.\n")

# ------------------------------------------------------------------ table 3
w("## 3. Asset sales for liquidity in staffing, HR, payroll, PEO, benefits administration or business services\n")
tagged = [s for s in sc.values() if "asset_sale_for_liquidity" in s["playbook_tags"]]
w(f"**Result: none of the {len(tagged)} filings tagged `asset_sale_for_liquidity` involves a staffing, HR, payroll, PEO or benefits-administration asset.** "
  "I checked each one's cached text for those terms and found no hits. Two tagged sales are business-services assets on a broad reading, "
  "and a wider text search of all scored filings found one staffing asset that the model did not tag as an asset sale because the lender, "
  "not the company, is selling it. All three are below, followed by the full tagged list so the call can be checked.\n")
w("| Seller | Asset | In scope? | Price | Buyer | Tagged? | Filed | Link |\n|---|---|---|---|---|---|---|---|")
T3 = [("Circle8 Group, Inc. (subsidiary Lyneer Staffing Solutions, LLC)", "Substantially all assets of Lyneer Staffing Solutions, a U.S. staffing business",
       "Yes: staffing. Forced sale: senior lender SLR Business Credit noticed an Article 9 private sale on or after Oct 27, 2026. The company disputes the notice. "
       "The same 8-K says the PEO alleges a payment default.", "Not disclosed", "Not named (private sale by the lender)", "No (found by text search)", "0001605888-26-000054"),
      ("BRC Group Holdings, Inc. (formerly B. Riley)", "Remaining equity stake in Great American (appraisal, valuation and asset-disposition services)",
       "Broad reading only: business services, not staffing or HR", "$62.25M cash, about $51.7M of it used to repay the Oaktree term loan",
       "Affiliates of Oaktree, the company's own lender", "Yes", "0001213900-26-116361"),
      ("1847 Holdings LLC", "CMD, an operating subsidiary being marketed to repay debt",
       "Probably not: the holding company's SIC code is management consulting, but the cached text does not describe CMD. My recollection, not from the filing, is that CMD is a cabinetry and millwork contractor. Read the 10-Q to confirm.",
       "None: non-binding indications of interest only, no definitive agreement", "None named", "Yes", "0001213900-26-120814")]
for seller, asset, scope, price, buyer, tag, acc in T3:
    w(f"| {seller} | {asset} | {scope} | {price} | {buyer} | {tag} | {sc[acc]['filed_date']} | {link(feed[acc][0]['filing_url'], sc[acc]['form'])} |")
w("\n### All filings tagged `asset_sale_for_liquidity`\n")
w("| Seller | Filed | Form | Verdict | What the filing shows | Link |\n|---|---|---|---|---|---|")
for s in sorted(tagged, key=lambda s: s["filed_date"], reverse=True):
    w(f"| {esc(s['company'])} | {s['filed_date']} | {s['form']} | {s['verdict'].replace('_', ' ')} | {esc(s['reason'])} | {link(feed[s['accession_no']][0]['filing_url'])} |")
w("\n### Staffing and outsourcing companies in the feed with a stress signal (not asset sales)\n")
w("These are operating companies in the sector, listed because a seller of a staffing or services business is more likely to come from here than from the tagged list.\n")
w("| Company | Filed | Verdict | What the filing shows | Link |\n|---|---|---|---|---|")
for acc in ("0001628280-26-077131", "0001104659-26-114376", "0001474903-26-000104", "0001493152-26-052312", "0001605888-26-000062"):
    s = sc[acc]
    w(f"| {esc(s['company'])} | {s['filed_date']} | {s['verdict'].replace('_', ' ')} | {esc(s['reason'])} | {link(feed[acc][0]['filing_url'], s['form'])} |")
w("\n**Why the tag undercounts.** The model tags an asset sale only when the filing's own text shows a sale made or marketed to raise liquidity. "
  "Healthy divestitures, sales described only in exhibits past the 15,000-character cut, and sales announced before 2026-09-17 are not in the scored set.\n")

Path("quant/research/opportunity_lists.md").write_text("\n".join(MD) + "\n", encoding="utf-8")
print(f"table 1: {len(t1)} rows; table 2: {len(t2)} of {len(pool)} (no revenue {len(no_rev)}, under $5M {low_rev}); table 3: {len(tagged)} tagged")
