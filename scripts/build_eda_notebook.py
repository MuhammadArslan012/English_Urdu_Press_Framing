"""
Builds notebooks/02_eda_cleaned.ipynb (code + interpretation cells).

The interpretation text lives in INTERP below and was written after reading the
executed outputs; every number quoted there is printed by the cell above it.
Rebuild + execute:
    python scripts/build_eda_notebook.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/02_eda_cleaned.ipynb
"""

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
INTERP = {}  # filled below
cells = []


def md(s):
    cells.append(nbf.v4.new_markdown_cell(s.strip()))


def code(s):
    cells.append(nbf.v4.new_code_cell(s.strip()))


def interp(key):
    md(INTERP.get(key, "_Interpretation pending._"))


# ─────────────────────────────────────────────────────────────────────────────
INTERP.update({
    "summary": "",
    "outlets": "",
    "length": "",
    "timeline": "",
    "missing": "",
    "domain": "",
    "events_size": "",
    "events_lang": "",
    "events_outlets": "",
    "lag": "",
    "dups": "",
    "keywords": "",
    "funnel": "",
})
_interp_file = ROOT / "scripts" / "eda_interpretations.md"
if _interp_file.exists():
    # sections: "## key" followed by text
    cur = None
    for line in _interp_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            INTERP[cur] = ""
        elif cur:
            INTERP[cur] += line + "\n"

md("""
# 02 · EDA on the cleaned corpus (`articles_clean_v2`)

Data stage of *English vs Urdu Press Framing*. This notebook only reads files produced by
`python -m src.cleaning.run_all`; it changes nothing. Figures are saved to `outputs/figures/`.

Colour key (fixed across all figures): outlets Dawn, The Express Tribune, Jang, Daily Express =
blue, orange, aqua, yellow; languages English, Urdu = blue, orange.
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

md("## 1. Before / after cleaning")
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

md("## 2. Articles per outlet and language (after cleaning)")
code(r"""
ct = clean.groupby(["outlet", "language"]).size().reindex(OUTLETS, level=0)
fig, ax = plt.subplots(figsize=(7, 3.2))
vals = [clean[clean.outlet == o].shape[0] for o in OUTLETS]
bars = ax.barh(OUTLETS[::-1], vals[::-1], color=[OC[o] for o in OUTLETS[::-1]], height=0.6, edgecolor="white", linewidth=2)
for b, v, o in zip(bars, vals[::-1], OUTLETS[::-1]):
    ax.text(v + 3, b.get_y() + b.get_height() / 2, f"{v}  ({clean[clean.outlet == o].language.iloc[0]})", va="center", fontsize=9)
ax.set_xlim(0, max(vals) * 1.25); ax.set_xlabel("articles"); ax.set_title("Included articles per outlet")
ax.grid(axis="y", visible=False); save(fig, "01_articles_per_outlet"); plt.show()
print(ct.to_string()); print(clean.language.value_counts().to_string())
""")
interp("outlets")

md("## 3. Length distributions per outlet, before vs after (log scale)")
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
save(fig, "02_length_before_after"); plt.show()
display(pd.DataFrame({o: {"median_before": orig[orig.outlet == o].w.median(), "median_after": clean[clean.outlet == o].word_count.median()} for o in OUTLETS}).T)
print("length_flag:", clean.groupby("outlet").length_flag.value_counts().unstack(fill_value=0).to_dict("index"))
j, e = clean[clean.outlet == "Jang"].word_count, clean[clean.outlet == "Daily Express"].word_count
print(f"Jang vs Daily Express mean words: before {orig[orig.outlet=='Jang'].w.mean():.0f} vs {orig[orig.outlet=='Daily Express'].w.mean():.0f}; after {j.mean():.0f} vs {e.mean():.0f}")
""")
interp("length")

md("## 4. Daily article counts per outlet (Sept–Nov 2026)")
code(r"""
c2 = clean.dropna(subset=["publication_date"]).copy(); c2["d"] = pd.to_datetime(c2.publication_date)
win = c2[(c2.d >= "2026-09-01") & (c2.d <= "2026-11-30")]
daily = win.groupby(["d", "outlet"]).size().unstack(fill_value=0).reindex(columns=OUTLETS, fill_value=0)
daily = daily.reindex(pd.date_range("2026-09-01", "2026-11-30"), fill_value=0)
fig, ax = plt.subplots(figsize=(10, 3.8))
for o in OUTLETS: ax.plot(daily.index, daily[o], color=OC[o], lw=2, label=o)
ax.set_ylabel("articles per day"); ax.set_title("Publication timeline of included articles (study window)")
ax.legend(frameon=False, ncol=4, loc="upper left"); save(fig, "03_daily_timeline"); plt.show()
print("in_window:", clean.in_window.value_counts().to_dict())
print("by month:", win.groupby([win.d.dt.strftime('%Y-%m'), 'outlet']).size().unstack(fill_value=0).to_dict('index'))
print("last 7 days share:", round((win.d >= "2026-11-24").mean(), 3))
""")
interp("timeline")

md("## 5. Missing values by outlet and column")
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
save(fig, "04_missing_heatmap"); plt.show(); display(mv.round(3))
""")
interp("missing")

md("## 6. Domain category by language")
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

md("## 7. Proposed events (pending human verification)")
code(r"""
for c in ["n_articles", "english", "urdu", "date_span_days"]: events[c] = pd.to_numeric(events[c])
fig, ax = plt.subplots(figsize=(7, 3))
cnt = events.n_articles.value_counts().sort_index()
ax.bar(cnt.index.astype(str), cnt.values, color="#257de0", width=.7, edgecolor="white", linewidth=2)
ax.set_xlabel("articles in proposed event"); ax.set_ylabel("proposed events"); ax.grid(axis="x", visible=False)
ax.set_title("Size distribution of proposed events"); save(fig, "06_event_sizes"); plt.show()
print(len(events), "proposed events;", int(events.cross_lingual.eq("True").sum()), "cross-lingual;",
      int(events.meets_balance_rule.eq("True").sum()), "meet >=2 EN and >=2 UR")
print("original keyword clusters: 28; mean size of proposed events:", round(events.n_articles.mean(), 2))
cr = rd("outputs/event_cluster_review.csv"); cr["date_span_days"] = pd.to_numeric(cr.date_span_days)
print("original clusters flagged topic-like:", int(cr.topic_like.eq("True").sum()), "of", len(cr),
      "| longest original cluster date span (days):", int(cr.date_span_days.max()))
""")
interp("events_size")

code(r"""
e = events.sort_values(["n_articles", "proposed_event_id"]).tail(30)
fig, ax = plt.subplots(figsize=(9, 8))
ax.barh(e.proposed_event_id, e.english, color=LC["English"], label="English", edgecolor="white", linewidth=2)
ax.barh(e.proposed_event_id, e.urdu, left=e.english, color=LC["Urdu"], label="Urdu", edgecolor="white", linewidth=2)
ax.axvline(0, color="#999999"); ax.grid(axis="y", visible=False); ax.legend(frameon=False, loc="lower right")
ax.set_xlabel("articles"); ax.set_title("English vs Urdu articles per proposed event (30 largest)")
save(fig, "07_event_language_balance"); plt.show()
display(events[["proposed_event_id", "n_articles", "english", "urdu", "meets_balance_rule", "proposed_event_description"]].head(15))
""")
interp("events_lang")

code(r"""
ev_out = sheet[sheet.proposed_status != "different_events"].groupby("proposed_event_id").outlet.apply(set)
m = pd.DataFrame([{o: int(o in s) for o in OUTLETS} for s in ev_out], index=ev_out.index)
m = m.loc[m.sum(axis=1).sort_values(ascending=False).index]
fig, ax = plt.subplots(figsize=(10, 2.8))
ax.imshow(m.T.values, cmap=mpl.colors.ListedColormap(["#f2f2f2", "#257de0"]), aspect="auto"); ax.grid(False)
ax.set_yticks(range(4)); ax.set_yticklabels(OUTLETS); ax.set_xticks(range(len(m))); ax.set_xticklabels(m.index, rotation=90, fontsize=6)
ax.set_title("Outlets covering each proposed event (blue = at least one article)")
save(fig, "08_event_outlet_coverage"); plt.show()
print("events by number of outlets:", m.sum(axis=1).value_counts().sort_index().to_dict())
print("all four outlets:", int((m.sum(axis=1) == 4).sum()))
""")
interp("events_outlets")

md("## 8. Time lag between first English and first Urdu article per proposed event")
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
save(fig, "09_crosslingual_lag"); plt.show(); print(vc.to_dict(), "| n events:", len(lag))
dawn = clean[clean.outlet == "Dawn"]
print("Dawn publication dates:", dawn.publication_date.min(), "to", dawn.publication_date.max())
print("first English outlet when Urdu is first:", lag[lag.lag_days_urdu_minus_english < 0].first_english_outlet.value_counts().to_dict())
""")
interp("lag")

md("## 9. Near-duplicates and possible translations (Tribune ↔ Daily Express)")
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
save(fig, "10_translation_similarity"); plt.show()
print("flagged possible-translation pairs:", len(flag))
print("best Express match per Tribune article, quantiles:", top1.quantile([.5, .9, .95, .99]).round(3).to_dict(),
      "| Tribune articles with best match >= threshold:", int((top1 >= CFG.TRANSLATION_MIN_COSINE).sum()), "of", len(top1))
display(flag[["tribune_id", "express_id", "cosine", "day_gap", "shared_numbers", "tribune_title", "express_title"]].head(12))
""")
interp("dups")

md("## 10. Top keywords per outlet")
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
fig.tight_layout(); save(fig, "11_top_keywords"); plt.show()
""")
interp("keywords")

md("## 11. Collection funnel")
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
ax.set_title("Collection and cleaning funnel"); save(fig, "12_funnel"); plt.show()
display(rej.groupby(["outlet", "rejection_reason"]).size().unstack(fill_value=0))
display(pd.DataFrame(refetch["per_outlet"]).set_index("outlet"))
""")
interp("funnel")

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                               "language_info": {"name": "python"}})
out = ROOT / "notebooks" / "02_eda_cleaned.ipynb"
out.parent.mkdir(exist_ok=True)
nbf.write(nb, out)
print("wrote", out)
