"""
Outlet-specific boilerplate removal.

Every rule was derived from inspecting the stored corpus (see
outputs/audit_before.md and outputs/cleaning_examples.md). Each function
returns (clean_text, hits) where `hits` is a Counter of rule names, so the
cleaning report can say how often each rule fired.

Paragraphs are separated by a blank line ("\n\n") throughout.
"""

import re
import unicodedata
from collections import Counter

_WS = re.compile(r"\s+")


def _nows(s):
    return _WS.sub("", s or "")


def split_paras(text):
    """Tribune separates paragraphs with '\\n', the other outlets with '\\n\\n'."""
    return [p.strip() for p in re.split(r"\n+", text or "") if p.strip()]


def join_paras(ps):
    return "\n\n".join(ps)


# ── generic (all outlets) ─────────────────────────────────────────────────────

GENERIC_LINE_RULES = [
    ("social_follow", re.compile(
        r"^(follow us on|join (our|us on)|subscribe to|like us on|like opinion & editorial on facebook|"
        r"click here to|download the .* app|ہمارے واٹس ایپ چینل|ہمیں فالو کریں|ہمارا یوٹیوب چینل)", re.I)),
    ("newsletter", re.compile(r"(sign up for (our|the) newsletter|newsletter sign[- ]?up)", re.I)),
    ("copyright", re.compile(r"^(©|copyright\b|all rights reserved)", re.I)),
    ("also_read", re.compile(r"^(also read|read more|read also|یہ بھی پڑھیں|مزید پڑھیں)\s*[:：\-–]?\s*", re.I)),
    ("tweet_link", re.compile(r"^pic\.twitter\.com/\S+$|^https?://t\.co/\S+$", re.I)),
    ("lone_punctuation", re.compile(r"^[.\-–—•·…]+$")),
]
GENERIC_MAX_WORDS = 30  # a line longer than this is never removed by a generic rule


# Embedded tweets: keep the quoted tweet text, drop the link and the signature line.
INLINE_RULES = [
    ("tweet_signature", re.compile(r"[—–-]\s*[^\n—–]{0,80}\(@\w+\)\s*"
                                   r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                                   r"\s+\d{1,2},\s+\d{4}")),
    ("inline_tweet_link", re.compile(r"\bpic\.twitter\.com/\S+")),
    ("inline_url", re.compile(r"https?://\S+")),
]


def inline_rules(text):
    hits = Counter()
    for name, rx in INLINE_RULES:
        text, n = rx.subn(" ", text)
        if n:
            hits[name] += n
    text = "\n\n".join(re.sub(r"[ \t]{2,}", " ", p).strip() for p in re.split(r"\n+", text))
    return text, hits


def generic_rules(text):
    text, hits = inline_rules(text)
    keep = []
    for p in split_paras(text):
        rule = None
        if len(p.split()) <= GENERIC_MAX_WORDS:
            rule = next((name for name, rx in GENERIC_LINE_RULES if rx.search(p)), None)
        if rule:
            hits[rule] += 1
        else:
            keep.append(p)
    return join_paras(keep), hits


# ── Jang ──────────────────────────────────────────────────────────────────────

JANG_SECTION_MARKER = re.compile(r"سے مزید$")       # e.g. "قومی خبریں سے مزید" = "more from national news"
JANG_CAPTION = re.compile(r"^[—\-–]?\s*(فائل\s*)?فوٹو(\s*[:：].{0,60})?$|^[—\-–]\s*(اسکرین گریب|فوٹو بشکریہ).{0,60}$")


def jang_stored(text):
    """Clean the *stored* Jang text.

    The stored text is: [whole body run together, sometimes repeated]
    + [body as separate paragraphs, interleaved with inline related-story cards]
    + ["<section> سے مزید"] + [ticker: headline+lede cards, each repeated].

    1. Everything from the "… سے مزید" section marker onwards is the ticker.
    2. Before the marker, related-story cards are recognised because the extractor
       emitted each card more than once (headline+lede, headline+lede, lede); every
       repeated paragraph, and every paragraph that is the tail of one, is removed.
    3. The run-together first paragraph is dropped when the next paragraph starts it."""
    hits = Counter()
    ps = split_paras(text)
    while len(ps) > 1 and ps[0] == ps[1]:  # the run-on paragraph itself repeated
        ps.pop(1)
    counts = Counter(ps)
    marker = next((i for i, p in enumerate(ps) if JANG_SECTION_MARKER.search(p) and len(p.split()) <= 6), None)
    region = ps[:marker] if marker is not None else ps
    if marker is not None:
        hits["jang_ticker_cut_at_section_marker"] += 1
        hits["jang_ticker_paragraphs_removed"] += len(ps) - marker
    cards = {_nows(p) for i, p in enumerate(region) if counts[p] > 1 and i > 0}
    body = []
    for i, p in enumerate(region):
        np_ = _nows(p)
        if i > 0 and (np_ in cards or any(c != np_ and c.endswith(np_) for c in cards)):
            hits["jang_inline_card_paragraph_removed"] += 1
            continue
        body.append(p)
    if len(body) > 1 and _nows(body[0]).startswith(_nows(body[1])[:30]) and len(body[0]) > len(body[1]):
        body = body[1:]
        hits["jang_runon_first_paragraph_removed"] += 1
    elif len(body) > 1 and len(body[0]) > 2 * len(body[1]):
        # run-on starting with a caption ("— فائل فوٹو...") followed by the caption line
        b1 = _nows(body[1])
        if _nows(body[0]).startswith(b1) and JANG_CAPTION.match(body[1]):
            body = body[1:]
            hits["jang_runon_first_paragraph_removed"] += 1
    out = []
    for p in body:
        if JANG_CAPTION.match(p):
            hits["jang_photo_caption"] += 1
        else:
            out.append(p)
    return join_paras(out), hits


def jang_refetched(text):
    hits = Counter()
    out = []
    for p in split_paras(text):
        if JANG_CAPTION.match(p):
            hits["jang_photo_caption"] += 1
        else:
            out.append(p)
    return join_paras(out), hits


# ── Express Tribune ───────────────────────────────────────────────────────────

TRIBUNE_TAIL = [
    ("tribune_comments_widget", re.compile(r"^COMMENTS(\s*\(\d+\))?$")),
    ("tribune_print_edition_line", re.compile(r"^Published in The Express Tribune,.*\d{4}\.?$")),
    ("tribune_comments_faq", re.compile(r"(Comments are moderated|Comments FAQ)", re.I)),
    ("tribune_oped_social", re.compile(r"^Like Opinion & Editorial on Facebook", re.I)),
    ("tribune_trending_widget", re.compile(r"^(Trending|Most Read|Recommended( for you)?|Related Stories?)$", re.I)),
]


def tribune(text):
    """Strip Tribune widgets that the original extractor left at the end of the body."""
    hits = Counter()
    ps = split_paras(text)
    changed = True
    while ps and changed:  # strip trailing widget lines repeatedly
        changed = False
        for name, rx in TRIBUNE_TAIL:
            if rx.search(ps[-1]) and len(ps[-1].split()) <= 40:
                hits[name] += 1
                ps.pop()
                changed = True
                break
    keep = []
    for p in ps:  # the same widgets can also appear mid-text
        name = next((n for n, rx in TRIBUNE_TAIL if rx.search(p) and len(p.split()) <= 40), None)
        if name:
            hits[name] += 1
        else:
            keep.append(p)
    return join_paras(keep), hits


# ── Dawn ──────────────────────────────────────────────────────────────────────

DAWN_PRINT_LINE = re.compile(r"^Published in Dawn,.*\d{4}$")
_TERMINAL = tuple(".?!:;\"”’)'")


def dawn_reflow(text):
    """Re-join inline links that the RSS extractor split into their own paragraphs,
    e.g. 'Sindh CM Murad Ali Shah \\n\\nsaid\\n\\n categorically ...'.
    A break is merged when the left side ends with whitespace or the right side
    starts with whitespace/lowercase/punctuation (i.e. the break is mid-sentence)."""
    hits = Counter()
    raw = re.split(r"(\n+)", text or "")
    parts = raw[0::2]
    out = [parts[0]] if parts else []
    for nxt in parts[1:]:
        prev = out[-1]
        mid_sentence = (prev.endswith((" ", "\t")) or nxt.startswith((" ", "\t", ",", ".", ";", ":", ")", "’", "'"))
                        or (nxt.strip()[:1].islower() and not prev.rstrip().endswith(_TERMINAL)))
        if prev.strip() and nxt.strip() and mid_sentence:
            out[-1] = prev.rstrip() + ("" if nxt.lstrip()[:1] in ",.;:)’'" else " ") + nxt.lstrip()
            hits["dawn_split_link_rejoined"] += 1
        else:
            out.append(nxt)
    return join_paras([p.strip() for p in out if p.strip()]), hits


def dawn(text):
    text, hits = dawn_reflow(text)
    keep = []
    for p in split_paras(text):
        if DAWN_PRINT_LINE.match(p):
            hits["dawn_print_edition_line"] += 1
        else:
            keep.append(p)
    return join_paras(keep), hits


# ── Daily Express ─────────────────────────────────────────────────────────────

def express(text):
    # No outlet-specific boilerplate was found in the stored Express bodies
    # (audit: no repeated lines; tails are article text). Only generic rules apply.
    return text, Counter()


OUTLET_RULES = {"Dawn": dawn, "The Express Tribune": tribune, "Daily Express": express}


# Old Tribune archive pages (2020-2024) put a header in the body: a bare date, "N min read", "PHOTO: ...".
TRIBUNE_ARCHIVE_HEADER = re.compile(
    r"^((January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}"
    r"|\d+ min read|(PHOTO|DESIGN|ILLUSTRATION|FILE PHOTO)\s*:.{0,60})$", re.I)


def _key(s):
    return re.sub(r"\W+", "", unicodedata.normalize("NFKC", s or "")).lower()


def drop_title_repeat(text, title):
    """Remove the first paragraph when it repeats the headline exactly (punctuation/spacing ignored).
    The Express Tribune extractor scraped the headline into the body for 249 of 250 articles."""
    ps = split_paras(text)
    if title and ps and _key(ps[0]) and _key(ps[0]) == _key(title):
        return join_paras(ps[1:]), Counter({"title_repeated_in_body": 1})
    return text, Counter()


def tribune_archive_header(text, max_lead=6):
    hits = Counter()
    ps = split_paras(text)
    keep = []
    for i, p in enumerate(ps):
        if i < max_lead and TRIBUNE_ARCHIVE_HEADER.match(p):
            hits["tribune_archive_header_line"] += 1
        else:
            keep.append(p)
    return join_paras(keep), hits


def clean_boilerplate(text, outlet, source="stored", title=None):
    """Apply outlet rules then generic rules. `source` is 'stored' or 'refetched'.
    With `title`, a first paragraph that only repeats the headline is removed too."""
    if outlet == "Jang":
        text, hits = (jang_refetched if source == "refetched" else jang_stored)(text)
    else:
        text, hits = OUTLET_RULES.get(outlet, express)(text)
    if outlet == "The Express Tribune":
        text, h = tribune_archive_header(text)
        hits += h
    if title:
        text, h = drop_title_repeat(text, title)
        hits += h
    text, h2 = generic_rules(text)
    return text, hits + h2
