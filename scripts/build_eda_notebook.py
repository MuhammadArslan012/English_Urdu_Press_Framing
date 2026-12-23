"""
Builds notebooks/eda_cleaned_data.ipynb: the exploratory data analysis of the cleaned corpus.

The interpretation text lives in scripts/eda_interpretations.md and was written after reading the executed
outputs; every number quoted there is printed by the cell above it. Rebuild + execute:
    python scripts/build_eda_notebook.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/eda_cleaned_data.ipynb
"""

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "eda_cleaned_data.ipynb"
INTERP = {}
cells = []


def md(s):
    cells.append(nbf.v4.new_markdown_cell(s.strip()))


def code(s):
    cells.append(nbf.v4.new_code_cell(s.strip()))


def interp(key):
    md(INTERP.get(key, "_Interpretation pending._"))


_interp_file = ROOT / "scripts" / "eda_interpretations.md"
cur = None
for line in _interp_file.read_text(encoding="utf-8").splitlines():   # sections: "## key" followed by text
    if line.startswith("## "):
        cur = line[3:].strip()
        INTERP[cur] = ""
    elif cur:
        INTERP[cur] += line + "\n"

md("""
# Exploratory data analysis of the cleaned dataset

**Project:** English vs Urdu Press Framing (Group 10) · **Stage:** data (first 20%)

This notebook explores the cleaned corpus of **982 news articles** from two English newspapers (Dawn, The Express
Tribune) and two Urdu newspapers (Daily Jang, Daily Express), Sept–Nov 2026. It only *reads* files produced by
`python -m src.cleaning.run_all`; it changes nothing. Every figure is also saved to `outputs/figures/`.

**Contents**
1. Key findings
2. Dataset overview
3. Data quality: what cleaning changed, missing values
4. Engineered features
5. Univariate analysis: outlets, length, time, topics
6. English vs Urdu: topic shares, bylines, vocabulary
7. Events: proposed events, coverage, reporting lag, same-event comparisons
8. Validation checks: duplicates and translations, headline vs body, event dates
9. Collection and cleaning funnel
10. Summary and implications for the next phase

Colours are fixed throughout: Dawn, The Express Tribune, Jang, Daily Express = blue, orange, green, yellow;
English, Urdu = blue, orange.
""")
md("""
## 1. Key findings

| # | Finding | Section |
|---|---|---|
| 1 | **982 of 1,000 articles kept** (483 English, 499 Urdu); the 18 removed are all duplicates and stay in the file, flagged | 2, 3 |
| 2 | **Jang's stored text was mostly junk** (a news ticker): mean length fell from 1,850.7 to 180.1 words after re-fetching | 3, 5 |
| 3 | **The sample is concentrated in one week:** 92.4% of in-window articles are dated 24–30 Nov | 5 |
| 4 | **Urdu papers give crime and courts about twice the share** of English papers (18.6% vs 9.6%) | 6 |
| 5 | **About a third of English articles are news-agency copy** (AFP, Reuters…); the Urdu papers credit no agency | 6 |
| 6 | **On the same event, English articles are longer** in 14 of 15 balanced events (median ratio 2.39) | 7 |
| 7 | **80 proposed events**, 15 with at least 2 English and 2 Urdu articles; all await human verification | 7 |
| 8 | **The data passed the checks:** 0 real headline–body mismatches in 13 flagged articles, 4 likely translations flagged | 8 |

All findings are descriptive. They describe *coverage*, not yet *framing*.
""")
code(r"""
import json, re
from collections import Counter
from pathlib import Path
import numpy as np, pandas as pd, matplotlib.pyplot as plt, matplotlib as mpl

ROOT = next(p for p in (Path.cwd(), *Path.cwd().parents) if (p / "src" / "cleaning").exists())
import sys; sys.path.insert(0, str(ROOT))  # for `from src.cleaning import config`
FIG = ROOT / "outputs" / "figures"; FIG.mkdir(parents=True, exist_ok=True)
rd = lambda p: pd.read_csv(ROOT / p, encoding="utf-8-sig", dtype=str)

full = rd("data/cleaned/articles_clean_v2.csv")
for c in ["word_count", "char_count"]: full[c] = full[c].astype(int)
clean = full[full.collection_status != "rejected"].copy()
orig = rd("data/main_1000_articles.csv")
rej = rd("data/cleaned/rejected_articles.csv")
events = rd("data/cleaned/proposed_events.csv")
sheet = rd("data/cleaned/event_review_sheet.csv")
trans = rd("data/cleaned/translation_candidates.csv")
refetch = json.loads((ROOT / "outputs/refetch_summary.json").read_text(encoding="utf-8"))
audit = json.loads((ROOT / "outputs/audit_before.json").read_text(encoding="utf-8"))

OUTLETS = ["Dawn", "The Express Tribune", "Jang", "Daily Express"]
OC = dict(zip(OUTLETS, ["#257de0", "#f47230", "#00b894", "#f2a600"]))
LC = {"English": "#257de0", "Urdu": "#f47230"}
mpl.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "axes.edgecolor": "#999999", "axes.titleweight": "bold", "figure.dpi": 110,
                     "font.size": 10, "axes.titlesize": 11, "text.color": "#191919",
                     "axes.labelcolor": "#444444", "xtick.color": "#444444", "ytick.color": "#444444"})
# Urdu glyphs in titles: use a font with Arabic-script support when available
for f in ["Segoe UI", "Tahoma", "Arial"]:
    if any(f == x.name for x in mpl.font_manager.fontManager.ttflist):
        mpl.rcParams["font.family"] = f; break
save = lambda fig, name: fig.savefig(FIG / f"{name}.png", dpi=150, bbox_inches="tight")
print(len(full), "rows;", len(clean), "included;", len(rej), "rejection records")
""")
md("""
## 2. Dataset overview

Size, composition, a sample of rows and basic length statistics.
""")
code(r"""
orig_cols = [c for c in full.columns if c in orig.columns]
new_cols = [c for c in full.columns if c not in orig.columns]
print(f"Original file : {orig.shape[0]} rows x {orig.shape[1]} columns (data/main_1000_articles.csv, never modified)")
print(f"Clean dataset : {full.shape[0]} rows x {full.shape[1]} columns (data/cleaned/articles_clean_v2.csv)")
print(f"  included    : {len(clean)}   rejected (kept in the file, flagged): {len(full) - len(clean)}")
print(f"  columns     : {len(orig_cols)} original + {len(new_cols)} engineered")
display(pd.crosstab(clean.outlet, clean.language, margins=True, margins_name="total").reindex(OUTLETS + ["total"]))
display(clean[["article_id", "outlet", "language", "publication_date", "domain_category", "word_count", "title"]].head(6))
display(clean.groupby("language")[["word_count", "char_count"]].describe().round(1).T)
""")
interp("overview")
md("""
## 3. Data quality

### 3.1 What cleaning changed (before vs after)
""")
code(r"""
orig["w"] = orig.text.str.split().str.len()
rows = []
for o in OUTLETS:
    a, b = orig[orig.outlet == o], clean[clean.outlet == o]
    rows.append({"outlet": o, "rows_before": len(a), "rows_after": len(b),
                 "rejected": int((rej.outlet == o).sum()),
                 "missing_dates_before": int(audit["dates"][o]["missing"]),
                 "unreliable_dates_before": int(audit["dates"][o]["timestamps_with_microseconds"]),
                 "missing_dates_after": int(b.publication_date.isna().sum()),
                 "mean_words_before": round(a.w.mean(), 1), "mean_words_after": round(b.word_count.mean(), 1),
                 "median_words_before": a.w.median(), "median_words_after": b.word_count.median()})
summary = pd.DataFrame(rows).set_index("outlet"); display(summary)
display(rej.groupby(["rejection_stage", "rejection_reason"]).size().rename("n").to_frame())
""")
interp("summary")
md("""
### 3.2 Missing values by outlet and column
""")
code(r"""
cols = ["title", "text_clean", "summary", "publication_date", "event_date", "author", "category",
        "date_source", "possible_translation_of", "proposed_event_id", "domain_category"]
blank = lambda s: s.isna() | (s.astype(str).str.strip() == "")
mv = pd.DataFrame({o: [blank(clean[clean.outlet == o][c]).mean() for c in cols] for o in OUTLETS}, index=cols).T
fig, ax = plt.subplots(figsize=(10, 3))
im = ax.imshow(mv.values, cmap="Blues", vmin=0, vmax=1, aspect="auto")
ax.set_xticks(range(len(cols))); ax.set_xticklabels(cols, rotation=35, ha="right"); ax.set_yticks(range(4)); ax.set_yticklabels(OUTLETS)
ax.grid(False)
for i in range(mv.shape[0]):
    for k in range(mv.shape[1]):
        v = mv.values[i, k]; ax.text(k, i, f"{v:.0%}", ha="center", va="center", fontsize=8, color="white" if v > .6 else "#191919")
fig.colorbar(im, ax=ax, fraction=.02, label="share missing"); ax.set_title("Missing / empty share (included articles)")
save(fig, "01_missing_values"); plt.show(); display(mv.round(3))
""")
interp("missing")
md("""
## 4. Engineered features

The raw file has 15 columns; cleaning added the columns below, created from the text and metadata. They fall into
groups: cleaned text, provenance of the text, length, time, quality flags, relations between articles, topic, and
event roles. Two further features are not columns: the multilingual **e5 embeddings** (768 numbers per article that
represent its meaning in any language) and the **anchors** (specific names and numbers, matched across English and
Urdu through a bilingual name list). Together they make English–Urdu event matching possible.
""")
code(r"""
GROUP = {"text_clean": "1 text", "text_source": "2 provenance", "summary_source": "2 provenance",
         "text_refetched": "2 provenance", "refetch_status": "2 provenance", "words_removed_vs_stored": "2 provenance",
         "cleaning_version": "2 provenance", "word_count": "3 length", "char_count": "3 length", "length_flag": "3 length",
         "date_source": "4 time", "date_raw": "4 time", "publication_date_original": "4 time", "in_window": "4 time",
         "event_date_candidate": "4 time", "event_date_candidate_raw": "4 time", "is_snippet": "5 quality",
         "script_status": "5 quality", "arabic_script_share": "5 quality", "headline_body_cosine": "5 quality",
         "headline_body_rank": "5 quality", "headline_body_flag": "5 quality", "duplicate_of": "6 relations",
         "possible_translation_of": "6 relations", "translation_cosine": "6 relations", "domain_original": "7 topic",
         "domain_category": "7 topic", "domain_source": "7 topic", "sampling_role": "8 events",
         "event_id_original": "8 events", "proposed_event_id": "8 events"}
isblank = lambda s: s.isna() | (s.astype(str).str.strip() == "")
first = lambda s: (s[~isblank(s)].astype(str).iloc[0][:45] if (~isblank(s)).any() else "")
feat = pd.DataFrame([{"group": GROUP.get(c, "9 other"), "feature": c, "filled_%": round(100 * (1 - isblank(clean[c]).mean()), 1),
                      "example": first(clean[c])} for c in new_cols]).sort_values(["group", "feature"]).set_index(["group", "feature"])
display(feat)
vec = ROOT / "embeddings" / "e5" / "included_article_vectors.npy"
if vec.exists():
    v = np.load(vec); print(f"multilingual e5 embeddings: {v.shape[0]} articles x {v.shape[1]} dimensions (not a column; stored in embeddings/e5/)")
else:
    print("multilingual e5 embeddings: 982 articles x 768 dimensions, stored in embeddings/e5/ (not in git; rebuilt by run_all)")
print("example anchors (shared names/numbers) of one proposed event:", sheet.key_evidence.dropna().iloc[0][:110])
""")
interp("features")
md("""
## 5. Univariate analysis

### 5.1 Articles per outlet and language
""")
code(r"""
ct = clean.groupby(["outlet", "language"]).size().reindex(OUTLETS, level=0)
fig, ax = plt.subplots(figsize=(7, 3.2))
vals = [clean[clean.outlet == o].shape[0] for o in OUTLETS]
bars = ax.barh(OUTLETS[::-1], vals[::-1], color=[OC[o] for o in OUTLETS[::-1]], height=0.6, edgecolor="white", linewidth=2)
for b, v, o in zip(bars, vals[::-1], OUTLETS[::-1]):
    ax.text(v + 3, b.get_y() + b.get_height() / 2, f"{v}  ({clean[clean.outlet == o].language.iloc[0]})", va="center", fontsize=9)
ax.set_xlim(0, max(vals) * 1.25); ax.set_xlabel("articles"); ax.set_title("Included articles per outlet")
ax.grid(axis="y", visible=False); save(fig, "02_articles_per_outlet"); plt.show()
print(ct.to_string()); print(clean.language.value_counts().to_string())
""")
interp("outlets")
md("""
### 5.2 Article length per outlet, before vs after cleaning (log scale)
""")
code(r"""
fig, ax = plt.subplots(figsize=(9, 4))
data, pos, cols = [], [], []
for k, o in enumerate(OUTLETS):
    data += [orig[orig.outlet == o].w.clip(lower=1), clean[clean.outlet == o].word_count.clip(lower=1)]
    pos += [k * 3, k * 3 + 1]; cols += ["#bdbdbd", OC[o]]
bp = ax.boxplot(data, positions=pos, widths=0.75, patch_artist=True, showfliers=True,
                medianprops=dict(color="#191919", linewidth=1.5), flierprops=dict(markersize=3, alpha=.5))
for p, c in zip(bp["boxes"], cols): p.set_facecolor(c); p.set_edgecolor("#666666")
ax.set_yscale("log"); ax.set_xticks([k * 3 + .5 for k in range(4)]); ax.set_xticklabels(OUTLETS)
ax.set_ylabel("words per article (log)"); ax.set_title("Body length: stored text (grey) vs text_clean (colour)")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(facecolor="#bdbdbd", label="before (stored text)"), Patch(facecolor="#666666", label="after (text_clean, outlet colour)")],
          loc="upper right", frameon=False)
save(fig, "03_length_before_after"); plt.show()
display(pd.DataFrame({o: {"median_before": orig[orig.outlet == o].w.median(), "median_after": clean[clean.outlet == o].word_count.median()} for o in OUTLETS}).T)
print("length_flag:", clean.groupby("outlet").length_flag.value_counts().unstack(fill_value=0).to_dict("index"))
j, e = clean[clean.outlet == "Jang"].word_count, clean[clean.outlet == "Daily Express"].word_count
print(f"Jang vs Daily Express mean words: before {orig[orig.outlet=='Jang'].w.mean():.0f} vs {orig[orig.outlet=='Daily Express'].w.mean():.0f}; after {j.mean():.0f} vs {e.mean():.0f}")
""")
interp("length")
md("""
### 5.3 Publication timeline (Sept–Nov 2026)
""")
code(r"""
c2 = clean.dropna(subset=["publication_date"]).copy(); c2["d"] = pd.to_datetime(c2.publication_date)
win = c2[(c2.d >= "2026-09-01") & (c2.d <= "2026-11-30")]
daily = win.groupby(["d", "outlet"]).size().unstack(fill_value=0).reindex(columns=OUTLETS, fill_value=0)
daily = daily.reindex(pd.date_range("2026-09-01", "2026-11-30"), fill_value=0)
fig, ax = plt.subplots(figsize=(10, 3.8))
for o in OUTLETS: ax.plot(daily.index, daily[o], color=OC[o], lw=2, label=o)
ax.set_ylabel("articles per day"); ax.set_title("Publication timeline of included articles (study window)")
ax.legend(frameon=False, ncol=4, loc="upper left"); save(fig, "04_daily_timeline"); plt.show()
print("in_window:", clean.in_window.value_counts().to_dict())
print("by month:", win.groupby([win.d.dt.strftime('%Y-%m'), 'outlet']).size().unstack(fill_value=0).to_dict('index'))
print("last 7 days share:", round((win.d >= "2026-11-24").mean(), 3))
""")
interp("timeline")
md("""
### 5.4 Topic (domain category) by language
""")
code(r"""
dom = pd.crosstab(clean.domain_category, clean.language)
dom = dom.loc[dom.sum(axis=1).sort_values().index]
fig, ax = plt.subplots(figsize=(8, 4.5)); y = np.arange(len(dom)); h = 0.38
ax.barh(y + h / 2, dom["English"], h, color=LC["English"], label="English", edgecolor="white", linewidth=1)
ax.barh(y - h / 2, dom["Urdu"], h, color=LC["Urdu"], label="Urdu", edgecolor="white", linewidth=1)
ax.set_yticks(y); ax.set_yticklabels(dom.index); ax.grid(axis="y", visible=False)
ax.set_xlabel("articles"); ax.set_title("Domain category (fixed taxonomy) by language"); ax.legend(frameon=False, loc="lower right")
save(fig, "05_domain_by_language"); plt.show(); display(dom.iloc[::-1])
print(clean.domain_source.value_counts().to_dict())
""")
interp("domain")
md("""
## 6. English vs Urdu

### 6.1 Topic shares (%) per language
""")
code(r"""
known = clean[clean.domain_category != "Unassigned"]
share = (pd.crosstab(known.domain_category, known.language, normalize="columns") * 100).round(1)
share = share.loc[share.mean(axis=1).sort_values().index]
fig, ax = plt.subplots(figsize=(8, 4.5)); y = np.arange(len(share)); h = 0.38
ax.barh(y + h / 2, share["English"], h, color=LC["English"], label="English", edgecolor="white", linewidth=1)
ax.barh(y - h / 2, share["Urdu"], h, color=LC["Urdu"], label="Urdu", edgecolor="white", linewidth=1)
ax.set_yticks(y); ax.set_yticklabels(share.index); ax.grid(axis="y", visible=False)
ax.set_xlabel("% of the language's articles with an assigned domain"); ax.legend(frameon=False, loc="lower right")
ax.set_title("Domain mix as a share of each language (Unassigned excluded)")
save(fig, "06_domain_share_by_language"); plt.show()
share["Urdu_minus_English_pp"] = (share.Urdu - share.English).round(1); display(share.iloc[::-1])
print("Unassigned excluded:", clean.domain_category.eq("Unassigned").groupby(clean.language).sum().to_dict())
""")
interp("domain_share")
md("""
### 6.2 Who wrote it: news agency, desk, or named reporter
""")
code(r"""
WIRE = re.compile(r"\b(afp|reuters|ap|app|agencies|agency|anadolu|xinhua|bloomberg|associated press|irna|nni|inp|online)\b", re.I)
DESK = re.compile(r"(desk|correspondent|staff reporter|our staff|dawn report|dawn sport|from the newspaper|newspaper|"
                  r"ڈیسک|اسٹاف رپورٹر|بزنس رپورٹر|نمائندہ|مانیٹرنگ)", re.I)
OPIN = re.compile(r"\beditorial\b|اداریہ", re.I)
def source_type(a):
    if not isinstance(a, str) or not a.strip(): return "no byline"
    a = a.replace("​", "").strip()
    if OPIN.search(a): return "editorial"
    if WIRE.search(a): return "news agency"
    if DESK.search(a): return "desk / staff (unnamed)"
    return "named reporter"
clean["source_type"] = clean.author.map(source_type)
ORDER = ["news agency", "desk / staff (unnamed)", "named reporter", "editorial", "no byline"]
st = pd.crosstab(clean.outlet, clean.source_type, normalize="index").reindex(index=OUTLETS, columns=ORDER, fill_value=0) * 100
SC = dict(zip(ORDER, ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#bdbdbd"]))
fig, ax = plt.subplots(figsize=(9, 3.4)); left = np.zeros(len(st))
for c in ORDER:
    ax.barh(st.index[::-1], st[c].values[::-1], left=left[::-1], color=SC[c], label=c, edgecolor="white", linewidth=2)
    left = left + st[c].values
ax.set_xlim(0, 100); ax.set_xlabel("% of the outlet's articles"); ax.grid(axis="y", visible=False)
ax.legend(frameon=False, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.22), fontsize=8)
ax.set_title("Byline type per outlet"); save(fig, "07_byline_type"); plt.show()
display(pd.crosstab(clean.outlet, clean.source_type).reindex(index=OUTLETS, columns=ORDER, fill_value=0))
""")
interp("bylines")
md("""
### 6.3 Most widespread content words per outlet
""")
code(r"""
EN_STOP = set('''a an the and or but of to in on at for from by with as is are was were be been being it its this that these those
he she they we you i his her their our your him them us not no yes said says say will would can could should may might has have had do does
did than then there here also after before over under about into out up down more most other some such only own same so too very just
mr ms per cent percent one two three new year years day days week last first us its it's which who whom whose what when where why how all any
both each few while during against between through including according added told get got make made since until because if however further
pakistan pakistani time around earlier another second without four five six seven eight nine ten monday tuesday
wednesday thursday friday saturday sunday january february march april may june july august september october november
december today yesterday tomorrow'''.split())
UR_STOP = set('''کے کی کا کو میں سے نے اور پر ہے ہیں تھا تھے تھی گیا گئی گئے کہ یہ وہ بھی کر کیا کیے کرنے کہا ہو ہوں ہوا ہوئے ہوئی جو
ایک اس ان لیے لئے تک ساتھ بعد جس جن رہے رہا رہی دیا دی دیے والے والی والا نہیں کوئی کچھ اپنے اپنی اپنا ہی تو اب جب پھر سب
کسی جا جاتا جاتی جائے گا گی گے ہوگا ہوگی کرتے کرتی چاہیے بتایا مطابق کہنا کہنے پاکستان کیلئے کیا۔ ہے۔ ہیں۔ گیا۔ تھا۔ دیا۔
بھر طرف دوران حوالے انہوں انہیں جبکہ جانب ہونے ہوتا ہوتی ہوتے تاہم طور غیر مزید آئی آیا آئے بھی وہاں یہاں
والوں ایسے ایسا لیکن بلکہ کیونکہ'''.split())
# Arabic-script letters only (U+0621-U+064A, U+066E-U+06D3, U+06D5): the Urdu comma (U+060C), semicolon,
# question mark and full stop (U+06D4) are NOT word characters, so "ہے،" is read as "ہے".
tok = lambda t, lang: [w for w in re.findall(r"[A-Za-z]+(?:'[a-z]+)?|[ء-يٮ-ۓە]+", (t or "").lower()) if len(w) > 2 and not w.isdigit()
                       and w not in (EN_STOP if lang == "English" else UR_STOP)]
fig, axes = plt.subplots(1, 4, figsize=(14, 4.2))
for ax, o in zip(axes, OUTLETS):
    g = clean[clean.outlet == o]; lang = g.language.iloc[0]
    df_ = Counter(w for t in g.text_clean for w in set(tok(t, lang)))   # document frequency
    top = pd.Series(df_).sort_index().sort_values(ascending=False, kind="stable").head(15)[::-1]  # ties by word
    ax.barh(top.index, top.values / len(g), color=OC[o], edgecolor="white", linewidth=1); ax.grid(axis="y", visible=False)
    ax.set_title(o, fontsize=10); ax.set_xlabel("share of articles")
fig.suptitle("Most widespread content words per outlet (document frequency, stopwords removed)", fontweight="bold")
fig.tight_layout(); save(fig, "08_top_keywords"); plt.show()
""")
interp("keywords")
md("""
## 7. Events

The 28 original keyword clusters turned out to be topics, so the pipeline built **proposed events** (meaning
similarity + shared names/numbers + dates within 2 days). They are proposals only; the team's review decides which
become verified events.

### 7.1 Size of the proposed events
""")
code(r"""
for c in ["n_articles", "english", "urdu", "date_span_days"]: events[c] = pd.to_numeric(events[c])
fig, ax = plt.subplots(figsize=(7, 3))
cnt = events.n_articles.value_counts().sort_index()
ax.bar(cnt.index.astype(str), cnt.values, color="#257de0", width=.7, edgecolor="white", linewidth=2)
ax.set_xlabel("articles in proposed event"); ax.set_ylabel("proposed events"); ax.grid(axis="x", visible=False)
ax.set_title("Size distribution of proposed events"); save(fig, "09_event_sizes"); plt.show()
print(len(events), "proposed events;", int(events.cross_lingual.eq("True").sum()), "cross-lingual;",
      int(events.meets_balance_rule.eq("True").sum()), "meet >=2 EN and >=2 UR")
print("original keyword clusters: 28; mean size of proposed events:", round(events.n_articles.mean(), 2))
cr = rd("outputs/event_cluster_review.csv"); cr["date_span_days"] = pd.to_numeric(cr.date_span_days)
print("original clusters flagged topic-like:", int(cr.topic_like.eq("True").sum()), "of", len(cr),
      "| longest original cluster date span (days):", int(cr.date_span_days.max()))
""")
interp("events_size")
md("""
### 7.2 English vs Urdu articles per proposed event
""")
code(r"""
e = events.sort_values(["n_articles", "proposed_event_id"]).tail(30)
fig, ax = plt.subplots(figsize=(9, 8))
ax.barh(e.proposed_event_id, e.english, color=LC["English"], label="English", edgecolor="white", linewidth=2)
ax.barh(e.proposed_event_id, e.urdu, left=e.english, color=LC["Urdu"], label="Urdu", edgecolor="white", linewidth=2)
ax.axvline(0, color="#999999"); ax.grid(axis="y", visible=False); ax.legend(frameon=False, loc="lower right")
ax.set_xlabel("articles"); ax.set_title("English vs Urdu articles per proposed event (30 largest)")
save(fig, "10_event_language_balance"); plt.show()
display(events[["proposed_event_id", "n_articles", "english", "urdu", "meets_balance_rule", "proposed_event_description"]].head(15))
""")
interp("events_lang")
md("""
### 7.3 Which outlets cover each event
""")
code(r"""
ev_out = sheet[sheet.proposed_status != "different_events"].groupby("proposed_event_id").outlet.apply(set)
m = pd.DataFrame([{o: int(o in s) for o in OUTLETS} for s in ev_out], index=ev_out.index)
m = m.loc[m.sum(axis=1).sort_values(ascending=False).index]
fig, ax = plt.subplots(figsize=(10, 2.8))
ax.imshow(m.T.values, cmap=mpl.colors.ListedColormap(["#f2f2f2", "#257de0"]), aspect="auto"); ax.grid(False)
ax.set_yticks(range(4)); ax.set_yticklabels(OUTLETS); ax.set_xticks(range(len(m))); ax.set_xticklabels(m.index, rotation=90, fontsize=6)
ax.set_title("Outlets covering each proposed event (blue = at least one article)")
save(fig, "11_event_outlet_coverage"); plt.show()
print("events by number of outlets:", m.sum(axis=1).value_counts().sort_index().to_dict())
print("all four outlets:", int((m.sum(axis=1) == 4).sum()))
""")
interp("events_outlets")
md("""
### 7.4 Reporting lag between the first English and the first Urdu article
""")
code(r"""
s = sheet[sheet.proposed_status != "different_events"].copy(); s["d"] = pd.to_datetime(s.publication_date)
lag = []
for pe, g in s.groupby("proposed_event_id"):
    en, ur = g[g.language == "English"].d.min(), g[g.language == "Urdu"].d.min()
    if pd.notna(en) and pd.notna(ur):
        first_en = g[(g.language == "English") & (g.d == en)].outlet.iloc[0]
        lag.append({"proposed_event_id": pe, "lag_days_urdu_minus_english": (ur - en).days, "first_english_outlet": first_en})
lag = pd.DataFrame(lag)
fig, ax = plt.subplots(figsize=(7, 3))
vc = lag.lag_days_urdu_minus_english.value_counts().sort_index()
ax.bar(vc.index.astype(str), vc.values, color="#00b894", width=.7, edgecolor="white", linewidth=2)
ax.set_xlabel("first Urdu date − first English date (days; negative = Urdu first)"); ax.set_ylabel("events")
ax.grid(axis="x", visible=False); ax.set_title("Cross-lingual reporting lag (date resolution: 1 day)")
save(fig, "12_crosslingual_lag"); plt.show(); print(vc.to_dict(), "| n events:", len(lag))
dawn = clean[clean.outlet == "Dawn"]
print("Dawn publication dates:", dawn.publication_date.min(), "to", dawn.publication_date.max())
print("first English outlet when Urdu is first:", lag[lag.lag_days_urdu_minus_english < 0].first_english_outlet.value_counts().to_dict())
""")
interp("lag")
md("""
### 7.5 The same event in both languages: article length
""")
code(r"""
bal = events[events.meets_balance_rule == "True"].copy()
mem = sheet[(sheet.proposed_status != "different_events") & sheet.proposed_event_id.isin(bal.proposed_event_id)]
mem = mem.merge(clean[["article_id", "word_count"]], on="article_id")
per = mem.groupby(["proposed_event_id", "language"]).word_count.median().unstack()
per = per.dropna().sort_values("English")
labels = {r.proposed_event_id: r.proposed_event_description.split(" | ")[0][:55] for r in bal.itertuples()}
fig, ax = plt.subplots(figsize=(9, 0.42 * len(per) + 1.2))
yy = np.arange(len(per))
ax.hlines(yy, per.min(axis=1), per.max(axis=1), color="#cccccc", lw=2)
ax.plot(per.English, yy, "o", color=LC["English"], ms=8, label="English (median words)")
ax.plot(per.Urdu, yy, "o", color=LC["Urdu"], ms=8, label="Urdu (median words)")
ax.set_yticks(yy); ax.set_yticklabels([f"{i}  {labels[i]}" for i in per.index], fontsize=8)
ax.set_xlabel("median words per article"); ax.grid(axis="y", visible=False); ax.legend(frameon=False, loc="lower right")
ax.set_title("Balanced proposed events: English vs Urdu article length"); save(fig, "13_same_event_length"); plt.show()
per["ratio_EN_to_UR"] = (per.English / per.Urdu).round(2); display(per)
print("events where English articles are longer:", int((per.English > per.Urdu).sum()), "of", len(per),
      "| median EN/UR ratio:", per.ratio_EN_to_UR.median())
""")
interp("same_event_length")
md("""
### 7.6 The same events, two outlets of one language: distinctive words
""")
code(r"""
# Distinctive words with a log-odds ratio and an informative Dirichlet prior (Monroe, Colaresi & Quinn 2008,
# "Fightin' Words"): z-scores; positive = more typical of the first outlet. Only articles in balanced events,
# so both outlets describe the same occurrences.
def log_odds(c1, c2, prior):
    a0, n1, n2 = sum(prior.values()), sum(c1.values()), sum(c2.values()); out = {}
    for w in set(c1) | set(c2):
        a = prior.get(w, 0.01); y1, y2 = c1.get(w, 0), c2.get(w, 0)
        d = np.log((y1 + a) / (n1 + a0 - y1 - a)) - np.log((y2 + a) / (n2 + a0 - y2 - a))
        out[w] = d / np.sqrt(1 / (y1 + a) + 1 / (y2 + a))
    return pd.Series(out)
ids = set(mem.article_id)
pairs = [("Dawn", "The Express Tribune", "English"), ("Jang", "Daily Express", "Urdu")]
fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
for ax, (o1, o2, lang) in zip(axes, pairs):
    g = clean[clean.article_id.isin(ids)]
    lang_all = clean[clean.language == lang]
    prior = Counter(w for t in lang_all.text_clean for w in tok(t, lang))
    c1 = Counter(w for t in g[g.outlet == o1].text_clean for w in tok(t, lang))
    c2 = Counter(w for t in g[g.outlet == o2].text_clean for w in tok(t, lang))
    z = log_odds(c1, c2, prior).sort_index().sort_values(kind="stable")
    top = pd.concat([z.head(10), z.tail(10)])
    ax.barh(top.index, top.values, color=[OC[o2] if v < 0 else OC[o1] for v in top.values], edgecolor="white")
    ax.axvline(0, color="#999999"); ax.grid(axis="y", visible=False)
    ax.set_title(f"{o1} (right)  vs  {o2} (left)", fontsize=10); ax.set_xlabel("log-odds z-score")
    print(f"{o1}: {g[g.outlet == o1].shape[0]} articles, {o2}: {g[g.outlet == o2].shape[0]} articles")
fig.suptitle("Words each outlet uses more when covering the same balanced events", fontweight="bold")
fig.tight_layout(); save(fig, "14_distinctive_words_same_events"); plt.show()
""")
interp("distinctive_words")
md("""
## 8. Validation checks

### 8.1 Duplicates and possible translations (Tribune ↔ Daily Express)
""")
code(r"""
dups = rej[rej.rejection_stage == "deduplication"].copy()
dups["cross_outlet"] = dups.details.str.contains("same_outlet=False")
print(dups.groupby(["language", "rejection_reason", "cross_outlet"]).size().to_string())
trans["cosine"] = trans.cosine.astype(float); top1 = trans.groupby("tribune_id").cosine.max()
fig, ax = plt.subplots(figsize=(7, 3))
ax.hist(top1, bins=30, color="#257de0", edgecolor="white", linewidth=1)
flag = trans[trans.flagged == "True"]
from src.cleaning import config as CFG
ax.axvline(CFG.TRANSLATION_MIN_COSINE, color="#191919", ls="--", lw=1.5, label=f"cosine threshold {CFG.TRANSLATION_MIN_COSINE}")
ax.set_xlabel("best e5 cosine of each Tribune article to any Daily Express article"); ax.set_ylabel("Tribune articles")
ax.legend(frameon=False); ax.grid(axis="x", visible=False); ax.set_title("Tribune → Daily Express similarity")
save(fig, "15_translation_similarity"); plt.show()
print("flagged possible-translation pairs:", len(flag))
print("best Express match per Tribune article, quantiles:", top1.quantile([.5, .9, .95, .99]).round(3).to_dict(),
      "| Tribune articles with best match >= threshold:", int((top1 >= CFG.TRANSLATION_MIN_COSINE).sum()), "of", len(top1))
display(flag[["tribune_id", "express_id", "cosine", "day_gap", "shared_numbers", "tribune_title", "express_title"]].head(12))
""")
interp("dups")
md("""
### 8.2 Does each headline match its own body?
""")
code(r"""
from src.cleaning import config as CFG
hb = clean.dropna(subset=["headline_body_cosine"]).copy()
hb["headline_body_cosine"] = hb.headline_body_cosine.astype(float); hb["headline_body_rank"] = hb.headline_body_rank.astype(float).astype(int)
stats = json.loads((ROOT / "outputs/cleaning_stats.json").read_text(encoding="utf-8"))["headline_body_check"]
fig, axes = plt.subplots(1, 2, figsize=(12, 3.4), sharey=False)
for ax, lang in zip(axes, ["English", "Urdu"]):
    g = hb[hb.language == lang]
    ax.hist(g.headline_body_cosine, bins=30, color=LC[lang], edgecolor="white", linewidth=1)
    ax.axvline(stats[lang]["mismatched_cosine_p99"], color="#191919", ls="--", lw=1.5,
               label=f"99th pct of mismatched pairs ({stats[lang]['mismatched_cosine_p99']:.3f})")
    ax.set_title(f"{lang}: headline vs its own body"); ax.set_xlabel("e5 cosine"); ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="x", visible=False)
save(fig, "16_headline_body_check"); plt.show()
display(pd.DataFrame(stats).T)
flag = hb[hb.headline_body_flag == "True"]
print("flagged for human check:", len(flag))
display(flag[["article_id", "outlet", "title", "headline_body_cosine", "headline_body_rank"]])
""")
interp("headline_body")
md("""
### 8.3 Event dates stated in the text (unverified candidates)
""")
code(r"""
ed = clean.dropna(subset=["event_date_candidate"]).copy()
ed["lag"] = (pd.to_datetime(ed.publication_date) - pd.to_datetime(ed.event_date_candidate)).dt.days
fig, ax = plt.subplots(figsize=(7, 3))
vc = ed.lag.value_counts().sort_index()
ax.bar(vc.index.astype(str), vc.values, color="#00b894", width=.7, edgecolor="white", linewidth=2)
ax.set_xlabel("publication date − candidate event date (days)"); ax.set_ylabel("articles"); ax.grid(axis="x", visible=False)
ax.set_title("Articles whose lead states an explicit date (event-date candidates)"); save(fig, "17_event_date_lag"); plt.show()
print("found:", len(ed), "of", len(clean), "| by outlet:", ed.groupby("outlet").size().reindex(OUTLETS, fill_value=0).to_dict())
display(ed[["article_id", "outlet", "event_date_candidate_raw", "event_date_candidate", "publication_date"]].head(10))
""")
interp("event_dates")
md("""
## 9. Collection and cleaning funnel
""")
code(r"""
po = {r["outlet"]: r for r in refetch["per_outlet"]}
st = [("candidates (stored corpus)", len(orig)),
      ("re-fetched pages", sum(r["attempted"] for r in refetch["per_outlet"])),
      ("bodies replaced by re-fetched text", int((full.text_source == "refetched").sum())),
      ("rejected", len(rej)), ("final clean set", len(clean))]
fig, ax = plt.subplots(figsize=(8, 3.2))
lab = [s[0] for s in st][::-1]; val = [s[1] for s in st][::-1]
b = ax.barh(lab, val, color="#257de0", height=.6, edgecolor="white", linewidth=2)
for bb, v in zip(b, val): ax.text(v + 8, bb.get_y() + bb.get_height() / 2, str(v), va="center")
ax.set_xlim(0, max(val) * 1.15); ax.grid(axis="y", visible=False); ax.set_xlabel("articles")
ax.set_title("Collection and cleaning funnel"); save(fig, "18_funnel"); plt.show()
display(rej.groupby(["outlet", "rejection_reason"]).size().unstack(fill_value=0))
display(pd.DataFrame(refetch["per_outlet"]).set_index("outlet"))
""")
interp("funnel")
md("""
## 10. Summary and implications for the next phase

**The data is fit for the comparison.** Collection errors were found and repaired (Jang dates and text), the suspected
Express truncation was tested and rejected, duplicates and translations are flagged, and every headline matches its
body. Nothing in the original files was changed and no row was silently dropped.

**What the analysis means for the next steps:**

| Observation | Consequence |
|---|---|
| English articles are about 2.4× longer on the same events | frame and quote measures must be normalised for length |
| A third of English articles are agency copy; Urdu papers credit none | control for source type when comparing English and Urdu framing |
| 92.4% of articles fall in one week | event comparisons use late-November stories; claims about change over time (the stretch goal) are weak |
| Language balance, not topic overlap, limits the events | only events with ≥ 2 English and ≥ 2 Urdu articles enter the comparison |
| Urdu covers more crime, English more sport | report coverage differences separately from framing differences |

**Next phase:** the team verifies the proposed events (inter-annotator agreement), the multilingual event clustering
is scored against the verified events, and frames are annotated with the written codebook
(`outputs/frame_annotation_guidelines.md`).
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                               "language_info": {"name": "python"}})
NOTEBOOK.parent.mkdir(exist_ok=True)
nbf.write(nb, NOTEBOOK)
print("wrote", NOTEBOOK)
