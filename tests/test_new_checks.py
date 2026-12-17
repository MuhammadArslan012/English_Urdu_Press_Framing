"""Tests for explicit event-date extraction and the headline-vs-body check."""

import numpy as np
import pandas as pd

from src.cleaning import headline_check
from src.cleaning.dates import event_date_from_text, explicit_dates


def test_english_explicit_date_in_lead():
    t = "ISLAMABAD: Inflation was recorded at 9.49pc in the week ending on Nov 26, official data showed."
    assert event_date_from_text(t, "English", "2026-11-27") == ("2026-11-26", "Nov 26")


def test_urdu_explicit_date_with_urdu_digits():
    t = "کمالیہ میں 2 بھائیوں کی شادی کی تقریب ۲۲ نومبر کو منعقد کی گئی تھی۔"
    assert event_date_from_text(t, "Urdu", "2026-11-30") == ("2026-11-22", "22 نومبر")


def test_future_dates_are_announcements_and_skipped():
    t = "The talks will resume on December 5, officials said."
    assert event_date_from_text(t, "English", "2026-11-30") == (None, None)


def test_too_old_dates_skipped_and_weekdays_ignored():
    t = "The court met on Saturday. The case was first filed on 3 October."
    assert event_date_from_text(t, "English", "2026-11-30") == (None, None)


def test_only_lead_paragraphs_are_searched():
    t = "\n\n".join(["Para one.", "Para two.", "Para three.", "It happened on Nov 28."])
    assert event_date_from_text(t, "English", "2026-11-30") == (None, None)


def test_year_inferred_across_new_year():
    assert explicit_dates("It happened on 30 December.", "English", "2027-01-02")[0][2] == "2026-12-30"


def test_headline_body_flags_mismatch(monkeypatch):
    # 4 articles: headline i matches body i, except D (headline and body about different stories)
    H = np.eye(4, dtype=np.float32)
    H[3] = np.array([0, 1, 0, 0], dtype=np.float32)   # headline D is really about body B's story
    B = np.eye(4, dtype=np.float32)
    B[3] = np.array([0, 0, 1, 0], dtype=np.float32)   # D's own body is about something else
    calls = iter([H, B])
    monkeypatch.setattr(headline_check, "embed_texts", lambda inputs: next(calls))
    monkeypatch.setattr(headline_check.C, "HEADLINE_BODY_MAX_RANK", 1)
    df = pd.DataFrame({"article_id": ["A", "B", "C", "D"], "language": ["English"] * 4,
                       "title": list("abcd"), "text_clean": list("wxyz")})
    res, stats = headline_check.check(df)
    r = res.set_index("article_id")
    assert r.loc["A", "headline_body_rank"] == 1 and not r.loc["A", "headline_body_flag"]
    assert r.loc["D", "headline_body_cosine"] == 0.0 and r.loc["D", "headline_body_flag"]
    assert stats["English"]["flagged"] == 1


# ── title repetition and Tribune archive header ───────────────────────────────

from src.cleaning.boilerplate import clean_boilerplate  # noqa: E402


def test_repeated_headline_removed_but_standfirst_kept():
    t = ("PM Shehbaz condemns drone attack on Kuwait\nPremier reaffirms solidarity with Kuwait\n"
         "Prime Minister Shehbaz Sharif on Saturday condemned the attack.")
    out, hits = clean_boilerplate(t, "The Express Tribune", title="PM Shehbaz condemns drone attack on Kuwait")
    assert out.startswith("Premier reaffirms solidarity") and hits["title_repeated_in_body"] == 1


def test_headline_kept_when_title_differs():
    t = "A different first paragraph.\n\nMore text."
    out, hits = clean_boilerplate(t, "Daily Express", title="Some headline")
    assert out.startswith("A different first paragraph") and not hits["title_repeated_in_body"]


def test_tribune_archive_header_lines_removed():
    t = ("MQM-London hitman apprehended\nPolice claim he was involved in over 100 murders\nJune 28, 2020\n"
         "1 min read\nPHOTO: FILE\nKARACHI:\nThe Special Investigation Unit arrested a target killer.")
    out, hits = clean_boilerplate(t, "The Express Tribune", title="MQM-London hitman apprehended")
    assert "June 28, 2020" not in out and "min read" not in out and "PHOTO" not in out
    assert hits["tribune_archive_header_line"] == 3
    assert out.startswith("Police claim")


def test_embedded_tweet_link_and_signature_removed_but_text_kept():
    t = ("Officials welcomed the news.\n"
         "ستاروں سے آگے جہاں اور بھی ہیں! pic.twitter.com/gDKyTG5IA9\n"
         "— Prime Minister's Office (@PakPMO) November 28, 2026\n"
         "More at https://example.com/x and the story continues.")
    out, hits = clean_boilerplate(t, "The Express Tribune")
    assert "pic.twitter.com" not in out and "@PakPMO" not in out and "https://" not in out
    assert "ستاروں سے آگے جہاں اور بھی ہیں!" in out and "the story continues" in out
    assert hits["inline_tweet_link"] == 1 and hits["tweet_signature"] == 1 and hits["inline_url"] == 1
