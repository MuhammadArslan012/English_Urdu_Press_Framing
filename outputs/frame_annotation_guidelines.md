# Frame annotation guidelines (codebook, version 0.1: before pilot)

For the two team members who label frames. Your labels are the **human gold standard**: they measure how well the
automatic (LLM-assisted) frame detection works (frame classification F1), and how far two people agree
(inter-annotator agreement). Nothing is concluded about English vs Urdu framing until your labels exist.

**You need:** your frame workbook, Excel or Google Sheets, and the ability to read **both English and Urdu**.

| Stage | Annotator A | Annotator B |
|---|---|---|
| Pilot (now, 30 articles) | `data/annotation/frames_pilot_A.xlsx` | `data/annotation/frames_pilot_B.xlsx` |
| Main (only after the pilot is discussed, 215 articles each) | `data/annotation/frames_main_A.xlsx` | `data/annotation/frames_main_B.xlsx` |

**Time:** about 3–4 minutes per article (read it, answer the test questions, choose the frame).

---

## 1. What a frame is (and what it is not)

> **A frame is the angle a story is told from: which side of the event the article puts in front, and what it
> makes the reader feel or think about it.**

A frame is **not the topic**. The topic says *what* the story is about (politics, economy, crime; every article
already has a topic in the column `domain_category`). The frame says *how* it is told. One topic can be told in
several frames. Real example, all about the same Karachi building collapse (27–30 Nov):

| Article | Told as… | Frame |
|---|---|---|
| M0650 "Hopes fade as search for survivors nears end": the latest victim, Irfan, "a father of eight children"; his brother speaks | a personal story of victims and families | **human_interest** |
| M0198 "FIR over Karachi building collapse omits government officials despite SBCA action" | a question of who is to blame and who escaped blame | **responsibility** |
| M0003 "Death toll… rises to 12 as rescuers recover four more bodies" | an update: numbers, rescue progress, no angle pushed | **none** |

Judge the **article as written**, not the event, not the newspaper's reputation and not your own opinion of the
people in it.

## 2. The six labels

The five frames are the generic news frames of Semetko & Valkenburg (2000), the most widely used frame set in news
research, plus `none`. The test questions are adapted from their codebook (the question about pictures is left out
because we have only text).

### `conflict`: told as a disagreement or contest between sides
Test questions:
1. Does the article show disagreement between parties, individuals, groups or countries?
2. Does one side reproach, accuse or attack another?
3. Does it refer to two or more sides of the issue?
4. Does it refer to winners and losers (in a dispute, not a routine sports score; see §5)?

### `human_interest`: told through people, emotions and personal stories
1. Does it give the issue a human face: a named or described individual, a victim, a family, a hero?
2. Does it use words or personal details that create sympathy, compassion, outrage or fear?
3. Does it stress how individuals or families are affected?
4. Does it go into the private or personal lives of the people involved?

### `economic`: told through money, costs, gains and losses
1. Does it mention financial losses or gains, now or in the future?
2. Does it mention costs, prices or the amount of money involved?
3. Does it refer to the economic consequences of doing or not doing something?

### `responsibility`: told as a question of who caused it or who must solve it
1. Does it suggest that some level of government (or an institution) is responsible for the problem?
2. Does it suggest that some level of government (or an institution) can or should fix it?
3. Does it suggest a solution to the problem?
4. Does it suggest that an individual or group is responsible?
5. Does it suggest the problem needs urgent action?

### `morality`: told as a question of right and wrong, values or religion
1. Does it contain a moral message?
2. Does it refer to God, religion or religious teachings to make its point?
3. Does it prescribe how people or society ought to behave?

Real example: M0224 (opinion) "Institutions above individuals: a call for national integrity": speaks of the
country's "moral deterioration" and says genuine power lies in "patience and… restraint". That is a moral message
and a prescription of how to behave → `morality`.

### `none`: a plain report with no clear angle
Use it when the article only reports facts (announcements, schedules, routine results, price lists, official
notices) and none of the frames above is clearly pushed. `none` is a real answer, not a failure: many news items are
like this.

## 3. How to decide (step by step, per article)

1. **Read the headline, the first paragraphs, then the rest.** For a long article, read at least the first half
   and skim the rest.
2. **Answer the test questions in your head** for each frame. A frame is a candidate when the answer to at least
   one of its questions is a clear **yes** that matters to the article, not a single word in passing.
3. **Choose the `dominant_frame`:** the candidate that the **headline and the first paragraphs** put in front, and
   that takes up most of the article. If two candidates seem equal, choose the one the headline expresses.
4. **Optionally choose a `secondary_frame`:** a second frame that is clearly present but less important. Leave it
   empty if there is none. Never put the same frame twice.
5. If no candidate is clear → `dominant_frame = none`.
6. If you really cannot decide between two frames, choose the better one and write `unsure: X or Y` in `notes`.

Example of a mixed article: M0645 "JI blames PPP govt for Karachi's illegal construction boom". JI accuses the
Sindh government (`conflict`: one party reproaches another) **and** holds the government and the building authority
"responsible for the collapse" (`responsibility`). The headline's verb is *blames*, and most of the text is about who
is at fault, so: `dominant_frame = responsibility`, `secondary_frame = conflict`. (A reasonable annotator could weigh
it the other way. That is exactly why two people label and we measure agreement.)

## 4. The workbook

Sheets: `Instructions`, `Frames` (one row per article: you label here) and `Articles` (the full text, one paragraph
per row; the "read full text" link jumps there; click the `Frames` tab to go back). Columns in `Frames`: `row`,
`article_id`, `language`, `title`, `lead`, `full_text` (link), `annotator` (pre-filled), in the main workbook also
`in_agreement_set`, and the columns you fill (yellow, with drop-down lists):

| Column | Allowed values |
|---|---|
| `dominant_frame` | `conflict`, `human_interest`, `economic`, `responsibility`, `morality`, `none` |
| `secondary_frame` | the same list without `none`, or empty |
| `notes` | free text (required when you are unsure) |

The **newspaper's name and web address are hidden**, so that what you expect of an outlet cannot influence you. (A
few articles name their own paper in the text, e.g. "told The Express Tribune"; ignore it.) You will still see
whether an article is English or Urdu; judge both by the same rules.

## 5. Hard cases (decisions so far; the pilot will add more)

- **Sports.** A routine match report or result ("Pakistan beat X by 5 wickets") is `none`, even though it has
  winners and losers. It is `conflict` only if the article stresses a dispute (a row with the board, an accusation of
  cheating); `human_interest` if it is built around a player's personal story.
- **Accidents and disasters.** Death toll and rescue updates → `none`, unless the article dwells on victims' lives and
  families (`human_interest`) or on who is to blame (`responsibility`).
- **Politicians' statements.** A statement attacking an opponent → `conflict`. A statement saying what the government
  will do about a problem → `responsibility`. A statement that is only a ceremony or greeting → `none`.
- **Prices and markets.** Price changes, budgets, tariffs → `economic`, unless the article is mainly about who
  caused the price rise (`responsibility`) or about families who cannot afford it (`human_interest`).
- **Opinion pieces / editorials.** Label them like news, by their main angle. They often have a clear frame.
- **Religious content.** An article that only *reports* a religious event (Eid prayers held) is `none`. It is
  `morality` only if it uses religion or values to judge or to tell people how to behave.

## 6. Rules

- **Work alone.** Do not discuss articles with the other annotator until both are finished.
- **Do not use ChatGPT, Claude or any AI tool, and do not use machine translation for the labels.** Your labels are
  the yardstick the AI is measured against; if an AI helped produce them, the F1 score would be meaningless.
- Only type in the yellow columns. Do not add, delete, rename or move rows or columns.
- Save as `.xlsx` and send the file to the person running the analysis; do not upload it to GitHub before both
  annotators are done.

## 7. Process

**Step 1: pilot (30 articles, about 2 hours each).** Both annotators label the same 30 articles: 15 English
(Dawn 8, Tribune 7) and 15 Urdu (Jang 7, Daily Express 8), spread over topics, chosen at random (seed 42) from
articles outside every proposed event, so they are never reused in the main sample (list:
`data/cleaned/frame_pilot_sample.csv`). Then:
- compute agreement (person running the analysis):
  `python -m src.cleaning.frame_workbooks agree --sample pilot`
  → `outputs/frame_pilot_agreement.md` (kappa on `dominant_frame`, a table of which frames get confused) and
  `data/annotation/frames_pilot_adjudication.xlsx` (the disagreements);
- meet, go through every disagreement, and find out *why*: an unclear definition, or a missing hard case?
- write each decision into §5, and update the version number at the top.
- If many articles fit no frame well (for example many security-angle stories), the team may add **one** frame,
  with a definition and test questions in §2. The list is fixed after the pilot and not changed again.

**Step 2: main labelling (start only after the pilot meeting).** 280 articles, 140 English and 140 Urdu (list:
`data/cleaned/frame_main_sample.csv`):
- **205 event articles:** every priority-1 article the machine linked to a proposed event. The verified events will
  come from these, so the English vs Urdu framing comparison can use human labels. (The 4 articles used as examples
  in this codebook are left out, because you have already seen suggested answers for them.)
- **75 random articles** from the rest of the corpus, so that every frame has enough examples for a fair F1 score.

Each workbook has **215 rows**: **150 shared** (`in_agreement_set = yes`, labelled by both of you, for kappa) and
**65 of your own** (`no`, labelled only by you). Label all 215 the same way; the column only tells the analysis
which rows to compare. About 12–13 hours each; spread it over two weeks.

If the pilot meeting changes the frame list (an added frame), the main workbooks are rebuilt **before anyone starts**:
`python -m src.cleaning.frame_workbooks build --sample main --force` (after updating `FRAMES` in the code).

**Step 3: agreement and adjudication.** `python -m src.cleaning.frame_workbooks agree --sample main` computes
kappa (aim: ≥ 0.60) and writes `frames_main_adjudication.xlsx`. Meet and choose `final_dominant_frame` (and
optionally `final_secondary_frame`) for every row, then run
`python -m src.cleaning.frame_workbooks agree --sample main --adjudication data/annotation/frames_main_adjudication.xlsx`
→ `data/cleaned/frame_gold_main.csv`: the **gold labels** (agreed labels + adjudicated ones).

**Step 4: the machine is tested.** Only after the gold labels are fixed is the LLM-assisted frame detection run and
compared with them (F1 per frame and overall). Its output is never shown to you before your labelling is finished.

## 8. Quick reference

| Label | One-line test |
|---|---|
| `conflict` | Is it mainly **sides fighting or accusing** each other? |
| `human_interest` | Is it mainly **people's lives and feelings**? |
| `economic` | Is it mainly **money, costs, prices**? |
| `responsibility` | Is it mainly **who is to blame / who must fix it**? |
| `morality` | Is it mainly **right and wrong, values, religion**? |
| `none` | Just facts, **no angle pushed**. |
