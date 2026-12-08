"""
Domain taxonomy: map every outlet `category` and every cluster `domain_category`
label onto one fixed list.

Article level
  1. `category` is looked up in LABEL_MAP (topical section labels).
  2. Section labels that only say *where* (Pakistan, World, قومی, Sindh, ...) or
     *what kind* (Opinion, Editorial, بلاگ) carry no domain. For those a transparent
     bilingual keyword classifier is used on title + first 200 words of text_clean.
     It assigns a category only if the best score is >= KEYWORD_MIN_SCORE and
     strictly higher than the runner-up; otherwise 'Unassigned'.
  `domain_source` records which path was taken: label_map | keyword_rules | unassigned.
"""

import re

CATEGORIES = [
    "Politics & Government", "Diplomacy & Foreign Affairs", "Defence & Security",
    "Courts & Crime", "Business & Economy", "Science & Technology",
    "Health & Education", "Sports", "Entertainment & Culture", "Environment & Disaster",
]
UNASSIGNED = "Unassigned"

LABEL_MAP = {
    "Business": "Business & Economy", "بزنس": "Business & Economy", "معیشت": "Business & Economy",
    "Sport": "Sports", "Sports": "Sports", "کھیل": "Sports",
    "Tech": "Science & Technology", "Technology": "Science & Technology",
    "سائنس/ٹیکنالوجی": "Science & Technology",
    "Entertainment": "Entertainment & Culture", "انٹرٹینمنٹ": "Entertainment & Culture",
    "لائف اسٹائل": "Entertainment & Culture",
    "صحت": "Health & Education",
}
# labels that carry no topical information -> keyword fallback
SECTION_ONLY = {
    "Pakistan", "World", "Newspaper", "Prism", "Balochistan", "K-P", "Khyber Pakhtunkhwa",
    "Punjab", "Sindh", "Editorial", "Opinion", "انٹر نیشنل", "پاکستان", "قومی", "کراچی",
    "لاہور", "بلاگ", "خاص خبریں", "دلچسپ و عجیب", "ٹاپ ٹرینڈ", "فیکٹ چیک",
}
OPINION_LABELS = {"Editorial", "Opinion", "بلاگ"}

# cluster-level labels found in data/main_event_clusters_1000.csv (16 variants)
CLUSTER_LABEL_MAP = {
    "Politics and government": "Politics & Government",
    "Politics and government / Diplomacy": "Diplomacy & Foreign Affairs",
    "Politics and government / Foreign Affairs": "Diplomacy & Foreign Affairs",
    "Politics and government / Defence": "Defence & Security",
    "Politics and government / Courts": "Courts & Crime",
    "Crime and courts": "Courts & Crime",
    "Crime and courts / International": "Courts & Crime",
    "Crime and courts / Governance": "Courts & Crime",
    "Crime and courts / National Security": "Defence & Security",
    "Crime and courts / Disaster": "Environment & Disaster",
    "Business, finance, and markets": "Business & Economy",
    "Science, technology, and AI": "Science & Technology",
    "Health and education / Governance": "Health & Education",
    "Sports": "Sports",
    "Entertainment, arts, and culture": "Entertainment & Culture",
    "Environment, climate, and weather": "Environment & Disaster",
}

KEYWORDS = {
    "Politics & Government": [
        r"\bparliament\b", r"\bsenate\b", r"\bnational assembly\b", r"\bcabinet\b", r"\bminister\b",
        r"\bchief minister\b", r"\bpti\b", r"\bpml-n\b", r"\bppp\b", r"\bjui-f\b", r"\belection", r"\bgovernor\b",
        r"\bopposition\b", r"\bprime minister\b",
        "پارلیمنٹ", "سینیٹ", "قومی اسمبلی", "کابینہ", "وزیراعلیٰ", "وزیر اعلیٰ", "پی ٹی آئی", "ن لیگ",
        "پیپلز پارٹی", "انتخابات", "گورنر", "اپوزیشن", "وزیراعظم", "وزیر اعظم", "حکومت",
    ],
    "Diplomacy & Foreign Affairs": [
        r"\bforeign office\b", r"\bambassador\b", r"\bbilateral\b", r"\bdiplomat", r"\bvisit to\b",
        r"\bforeign minister\b", r"\bun security council\b", r"\bsummit\b", r"\bceasefire\b", r"\btalks\b",
        "دفتر خارجہ", "سفیر", "دوطرفہ", "سفارت", "وزیر خارجہ", "سلامتی کونسل", "اقوام متحدہ", "مذاکرات",
        "جنگ بندی", "دورے",
    ],
    "Defence & Security": [
        r"\bterrorist", r"\bmilitant", r"\bispr\b", r"\bsecurity forces\b", r"\barmy\b", r"\bmilitary\b",
        r"\bdrone\b", r"\bmissile", r"\bintelligence-based operation\b", r"\bdefence\b",
        "دہشت گرد", "سیکیورٹی فورسز", "آئی ایس پی آر", "فوج", "ڈرون", "میزائل", "آپریشن", "دفاع",
    ],
    "Courts & Crime": [
        r"\bcourt\b", r"\bjudge\b", r"\bpetition\b", r"\bbail\b", r"\bpolice\b", r"\barrested\b",
        r"\bmurder", r"\bfir\b", r"\bverdict\b", r"\bhearing\b", r"\bsuspect",
        "عدالت", "جج", "درخواست", "ضمانت", "پولیس", "گرفتار", "قتل", "مقدمہ", "سماعت", "ملزم", "فیصلہ",
    ],
    "Business & Economy": [
        r"\bimf\b", r"\binflation\b", r"\bstock", r"\bpsx\b", r"\bexport", r"\bimport", r"\brupee\b",
        r"\btax", r"\bbudget\b", r"\binvestment\b", r"\bgold\b", r"\bpetrol\b", r"\btariff",
        "آئی ایم ایف", "مہنگائی", "اسٹاک", "برآمد", "درآمد", "روپے", "ٹیکس", "بجٹ", "سرمایہ کاری",
        "سونے", "پیٹرول", "معیشت",
    ],
    "Science & Technology": [
        r"\bai\b", r"\bartificial intelligence\b", r"\bopenai\b", r"\bspace\b", r"\bsatellite", r"\binternet\b",
        r"\bsmartphone", r"\bapple\b", r"\bgoogle\b", r"\bastronaut", r"\bcyber",
        "مصنوعی ذہانت", "خلا", "سیٹلائٹ", "انٹرنیٹ", "اسمارٹ فون", "ایپل", "گوگل", "سائبر", "ٹیکنالوجی",
    ],
    "Health & Education": [
        r"\bhospital", r"\bpolio\b", r"\bdengue\b", r"\bvaccin", r"\bschool", r"\buniversit", r"\bstudent",
        r"\bdoctor", r"\bhealth\b", r"\bexam",
        "ہسپتال", "اسپتال", "پولیو", "ڈینگی", "ویکسین", "اسکول", "یونیورسٹی", "طلبہ", "طالب علم", "ڈاکٹر",
        "صحت", "امتحان",
    ],
    "Sports": [
        r"\bcricket\b", r"\bmatch\b", r"\btournament\b", r"\bpcb\b", r"\bhockey\b", r"\bfootball\b",
        r"\bwickets?\b", r"\bsnooker\b", r"\bolympic",
        "کرکٹ", "میچ", "ٹورنامنٹ", "پی سی بی", "ہاکی", "فٹبال", "وکٹ", "اسنوکر", "اولمپک",
    ],
    "Entertainment & Culture": [
        r"\bfilm\b", r"\bdrama\b", r"\bactor\b", r"\bactress\b", r"\bsinger\b", r"\bnetflix\b", r"\bmusic\b",
        r"\bshowbiz\b", r"\bfestival\b", r"\bmiss universe\b",
        "فلم", "ڈرامے", "ڈراما", "اداکار", "اداکارہ", "گلوکار", "نیٹ فلکس", "موسیقی", "شوبز", "میلہ",
    ],
    "Environment & Disaster": [
        r"\bsmog\b", r"\bflood", r"\bearthquake\b", r"\bclimate\b", r"\bpollution\b", r"\baqi\b",
        r"\bheatwave\b", r"\brain", r"\bcollapse", r"\bfire broke out\b", r"\brescue\b",
        "اسموگ", "سموگ", "سیلاب", "زلزلہ", "موسمیاتی", "آلودگی", "بارش", "عمارت گر", "آتشزدگی", "ریسکیو",
    ],
}
KEYWORD_MIN_SCORE = 2
_COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in KEYWORDS.items()}


def keyword_domain(title: str, text: str):
    """Return (category or 'Unassigned', score dict)."""
    head = " ".join((text or "").split()[:200])
    scores = {}
    for cat, pats in _COMPILED.items():
        s = 2 * sum(bool(p.search(title or "")) for p in pats) + sum(len(p.findall(head)) for p in pats)
        scores[cat] = s
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    (best, s1), (_, s2) = ranked[0], ranked[1]
    if s1 >= KEYWORD_MIN_SCORE and s1 > s2:
        return best, scores
    return UNASSIGNED, scores


def map_domain(category: str, title: str, text: str):
    """Return (domain_category, domain_source)."""
    cat = (category or "").strip()
    if cat in LABEL_MAP:
        return LABEL_MAP[cat], "label_map"
    dom, _ = keyword_domain(title, text)
    return dom, ("keyword_rules" if dom != UNASSIGNED else "unassigned")


def map_cluster_label(label: str) -> str:
    return CLUSTER_LABEL_MAP.get((label or "").strip(), UNASSIGNED)
