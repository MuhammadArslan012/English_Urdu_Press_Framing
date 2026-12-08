## summary
**Interpretation.** Cleaning removed 18 of 1,000 rows (2 exact and 16 near duplicates), 17 of them from Dawn, where the
same story was collected under a web URL and a print ("Newspaper") URL. The largest change is in Jang: mean length fell
from 1,850.7 to 180.2 words (median 1,787.5 → 148) because the stored text was mostly ticker and related-story
contamination; the body now comes from the re-fetched page. Dawn, Tribune and Daily Express lengths barely moved
(only widget and print-edition lines were removed). Jang's 150 missing and 100 unreliable dates (collection
timestamps) were replaced by page dates; 2 remain missing.

## outlets
**Interpretation.** After cleaning the corpus is still close to balanced: 483 English (Dawn 233, Tribune 250) and 499 Urdu
(Jang 249, Daily Express 250). Dawn is the only outlet that lost a noticeable share (17 duplicates), so outlet-level
comparisons need no re-weighting, but Dawn counts should be read as 233, not 250.

## length
**Interpretation.** Before cleaning, Jang looked 6× longer than Daily Express (mean 1,851 vs 297 words), which suggested
truncated Express snippets. The re-fetch showed the opposite: Express was complete (0 of 48 re-fetched articles
truncated) and Jang was inflated. After cleaning Jang is the *shortest* outlet (mean 180, median 148 words) and Express is
unchanged. English articles remain about twice as long as Urdu ones (medians 462 and 402.5 vs 148 and 223.5), which matters for
any length-sensitive frame measure. Length outliers flagged per outlet (IQR on log words): Dawn 6 short / 1 long,
Tribune 2 / 1, Jang 0 / 1, Express 0 / 5; they are kept.

## timeline
**Interpretation.** The study window is nominally Sept–Nov 2026, but the corpus is effectively one week: 92.4% of in-window
articles are dated 24–30 Nov, and Dawn and Jang have no September or October articles at all. Only Tribune
(6 + 3) and Daily Express (6 + 13) contribute to the earlier months. 54 articles fall outside the window (flagged, kept) and
2 Jang dates are unknown. Cross-lingual event matching is therefore limited to late-November stories, and any
"over time" claim from this corpus would be unsupported.

## missing
**Interpretation.** Core fields (title, text_clean, summary, category, domain_category, date_source) are complete for
every outlet. `publication_date` is missing only for the 2 unrecoverable Jang articles (0.8% of Jang). `author` is
missing for all Jang articles (the outlet does not publish bylines in the collected pages) and for 0.4–3% elsewhere.
`event_date` is empty everywhere by design (not extracted in this phase). `possible_translation_of` and
`proposed_event_id` are sparse by construction: only 4 Tribune–Express pairs are flagged, and only articles in a
proposed event have a `proposed_event_id` (26–43% per outlet).

## domain
**Interpretation.** With the fixed taxonomy, both languages cover the same broad mix: Business & Economy (85 EN / 79 UR),
Politics & Government (70 / 67) and Sports (82 / 55) are large in both. Urdu has clearly more Courts & Crime (78 vs 38)
and Entertainment & Culture (25 vs 5); English has more Health & Education (36 vs 24). 166 articles (86 EN / 80 UR) stay
Unassigned, and 541 labels come from keyword rules, not outlet labels, so domain shares are indicative only.

## events_size
**Interpretation.** The 28 original keyword clusters were broken into 85 proposed events with a mean of 3.93 articles. Most
proposals are small (2–4 articles), which is what single occurrences in a one-week sample look like; the
original clusters, by contrast, spanned up to 2,347 days and 27 of 28 were flagged as topic-like. Only 15 proposals
meet the balance rule (≥ 2 English and ≥ 2 Urdu articles) and 40 are cross-lingual at all. These are proposals:
none is an event until the team's review confirms it.

## events_lang
**Interpretation.** The largest proposals are clear single stories reported in both languages, e.g. PE_001 (the Pakistani
astronaut's mission, 6 EN / 11 UR), PE_005 (Asia Cup Rising Stars final, 4 / 6), PE_011 (Afghan school blast, 5 / 2).
Several large proposals are one-language only (PE_007 and PE_009 Urdu-only; PE_014 English-only), and many are lopsided
(e.g. 6 EN / 1 UR). Language balance, not topic overlap, is the main bottleneck for an event-centred
English-vs-Urdu comparison in this corpus.

## events_outlets
**Interpretation.** 11 of the 85 proposed events are covered by all four outlets, 13 by three, 40 by two and 21 by one.
The four-outlet events are the best candidates for framing comparison, because they hold both the language and the
outlet contrast (including the two Express Media Group titles).

## lag
**Interpretation.** For the 40 cross-lingual proposals, the first English and first Urdu articles are on the same day in 22
cases; Urdu is first in 13 (by one day in 11, by two and three days once each) and English first by one day in 5.
This is largely a collection artefact, not news speed: in 8 of those 13 the first English article is Dawn's, and Dawn's
articles all date from 26–30 Nov, so stories the Urdu outlets carried earlier can only appear "late" in Dawn; Dawn's print ("Newspaper") items are also dated the next
morning. Dates have 1-day resolution. No conclusion about which language reports first should be drawn from this.

## dups
**Interpretation.** 14 of the 18 duplicate rejections are within one outlet (mostly Dawn web vs print copies). 4 are across
outlets: the same wire story run by two outlets (3 English pairs, 1 Urdu pair). These are reversible from
`rejected_articles.csv` if wire-copy framing becomes a research question. Across languages, 4 Tribune–Daily Express pairs
are flagged as possible translations (same day or next day, shared numbers, e5 cosine 0.885–0.939); they are flagged,
not removed, because they are still two outlets' publications. For a typical Tribune article the best Express match is
around 0.81 (median), below the 0.88 threshold, so same-group translation is rare in this sample; the cosine alone is not
enough: 6 of 250 Tribune articles reach the threshold, and 2 of those fail the date or shared-number checks.

## keywords
**Interpretation.** Document-frequency keywords are dominated by general political vocabulary in every outlet
(government/minister/national in English; حکومت, وزیر, جاری, میڈیا in Urdu). Jang shows more law-and-order and local terms
(پولیس, کراچی), which is consistent with its larger Courts & Crime share. These lists describe the corpus; they are
not frames.

## funnel
**Interpretation.** From 1,000 stored articles, 334 pages were re-fetched (all 250 Jang plus 84 validation and flagged
articles from the other three outlets). The re-fetched body replaced the stored body for 248 Jang articles; every other
outlet kept its stored text because the re-fetch confirmed it was complete (1 Tribune URL now serves a different story
and was kept as stored). 18 rows were rejected and 982 form the final clean set. Re-fetch failures: 1 (Jang M0353, no
article body on the page any more).
