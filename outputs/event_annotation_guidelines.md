# Event annotation guidelines

For the two team members who verify events. Your labels decide which articles become **verified events**, the unit
the whole framing comparison is built on. Nothing becomes an event without your agreement.

**You need:** a spreadsheet program that keeps UTF-8 (Excel: *Data → From Text/CSV*, file origin *65001: Unicode (UTF-8)*;
or LibreOffice / Google Sheets), and `data/cleaned/articles_clean_v2.csv` open in a second window to read articles
(look up `article_id`; read `title` and `text_clean`, or open `url`).
**When saving in Excel choose "CSV UTF-8 (Comma delimited)"**; plain "CSV" destroys the Urdu text (it becomes `???`).
Do not change, add or delete rows, and do not rename columns.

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
| `data/cleaned/event_pair_sample_blind.csv` | 150 English–Urdu article pairs. No proposal shown. | each annotator, own copy |
| `data/cleaned/event_review_sheet.csv` | 515 rows: one per (proposed event, article). | each annotator, own copy |
| `data/cleaned/proposed_event_merges.csv` | 11 suggested merges of proposals that look like one story split by language | the team together |
| `data/cleaned/proposed_events.csv` | one row per proposed event (read only) | nobody |
| `outputs/event_balance_report.md` | which proposals can meet the balance rule (read only) | nobody |

Review-sheet columns: `proposed_event_id`, `proposed_event_description` (representative headline | date range |
key anchors), `article_id`, `outlet`, `language`, `title`, `publication_date`, `key_evidence` (shared names/numbers,
similarity), `mean_cosine_to_event`, `proposed_status`, `review_priority`, `proposed_by` (= `auto_e5_anchors`: an
automatic proposal from multilingual embeddings + shared names/numbers; **no LLM, no human**), and the columns you fill:
**`human_status`**, **`annotator`**, **`notes`**.

`proposed_status` is the machine's guess: `confirmed_same_event` (strong evidence), `uncertain_needs_review`, or
`different_events` (an article from the original keyword clusters that the machine did *not* put in any event; it is
listed under the most similar proposal so you can still pull it in).

## 4. Step by step

**Step 1: copies (5 min).** Annotator A and annotator B each make their own copies; never edit the originals.

```
event_pair_sample_blind.csv  ->  pairs_A.csv   and  pairs_B.csv
event_review_sheet.csv       ->  review_A.csv  and  review_B.csv
```

**Step 2: label the pairs first, alone (≈ 2.5 h).** In your `pairs_X.csv`, for every row read both articles and set
`label` to `same_event` or `different_event`; put your name in `annotator`. Do this **before** the review sheet, so
the machine's proposals cannot influence you. Do not discuss pairs with the other annotator until both are finished.

**Step 3: label the review sheet, alone (≈ 5 h for priority 1).**
1. Hide the column `proposed_status` (right-click → Hide) so the guess does not anchor you.
2. Sort by `review_priority`, then `proposed_event_id`. Label **all priority-1 rows** (300). Priority-2 rows (215)
   belong to proposals that cannot meet the balance rule whatever you decide; label them if time allows.
3. For each `proposed_event_id`, first read the 2–3 articles with the highest `mean_cosine_to_event` to fix in your
   mind *which occurrence* the event is. Write it in one line in `notes` of the first row (e.g. "Baloch Colony
   building collapse, Karachi, and its rescue / death toll").
4. For every row set `human_status` to exactly one of `confirmed_same_event`, `uncertain_needs_review`,
   `different_events`; put your name in `annotator`.

**Step 4: compute agreement (5 min).** With both files filled:

```bash
python -m src.cleaning.compute_agreement --sheet-a review_A.csv --sheet-b review_B.csv \
    --pairs-blind-1 pairs_A.csv --pairs-blind-2 pairs_B.csv
```

This writes `outputs/agreement_report.md` (Cohen's kappa for the sheet and the pairs) and
`data/cleaned/review_disagreements.csv`. Kappa ≥ 0.60 is usually read as substantial agreement. If it is lower, discuss
where the definitions in §1 were read differently, write the clarification into §5 of this file, and re-check those rows.

**Step 5: adjudicate together (≈ 1 h).** For each row in `review_disagreements.csv`, discuss and agree. Add a column
`adjudicated_status` to **review_A.csv** and fill it only for those rows (same three values).

**Step 6: decide merges together (≈ 20 min).** Open `proposed_event_merges.csv`. Each row says that
`proposed_event_id` may be the same story as `merge_into` (e.g. PE_044, three Urdu reports of the Karachi collapse,
into PE_009, the English reports). Read both descriptions and a few articles; set `decision` to `merge` or
`keep_separate`. Leave no row empty.

**Step 7: final run.**

```bash
python -m src.cleaning.compute_agreement --sheet-a review_A.csv --sheet-b review_B.csv \
    --pairs-blind-1 pairs_A.csv --pairs-blind-2 pairs_B.csv --merges data/cleaned/proposed_event_merges.csv
```

Result: `data/cleaned/verified_events.csv` (final IDs `EV_001`, …), and in `articles_clean_v2.csv` the confirmed
articles get `sampling_role = event_verified` and their `event_id`; proposed members that were not confirmed go back to
`background`. An event is verified only if its agreed `confirmed_same_event` members include **at least 2 English and
2 Urdu** articles.

Commit your filled files (`review_A.csv`, `review_B.csv`, `pairs_A.csv`, `pairs_B.csv`, the merges file) together
with the outputs, so the result can be reproduced.

## 5. Hard cases (add your team's decisions here)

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
