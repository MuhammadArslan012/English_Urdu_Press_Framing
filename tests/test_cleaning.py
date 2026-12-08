"""Unit tests for the cleaning stage: python -m pytest -q"""

import pandas as pd
import pytest

from src.cleaning import config as C
from src.cleaning.boilerplate import clean_boilerplate, dawn_reflow, jang_stored, tribune
from src.cleaning.dates import (date_from_url, extract_date_candidates, parse_english_date,
                                parse_iso_like, parse_urdu_date, to_ascii_digits)
from src.cleaning.dedup import find_duplicates
from src.cleaning.entities import entities, numbers
from src.cleaning.language import non_article_reason, script_shares, script_status
from src.cleaning.normalize import normalize_common, normalize_urdu
from src.cleaning.refetch import title_similarity


# ── Urdu normalisation ────────────────────────────────────────────────────────

def test_arabic_yeh_kaf_heh_are_unified():
    assert normalize_urdu("علي") == "علی"                 # ي -> ی
    assert normalize_urdu("كراچی") == "کراچی"            # ك -> ک
    assert normalize_urdu("مكه") == "مکہ"                 # ك -> ک, ه -> ہ
    assert normalize_urdu("مصطفى") == "مصطفی"            # ى -> ی


def test_do_chashmi_heh_is_kept():
    assert normalize_urdu("پھر") == "پھر"                 # ھ (U+06BE) untouched


def test_heh_with_hamza_becomes_heh_goal_hamza():
    assert normalize_urdu("هٔ") == "ۂ"


def test_tatweel_and_zero_width_removed():
    assert normalize_urdu("پاکـــستان​") == "پاکستان"
    assert "﻿" not in normalize_urdu("﻿سلام")


def test_zwnj_between_words_becomes_space():
    assert normalize_common("abc‌def") == "abc def"


def test_diacritics_stripped_but_hamza_letters_kept():
    assert normalize_urdu("بُشریٰ", strip_diacritics=True) == "بشری"
    assert normalize_urdu("بُشریٰ", strip_diacritics=False) == "بُشریٰ"
    assert normalize_urdu("جائے") == "جائے"              # ئ is a letter, not a diacritic


def test_urdu_full_stop_preserved_and_paragraphs_kept():
    out = normalize_urdu("پہلا جملہ۔ دوسرا جملہ۔\n\n\nنیا پیراگراف۔")
    assert out.count("۔") == 3
    assert out.count("\n\n") == 1


def test_presentation_forms_folded():
    assert normalize_urdu("ﻣﻦ") == "من"           # isolated/initial forms -> base letters


# ── dates ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,iso", [
    ("30 نومبر ، 2026", "2026-11-30"),
    ("۳۰ نومبر ۲۰۲۶", "2026-11-30"),
    ("1 ستمبر, 2026", "2026-09-01"),
    ("12 اکتوبر 2026", "2026-10-12"),
    ("بدھ 4 دسمبر 2026", "2026-12-04"),
])
def test_parse_urdu_dates(raw, iso):
    assert parse_urdu_date(raw) == iso


def test_urdu_date_invalid_day_returns_none():
    assert parse_urdu_date("31 نومبر 2026") is None


def test_urdu_digits_to_ascii():
    assert to_ascii_digits("۱۲۳٤٥") == "12345"


def test_iso_keeps_local_calendar_date():
    assert parse_iso_like("2026-11-28T23:45:47+05:00") == "2026-11-28"


@pytest.mark.parametrize("raw,iso", [("November 30, 2026", "2026-11-30"), ("30 Nov 2026", "2026-11-30"),
                                     ("Sep 1, 2026", "2026-09-01")])
def test_parse_english_dates(raw, iso):
    assert parse_english_date(raw) == iso


def test_date_from_url():
    assert date_from_url("https://x.pk/2026/11/30/story")[0] == "2026-11-30"
    assert date_from_url("https://jang.com.pk/news/1638043")[0] is None


def test_date_candidates_priority_order():
    from bs4 import BeautifulSoup
    html = """<html><head><meta property="article:published_time" content="2026-11-28T13:45:47+00:00"/>
    <script type="application/ld+json">{"datePublished": "2026-11-28T18:45:47+05:00"}</script>
    <meta property="og:image" content="https://jang.com.pk/assets/uploads/updates/2026-11-27/1.jpg"/></head>
    <body><div class="detail-time">30 نومبر ، 2026</div></body></html>"""
    c = extract_date_candidates(BeautifulSoup(html, "html.parser"), "https://jang.com.pk/news/1",
                                visible_selectors=(".detail-time",))
    assert [x[0] for x in c] == ["meta", "json_ld", "visible", "image_path"]
    assert c[2][2] == "2026-11-30"


# ── boilerplate ───────────────────────────────────────────────────────────────

JANG_SAMPLE = "\n\n".join([
    "متن کا پہلا جملہ۔متن کا دوسرا جملہ۔",        # run-on body
    "متن کا پہلا جملہ۔",
    "خبر کارڈ: کچھ اور ہوالیڈ",                    # inline card (repeated)
    "خبر کارڈ: کچھ اور ہوالیڈ",
    "لیڈ",
    "متن کا دوسرا جملہ۔",
    "قومی خبریں سے مزید",
    "ٹکر ایکلیڈ ایک", "ٹکر ایکلیڈ ایک", "لیڈ ایک",
])


def test_jang_ticker_and_inline_cards_removed():
    out, hits = jang_stored(JANG_SAMPLE)
    assert out == "متن کا پہلا جملہ۔\n\nمتن کا دوسرا جملہ۔"
    assert hits["jang_ticker_cut_at_section_marker"] == 1
    assert hits["jang_runon_first_paragraph_removed"] == 1


def test_tribune_comments_widget_removed():
    out, hits = tribune("Body one.\nBody two.\nPublished in The Express Tribune, June 28th, 2020.\nCOMMENTS (2)")
    assert out == "Body one.\n\nBody two."
    assert hits["tribune_comments_widget"] == 1 and hits["tribune_print_edition_line"] == 1


def test_dawn_split_links_rejoined():
    out, hits = dawn_reflow("Sindh CM Murad Ali Shah \n\nsaid\n\n categorically that it was wrong.\n\nNew para.")
    assert out == "Sindh CM Murad Ali Shah said categorically that it was wrong.\n\nNew para."
    assert hits["dawn_split_link_rejoined"] == 2


def test_dawn_print_line_removed():
    out, _ = clean_boilerplate("Real text here.\n\nPublished in Dawn, November 30th, 2026", "Dawn")
    assert out == "Real text here."


def test_generic_rules_do_not_touch_long_paragraphs():
    long_para = "Read more " + "word " * 40
    out, hits = clean_boilerplate(long_para, "Daily Express")
    assert out.strip() == long_para.strip() and not hits


@pytest.fixture(scope="module")
def stored():
    if not C.MAIN_CSV.exists():
        pytest.skip("original data not available")
    return pd.read_csv(C.MAIN_CSV, encoding="utf-8-sig", dtype=str).set_index("article_id")


def test_real_jang_sample_has_no_ticker_left(stored):
    r = stored.loc["M0251"]
    out, _ = clean_boilerplate(r["text"], "Jang")
    assert "سے مزید" not in out
    assert "نہال ہاشمی" not in out                       # first ticker card in the stored text
    assert out.startswith("وفاقی وزیر موسمیاتی تبدیلی")
    assert len(out.split()) < 0.2 * len(r["text"].split())


def test_real_tribune_samples_lose_comments(stored):
    trib = stored[stored["outlet"] == "The Express Tribune"].head(20)
    for t in trib["text"]:
        out, _ = clean_boilerplate(t, "The Express Tribune")
        assert not out.rstrip().endswith("COMMENTS")


def test_real_express_text_unchanged_by_boilerplate(stored):
    t = stored.loc["M0376", "text"]
    out, hits = clean_boilerplate(t, "Daily Express")
    assert not hits and out.split() == t.split()


# ── language / script ─────────────────────────────────────────────────────────

def test_script_shares():
    assert script_shares("پاکستان")["arabic_share"] == 1.0
    assert script_shares("Pakistan")["arabic_share"] == 0.0
    assert script_shares("123")["arabic_share"] is None


def test_script_status_mixed_vs_wrong():
    assert script_status("Pakistan is a country", "English") == "ok"
    assert script_status("English text " * 20 + "التحالف الدفاع", "English") == "mixed_script"
    assert script_status("پاکستان ایک ملک ہے", "English") == "wrong_language"
    assert script_status("پاکستان ایک ملک ہے", "Urdu") == "ok"


def test_non_article_rules():
    timings = " ".join(f"{h}:{m:02d}" for h, m in [(5, 10), (12, 30), (15, 45), (17, 20), (18, 40)])
    assert non_article_reason("آج کے اوقات نماز", "فجر " + timings, 10) == "prayer_or_namaz_timings"
    assert non_article_reason("Advertisement: buy now", "x " * 100, 10) == "advertisement_or_notice"
    assert non_article_reason("A headline here", "A headline here", 10) == "headline_only"
    assert non_article_reason("Title", "word " * 5, 10) == "too_short_body"
    assert non_article_reason("فجر کی نماز کے لیے بچوں کا شوق", "خبر " * 100, 10) is None  # news about prayer


# ── dedup / anchors ───────────────────────────────────────────────────────────

def _frame(rows):
    df = pd.DataFrame(rows, columns=["article_id", "language", "outlet", "text_clean", "in_window"])
    df["word_count"] = df["text_clean"].str.split().str.len()
    return df


def test_exact_and_near_duplicates_keep_one_copy():
    base = "The federal cabinet approved the wheat import plan on Friday after a long meeting in Islamabad. " * 3
    df = _frame([
        ("M0002", "English", "Dawn", base, "True"),
        ("M0001", "English", "Dawn", base, "True"),                                  # exact copy
        ("M0003", "English", "Dawn", base + " Officials confirmed.", "True"),       # near copy
        ("M0004", "English", "Dawn", "A completely different story about cricket scores and a match. " * 3, "True"),
        ("M0005", "Urdu", "Jang", base, "True"),                                     # other language: ignored
    ])
    d = find_duplicates(df).set_index("article_id")
    assert len(d) == 2
    kept = (set(df["article_id"]) - set(d.index)) & {"M0001", "M0002", "M0003"}
    assert len(kept) == 1                                    # one copy of the group survives
    assert set(d["duplicate_of"]) == kept                    # every rejected copy points to the survivor
    assert kept == {"M0003"}                                 # longest copy is preferred
    assert "M0004" not in d.index and "M0005" not in d.index


def test_exact_duplicate_type():
    t = "Identical text of a short wire story about a meeting. " * 4
    df = _frame([("M0001", "English", "Dawn", t, "True"), ("M0002", "English", "The Express Tribune", t, "True")])
    d = find_duplicates(df)
    assert len(d) == 1 and d.iloc[0]["dup_type"] == "exact_duplicate"
    assert d.iloc[0]["article_id"] == "M0002" and d.iloc[0]["duplicate_of"] == "M0001"
    assert not d.iloc[0]["same_outlet"]
    assert "M0004" not in d.index and "M0005" not in d.index


def test_dedup_prefers_in_window_copy():
    t = "Same wire story text repeated in two places for the test. " * 4
    df = _frame([("M0001", "English", "Dawn", t, "False"), ("M0002", "English", "Dawn", t, "True")])
    d = find_duplicates(df)
    assert d.iloc[0]["article_id"] == "M0001" and d.iloc[0]["duplicate_of"] == "M0002"


def test_cross_language_anchors():
    en = entities("PM Shehbaz Sharif met Putin in Moscow", "English")
    ur = entities("وزیراعظم شہباز شریف نے ماسکو میں پیوٹن سے ملاقات کی", "Urdu")
    assert {"shehbaz_sharif", "putin", "russia"} <= en & ur
    assert numbers("قیمت ۱۱,۵۰۰ روپے اور 468 ملین 2026") == {"11500", "468"}


def test_title_similarity():
    assert title_similarity("Hello, World!", "hello world") == 1.0
    assert title_similarity("abc", "") == 0.0
