# Event annotation guidelines

For the two team members who verify events. Your labels decide which articles become **verified events**, the unit
the whole framing comparison is built on. Nothing becomes an event without your agreement.

**You need:** Excel, LibreOffice Calc or Google Sheets, and **your own workbook**: `data/annotation/annotator_A.xlsx`
or `data/annotation/annotator_B.xlsx`. Everything you need is inside it: the article leads, a "read full text" link to
every article, and drop-down lists for the labels, so you cannot mistype one. Urdu displays correctly; no import settings
are needed. Type only in the **yellow** columns. Do not add, delete, rename or move rows or columns; sorting and
filtering are fine.

**Time:** about 1 minute per row or pair once you are used to it. Priority-1 rows (300) + pairs (150) ≈ 7–8 hours each.

---

## 1. What "same event" means

> **Two articles report the same event when their main news is the same specific real-world occurrence:**
> the same happening (what), involving the same actors (who), at the same place (where), at the same time (when,
> usually within 1–2 days of each other).

Sharing a **topic**, a **person**, a **party** or a **country** is **not** enough.

Count as the same event:
- **Direct updates** of the occurrence: death toll rises, rescue continues, the FIR is filed, the injured are named.
- **Direct reactions** whose main subject is the occurrence: a party blaming the government *for this collapse*.
- **Editorials / opinion** whose main subject is the occurrence (`article_type = opinion` in the article table).
- Reports in either language, from any outlet, including likely translations (Tribune ↔ Daily Express).

Count as a **different** event:
- **Another occurrence of the same kind**: another blast, another court hearing, another price change.
- **A new development driven by different actors or a new decision** that the article treats as its own news,
  even if it is linked (e.g. a court petition *about* a sealing, reported as court news).
- An article that **mentions** the occurrence only in passing while its main news is something else.

If after reading the article you still cannot decide → `uncertain_needs_review`, and write why in `notes`.

## 2. Real examples from this corpus

| Proposed event | Article | Your label | Why |
|---|---|---|---|
| PE_010 Afghan school blast (28 Nov) | M0006 (EN) "Afghanistan school blast kills 7 students, injures up to 99" | `confirmed_same_event` | the occurrence itself |
| PE_010 | M0267 (UR) "افغانستان: اسکول کے قریب دھماکا، 7 طلبہ جاں بحق، 97 افراد زخمی" | `confirmed_same_event` | same blast, same figures, Urdu report |
| PE_010 | M0107 (EN) "2 children killed, man injured in Bannu blast targeting police vehicle" | `different_events` | another blast, other place (Bannu, Pakistan) |
| PE_009 Karachi Baloch Colony building collapse | M0198 (EN) "FIR over Karachi building collapse omits government officials…" | `confirmed_same_event` | direct consequence of this collapse |
| PE_009 | M0645 (EN) "JI blames PPP govt for Karachi's illegal construction boom" | read it: `confirmed_same_event` if the collapse is the main subject; `different_events` if it is a general attack on construction policy | reaction vs. general topic |
| PE_007 wheat import ceiling raised (ECC, 26–28 Nov) | M0868 (UR) "محکمہ خوراک سندھ نے آٹے کی قیمت مقرر کرنے کا نوٹیفکیشن جاری کردیا" | `different_events` | same topic (wheat/flour), different decision by a different body |
| PE_007 | M0052 (EN) "Makers step up rollout of electric bikes" | `different_events` | unrelated; similar economic vocabulary only |
| PE_020 IBSF snooker World Cup, Pakistan's run (24–26 Nov) | M0978 (UR) "پاکستان کے رانا عرفان نے اسنوکر ورلڈکپ کا فائنل جیت لیا" | team decision, see §5 | the *final*, while other members report the quarter-finals: is the event the tournament or the final? |
| PE_003 Fazl's Islamabad residence sealed (28 Nov) | M0602 (EN) "Fazl taken to hospital after govt denies 'detention' claims" (30 Nov) | team decision, see §5 | a linked but separate development |

## 3. The files

| File | What it is | Who fills it |
|---|---|---|
| `data/annotation/annotator_A.xlsx` | annotator A's workbook (sheets below) | annotator A, alone |
| `data/annotation/annotator_B.xlsx` | the same workbook for annotator B | annotator B, alone |
| `data/annotation/team_merges.xlsx` | 11 suggested merges of proposals that look like one story split by language | the team together, at the end |
| `data/annotation/adjudication.xlsx` | created by the first agreement run: the rows A and B disagree on | the team together |
| `outputs/event_balance_report.md` | which proposals can meet the balance rule (read only) | nobody |

Sheets in each annotator workbook:

| Sheet | Rows | What you do |
|---|---|---|
| `Instructions` | | read once |
| `1_Pairs` | 150 English–Urdu article pairs; no machine proposal shown | choose `label`: `same_event` / `different_event` |
| `2_Review` | 515 rows, one per (proposed event, article), grouped by event, highest similarity first | choose `human_status`; write `notes` |
| `Articles` | full cleaned text of every article, one paragraph per row | read; reached via the "read full text" links |

`2_Review` columns: `proposed_event_id`, `review_priority`, **`human_status`**, **`notes`** (yellow = you fill),
`proposed_event_description` (representative headline | date range | key anchors), `article_id`, `outlet`, `language`,
`publication_date`, `title`, `lead` (first paragraphs), `full_text` (link), `key_evidence` (shared names/numbers,
similarity), `mean_cosine_to_event`, `proposed_by` (= `auto_e5_anchors`: an automatic proposal from multilingual
embeddings + shared names/numbers; **no LLM, no human**), `annotator` (pre-filled A or B).

The machine's own guess (`proposed_status`) is **not in your workbook**, so it cannot influence you; it stays in
`data/cleaned/event_review_sheet.csv` for the analysis afterwards. Some rows are articles the machine did *not* put in
any event; they are listed under the most similar proposal so you can still pull them in.

The CSV files in `data/cleaned/` (`event_review_sheet.csv`, `event_pair_sample_blind.csv`, `proposed_event_merges.csv`)
are the sources the workbooks were built from. Do not edit them.

## 4. Step by step

**Step 0: get your workbook (5 min).** Pull the repository (or receive the file) and open your own workbook. Work
**alone**: do not open the other workbook or discuss rows until both of you are finished.

**Step 1: label the pairs first (≈ 2.5 h).** Sheet `1_Pairs`. For every row read the English and Urdu leads (click
"read full text" when the lead is not enough) and choose `label`: `same_event` or `different_event`. Do this
**before** `2_Review`, because the review sheet groups articles by the machine's proposals and could influence you.

**Step 2: label the review sheet (≈ 5 h for priority 1).** Sheet `2_Review`, already sorted by priority, event and
similarity.
1. Label **all priority-1 rows** (300). Priority-2 rows (215) belong to proposals that cannot meet the balance rule
   whatever you decide; label them if time allows.
2. For each `proposed_event_id`, first read the top 2–3 rows to fix *which occurrence* the event is, and write it in one
   line in `notes` of the first row (e.g. "Baloch Colony building collapse, Karachi, and its rescue / death toll").
3. For every row choose `human_status`: `confirmed_same_event`, `uncertain_needs_review` or `different_events`.

**Step 3: save and hand in.** Save as `.xlsx` (Google Sheets: *File → Download → Microsoft Excel (.xlsx)*). Keep the
file name. Send it to the person running the analysis; **do not push it to GitHub until both annotators are done**.

**Step 4: compute agreement (person running the analysis, 5 min).** Put both returned files in `data/annotation/`
(replacing the blank ones) and run:

```bash
python -m src.cleaning.compute_agreement --workbook-a data/annotation/annotator_A.xlsx --workbook-b data/annotation/annotator_B.xlsx
```

This writes `outputs/agreement_report.md` (Cohen's kappa for the review sheet and for the pairs),
`data/cleaned/review_disagreements.csv`, and **`data/annotation/adjudication.xlsx`**, one row per disagreement with
both answers side by side. Kappa ≥ 0.60 is usually read as substantial agreement. If it is lower, discuss where the
definitions in §1 were read differently, write the clarification into §5 of this file, and re-check those rows.

**Step 5: adjudicate together (≈ 1 h).** Open `adjudication.xlsx`; for each row discuss and choose `adjudicated_status`
(same three values). Leave no row empty.

**Step 6: decide merges together (≈ 20 min).** Open `team_merges.xlsx`. Each row says that `proposed_event_id` may be
the same story as `merge_into` (e.g. PE_044, three Urdu reports of the Karachi collapse, into PE_009, the English
reports). Read both descriptions and a few articles; choose `decision`: `merge` or `keep_separate`.

**Step 7: final run.**

```bash
python -m src.cleaning.compute_agreement --workbook-a data/annotation/annotator_A.xlsx --workbook-b data/annotation/annotator_B.xlsx --adjudication data/annotation/adjudication.xlsx --merges data/annotation/team_merges.xlsx
```

Result: `data/cleaned/verified_events.csv` (final IDs `EV_001`, …), and in `articles_clean_v2.csv` the confirmed
articles get `sampling_role = event_verified` and their `event_id`; proposed members that were not confirmed go back to
`background`. An event is verified only if its agreed `confirmed_same_event` members include **at least 2 English and
2 Urdu** articles.

Commit the four filled workbooks (`annotator_A.xlsx`, `annotator_B.xlsx`, `adjudication.xlsx`, `team_merges.xlsx`)
together with the outputs, so the result can be reproduced.

If the blank workbooks ever need rebuilding (only before anyone has labelled): `python -m src.cleaning.annotation_workbooks`.
It never overwrites an existing workbook unless given `--force`.

## 5. Hard cases (add your team's decisions here)

- **Linked merge decisions (Step 6).** Some proposals appear in more than one row of `team_merges.xlsx`, and every
  `merge` is applied transitively: PE_014 is suggested for merging into **both** PE_003 (Fazl's residence sealed) and
  PE_004 (Bilawal and the referendum). Choosing `merge` in both rows joins PE_003, PE_004 and PE_014 into one event.
  Read the linked rows (PE_003, PE_004, PE_014, PE_030, PE_032, PE_046) together and decide them as a set.
  In that file the `_a` columns describe `merge_into` and the `_b` columns describe `proposed_event_id`.

- **Running stories with several developments** (PE_003: Fazl's residence sealed on 28 Nov, reports of his son's
  arrest (denied by police), his move to hospital on 29–30 Nov, a petition in the Islamabad High Court on 30 Nov). Decide *as a team, before
  labelling*, whether the event is "the sealing of the residence" (then hospital and court items are
  `different_events`) or "the government action against Fazl, 27–30 Nov" (then they are the same). Write the decision
  here. Default if you have not decided: the narrower occurrence.
- **Political statements** (PE_004 new-provinces referendum debate, PE_016 PM speeches). A debate carried out through
  many separate statements over several days is a topic. The event is one statement, meeting or press conference;
  other people's statements on the same issue are `different_events`.
- **Tournaments with several stages** (PE_020: Pakistan's players reaching the knockouts (24 Nov) and the
  quarter-finals (25 Nov), and Rana Irfan winning the final (26 Nov) of the IBSF snooker World Cup; the semi-finals
  are a separate proposal, PE_041). Decide *as a team* whether the event is the whole
  tournament run or only the final, and write it here. Default: the whole run of one tournament counts as one event;
  a *different* tournament is a different event.
- **Dates.** Dawn print-edition items ("Newspaper") are dated the morning after the event, and Jang dates were
  recovered from the page. A one-day difference is normal and is not a reason for `different_events`.
- **Wire copies and translations.** If two outlets carry nearly the same text, they are still the same event (label
  normally). Possible Tribune ↔ Daily Express translations are listed in `data/cleaned/translation_candidates.csv`.
- **Unclear headline, clear body.** Always judge from the body text, not the headline alone.
- **Multi-story columns.** Dawn "DATA POINTS" (M0592) and "COMPANY NEWS" (M0597) bundle several unrelated items in one
  row. Label `confirmed_same_event` only if the item about this event is the column's main subject.
- **Event-date candidates.** `event_date_candidate` in the article table is an automatic guess (68% right on a full
  check). Use it as a hint only.
