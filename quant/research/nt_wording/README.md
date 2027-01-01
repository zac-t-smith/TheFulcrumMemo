# Late-filing notices: does what they say matter?

Run January 1, 2027. Prompted by two ideas in an outside brainstorm (stacked hedges; a dated completed step).

**Answer: the wording strongly predicts when the overdue report arrives. It does not improve the phase rank, which already counts the notice itself.**

## Data

5,044 late-filing notices (Form NT 10-K and NT 10-Q) from 1,439 phase-backtest companies, 2012 to 2026, with the explanation each company wrote (Part III). Wording is coded by word rules, not read by a person. A notice can fall in more than one kind.

## 1. When the report arrives

Overall 58% of reports came within the extension, 67% within 30 days and 77% within 90 days.

| What the notice says | Notices | Within 30 days | Other notices | 95% range of the gap |
|---|---|---|---|---|
| Names a restatement, investigation, control weakness, default or going-concern issue | 1,570 | 45% | 78% | -37 to -29 points |
| Names staff shortage or a finance departure | 166 | 37% | 69% | -41 to -21 |
| "As soon as practicable" with no date | 890 | 51% | 71% | -26 to -15 |
| Names the auditor or the audit | 1,869 | 56% | 74% | -22 to -14 |
| "Best efforts" or "diligently" | 601 | 55% | 69% | -19 to -8 |
| Names a deal (acquisition, merger, spin-off) | 605 | 78% | 66% | +6 to +17 |
| None of these (a plain "need more time") | 1,777 | 83% | 59% | +20 to +28 |

The gaps are the same size in 2012 to 2019 and 2020 to 2026. The two brainstorm ideas: stacked hedges did not separate notices in the pilot (56% on time against 62%), and a dated completed step was too rare to test (8 of 338).

## 2. The next phase move

A notice in the last 12 months goes with two to seven times the usual rate of moving to a worse phase, whatever it says. Splitting the count by wording added nothing to the ranking, out of sample, 2015 to 2025:

| Move | AUC now | With notices split by wording | 95% range of gain |
|---|---|---|---|
| Healthy gets worse | 0.802 | 0.802 | 0.000 to 0.000 |
| Strained gets worse | 0.789 | 0.790 | -0.001 to +0.002 |
| Distressed to restructuring or court | 0.771 | 0.773 | -0.001 to +0.005 |
| Restructuring to court | 0.792 | 0.793 | 0.000 to +0.002 |
| Anyone to court | 0.944 | 0.944 | 0.000 to +0.001 |

Among companies with a notice, ones naming a restatement, default or similar issue did reach court more often (7.9% against 4.9%), but the model already sees those issues through its other inputs, so the wording is not new information to it.

## What it is good for

Reading a single notice: a plain one is usually resolved within days; one that names the auditor, an accounting problem or gives no date has roughly an even chance of still being overdue a month later.

## Files

`nt_list.csv.gz` (the notices), `nt_text.csv.gz` (their explanations, pulled by the `nt-wording` workflow), scripts in `quant/scripts/research/nt_wording/`.
