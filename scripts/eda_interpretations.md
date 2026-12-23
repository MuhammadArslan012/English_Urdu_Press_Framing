## overview
**Interpretation.** The clean file keeps all 1,000 rows (982 included, 18 rejected duplicates flagged rather than deleted) and adds 31 engineered columns to the 15 original ones. The two languages are almost balanced (483 English, 499 Urdu), but English articles are about twice as long as Urdu ones (median 428 vs 185 words), a difference every later measure has to account for.

## features
**Interpretation.** Most engineered columns are filled for every article; the sparse ones are sparse by design. `event_date_candidate` (4.8%) is filled only where the lead states an explicit date, `possible_translation_of` (0.8%) only for the 4 flagged translation pairs, `proposed_event_id` (33.6%, i.e. 330 articles) only for members of a proposed event, and `duplicate_of` is empty for included articles because only the rejected copies carry it. The e5 embeddings (982 × 768) and the anchors are the features that make English–Urdu matching possible.

## summary
**Interpretation.** Cleaning removed 18 of 1,000 rows, all duplicates and 17 of them Dawn web/print copies of the same story. The big change is Jang: mean length fell from 1,850.7 to 180.1 words because the stored text was mostly ticker contamination, and its body now comes from the re-fetched page. Jang's 150 missing and 100 unreliable dates were replaced by page dates; 2 remain missing.

## outlets
**Interpretation.** The corpus stays close to balanced: 483 English (Dawn 233, Tribune 250) and 499 Urdu (Jang 249, Daily Express 250). Only Dawn lost a noticeable share (17 duplicates), so outlet comparisons need no re-weighting.

## length
**Interpretation.** The 6× Jang-vs-Express gap was Jang contamination, not truncated Express articles (0 of 48 re-fetched Express articles were truncated); after cleaning Jang is the shortest outlet (median 148 words). English articles remain about twice as long as Urdu ones (medians 462 and 394.5 vs 148 and 223.5), which matters for any length-sensitive frame measure.

## timeline
**Interpretation.** Although the window is Sept–Nov 2026, 92.4% of in-window articles are dated 24–30 Nov, and Dawn and Jang have no September or October articles at all. Event comparison is therefore limited to late-November stories, and no "over time" claim can be made from this corpus.

## missing
**Interpretation.** Core fields are complete everywhere; `publication_date` is missing only for 2 Jang articles, and `author` is missing for all Jang articles because Jang prints no bylines. `event_date` is empty by design until humans confirm a date, and `possible_translation_of` and `proposed_event_id` are sparse because they are filled only for flagged translations and proposed-event members.

## domain
**Interpretation.** Both languages share a similar broad mix (Business, Politics and Sports are large in both), but Urdu carries clearly more Courts & Crime (78 vs 38) and Entertainment (25 vs 5). 168 articles are Unassigned and 539 labels come from keyword rules, so shares are indicative only.

## events_size
**Interpretation.** The 28 keyword clusters became 80 much smaller proposed events (mean 4.12 articles), which is what single occurrences in a one-week sample look like. 15 proposals meet the balance rule (≥ 2 English and ≥ 2 Urdu articles), and all are proposals until the team's review.

## events_lang
**Interpretation.** The largest proposals are clear single stories covered in both languages, e.g. PE_001, the astronaut's video call and mission (7 EN / 11 UR). Others are one-language (PE_008: 0 EN / 8 UR; PE_013: 6 EN / 0 UR) or lopsided, so language balance, not topic overlap, is the main bottleneck for an English-vs-Urdu event comparison.

## events_outlets
**Interpretation.** 11 of the 80 proposed events are covered by all four outlets, 12 by three, 39 by two and 18 by one. The four-outlet events are the best framing candidates because they hold both the language and the outlet contrast.

## lag
**Interpretation.** In 18 of 37 cross-lingual proposals both languages report on the same day; Urdu is first in 13 and English in 6. This mostly reflects collection (Dawn's articles only start on 26 Nov, and Dawn is the first English outlet in 8 of the 13 Urdu-first cases) rather than news speed, so no conclusion about which language reports first should be drawn.

## dups
**Interpretation.** 14 of 18 duplicates are within one outlet; 4 are the same wire story run by two outlets and can be restored from the rejection log. Only 4 Tribune–Daily Express pairs are flagged as likely translations (cosine 0.885–0.937, same or next day, shared numbers), so same-group translation is rare in this sample.

## keywords
**Interpretation.** Every outlet's most widespread words are general political vocabulary (government, minister; حکومت, وزیر). Jang's top 15 includes پولیس (police, in 14.9% of its articles), but Daily Express uses it just as widely (15.2%), so single-word lists do not separate the outlets; they describe content, not frames.

## funnel
**Interpretation.** 334 pages were re-fetched (all 250 Jang plus 84 checks elsewhere); the re-fetched body replaced the stored one for 248 Jang articles, while the other outlets kept their stored text because it was confirmed complete. 18 rows were rejected, leaving 982.

## domain_share
**Interpretation.** As shares of each language, the clearest differences are Courts & Crime (Urdu 18.6% vs English 9.6%, +9.0 points), Sports (English 20.8% vs 13.1%) and Entertainment (Urdu 6.0% vs 1.3%). Urdu papers devote proportionally more space to crime and entertainment, English papers to sport; this is a coverage difference, not yet a framing one.

## bylines
**Interpretation.** About a third of English articles come from news agencies (Dawn 77, Tribune 78, mostly AFP and Reuters), while the Urdu outlets credit none: Daily Express uses unnamed desks (154) or named reporters (95), and Jang prints no bylines at all. This matters for framing: agency copy carries the agency's framing rather than the paper's own, so source type should be controlled for when comparing English and Urdu.

## same_event_length
**Interpretation.** For the same balanced events, English articles are longer in 14 of 15 cases, with a median English-to-Urdu length ratio of 2.39; the only exception is PE_016 (the PM's "bitter decisions" speech), where the Urdu reports are long (median 1,311 words). Urdu papers cover the same occurrences much more briefly, so frame measures must be normalised for length.

## distinctive_words
**Interpretation.** Within each language the outlet differences on the same events are weak (no z-score above 2.5 with about 30 articles per outlet) and mostly reflect which stories each outlet covered more, e.g. Dawn's "alliance", "riyadh" (Makkah alliance) vs Daily Express's "مولانا", "الرحمن", "اسلم غوری" (the Fazl story). The Tribune side also shows Arabic and Urdu words from quoted tweets, which are kept as real quotations.

## headline_body
**Interpretation.** For 75.8% of English and 87.0% of Urdu articles the headline's own body is its single best match among all bodies, and 13 articles (12 English, 1 Urdu) were flagged for a check. A manual read found all 13 correctly paired: the flags come from figurative headlines ("Deep breath", "Loose talk"), multi-story columns ("DATA POINTS", "COMPANY NEWS") and headlines that pick one angle of a broad story, so there are no headline–body mismatches in the corpus.

## event_dates
**Interpretation.** Only 47 of 982 articles state an explicit day and month for the occurrence in their lead; most reports use relative terms ("on Saturday"). A manual check of all 47 found 32 (68%) to be the date of the article's main occurrence and 15 to be background dates, so these stay as unverified `event_date_candidate` values and `event_date` remains empty until confirmed.
