"""Sentence filters: drop matches that are not the company's own distress event. Used by states.py and build_radar_phases.py."""
import re
def keep(r):
    if r["cls"]!="yes": return True
    x=r["snippet"]; s=r["signal"]
    if s in("covrel","forbQ","rsa","forb8k","missed"):
        y=[int(v) for v in re.findall(r"\b(20[012]\d)\b",x)]   # only old dates in the sentence = history, not news
        if y and max(y)<int(r["filed"][:4])-1: return False
    # share lock-ups and merger support agreements are not restructurings
    if s=="rsa" and not re.search(r"restructuring support|plan support",x,re.I):
        if re.search(r"stockholder|shareholder|seller|sponsor|registration rights|merger|underwrit|Tether|offering",x,re.I): return False
        if not re.search(r"transaction support",x,re.I) and not re.search(r"noteholder|creditor|lender|restructur|bondholder",x,re.I): return False
    # the company as the lender, manager or franchisor, not the borrower
    if s in("forbQ","forb8k") and re.search(r"(the company|\bwe) (have |has )?agreed (not|to forbear)|franchis|investment|lending group|as manager|lenders have executed|our (tenant|borrower|customer)",x,re.I): return False
    if s=="rsa" and re.search(r"as manager|in its capacity as",x,re.I): return False
    if s in("missed","i204") and re.search(r"\bshall\b|either identify|\bwould,? ",x): return False
    if s=="covrel" and (not re.search(r"covenant|default|violat|non-?compliance",x,re.I) or re.search(r"investment income|hedg",x,re.I)): return False
    if s=="forbQ" and re.search(r"third.part|Private Company|borrower'?s? (is|was)|tenant",x,re.I): return False
    if s=="missed" and (re.search(r"\bmeans\b|in-kind|PIK Election|insurance proceeds",x) or not re.search(r"(elect\w*|decision|determined|fail\w*|did not|not (to )?(make|pay)|defer\w*).{0,140}(interest|payment|grace)",x,re.I)): return False
    return True
# Live run only, added after hand-checking every name on Dec 29 2026 (the backtest did not use these)
NOT_DOUBT=re.compile(r"\b(not|no longer) (any )?substantial doubt|substantial doubt[^.]{0,110}(does|do|did) not exist|no longer exist|recover (some|all|the carrying)",re.I)
def misread(signal,sentence): return signal=="gc" and bool(NOT_DOUBT.search(sentence))
