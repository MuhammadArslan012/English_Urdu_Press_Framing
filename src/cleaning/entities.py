"""
Language-independent "anchors" for event matching: canonical named entities and numbers.

Urdu has no capitalisation and no offline Urdu NER model is installed, so entity
overlap across languages uses a *curated bilingual gazetteer*: the most frequent
named entities in the English half of this corpus (see the frequency list in
outputs/data_cleaning_report.md) with their common Urdu spellings. Every match
maps to one canonical ID (e.g. 'shehbaz_sharif'), so an English and an Urdu
article that both mention the PM share the anchor `shehbaz_sharif`.

This is a deliberate, documented resource, not a general NER system: entities
outside the gazetteer are invisible to it. Embedding similarity is used as a
separate signal (see event_review.py).
"""

import re

from .dates import to_ascii_digits

# canonical_id: ([English regexes], [Urdu substrings])
GAZETTEER = {
    # people
    "shehbaz_sharif": ([r"\bshehbaz\b", r"\bshahbaz sharif\b"], ["شہباز شریف", "شہباز"]),
    "asim_munir": ([r"\b(asim )?munir\b"], ["عاصم منیر"]),
    "imran_khan": ([r"\bimran khan\b", r"\bpti founder\b"], ["عمران خان", "بانی پی ٹی آئی", "بانئ پی ٹی آئی", "بانیٔ پی ٹی آئی"]),
    "bushra_bibi": ([r"\bbushra bibi\b"], ["بشریٰ بی بی", "بشری بی بی"]),
    "fazlur_rehman": ([r"\bfazl\b", r"\bfazlur rehman\b", r"\bfazl['’]s\b"], ["فضل الرحمان", "فضل الرحمٰن", "فضل الرحمن"]),
    "asif_zardari": ([r"\bzardari\b"], ["زرداری"]),
    "bilawal_bhutto": ([r"\bbilawal\b"], ["بلاول"]),
    "mohsin_naqvi": ([r"\bnaqvi\b"], ["محسن نقوی"]),
    "ishaq_dar": ([r"\bishaq dar\b", r"\bdar said\b"], ["اسحاق ڈار"]),
    "maryam_nawaz": ([r"\bmaryam nawaz\b", r"\bmaryam\b"], ["مریم نواز"]),
    "nawaz_sharif": ([r"\bnawaz sharif\b"], ["نواز شریف"]),
    "murad_ali_shah": ([r"\bmurad ali shah\b"], ["مراد علی شاہ"]),
    "sarfraz_bugti": ([r"\bbugti\b"], ["بگٹی"]),
    "khawaja_asif": ([r"\bkhawaja asif\b", r"\bmuhammad asif\b"], ["خواجہ آصف"]),
    "zeeshan_ali": ([r"\bzeeshan\b"], ["ذیشان"]),
    "rana_irfan": ([r"\brana irfan\b"], ["رانا عرفان"]),
    "trump": ([r"\btrump\b"], ["ٹرمپ"]),
    "netanyahu": ([r"\bnetanyahu\b"], ["نیتن یاہو"]),
    "putin": ([r"\bputin\b"], ["پیوٹن", "پوتن"]),
    "modi": ([r"\bmodi\b"], ["مودی"]),
    "hasina": ([r"\bhasina\b"], ["حسینہ"]),
    "musk": ([r"\bmusk\b"], ["ایلون مسک", "مسک"]),
    "erdogan": ([r"\berdogan\b"], ["اردوان", "اردگان"]),
    "mbs": ([r"\bmohammed bin salman\b", r"\bcrown prince\b"], ["محمد بن سلمان", "ولی عہد"]),
    "sarfraz_dogar": ([r"\bdogar\b"], ["ڈوگر"]),
    # organisations
    "pti": ([r"\bpti\b", r"\btehreek-e-insaf\b"], ["پی ٹی آئی", "تحریک انصاف"]),
    "pmln": ([r"\bpml-n\b"], ["ن لیگ", "مسلم لیگ ن", "مسلم لیگ (ن)"]),
    "ppp": ([r"\bppp\b", r"\bpeoples party\b"], ["پیپلز پارٹی", "پی پی پی"]),
    "jui_f": ([r"\bjui-f\b", r"\bjui\b"], ["جے یو آئی", "جمعیت علمائے اسلام"]),
    "ji": ([r"\bjamaat-e-islami\b", r"\bji\b"], ["جماعت اسلامی"]),
    "mqm": ([r"\bmqm\b"], ["ایم کیو ایم"]),
    "ispr": ([r"\bispr\b"], ["آئی ایس پی آر"]),
    "cda": ([r"\bcda\b", r"\bcapital development authority\b"], ["سی ڈی اے"]),
    "ihc": ([r"\bihc\b", r"\bislamabad high court\b"], ["اسلام آباد ہائیکورٹ", "اسلام آباد ہائی کورٹ"]),
    "supreme_court": ([r"\bsupreme court\b", r"\bapex court\b"], ["سپریم کورٹ", "عدالت عظمیٰ"]),
    "ecp": ([r"\becp\b", r"\belection commission\b"], ["الیکشن کمیشن"]),
    "ecc": ([r"\becc\b", r"\beconomic coordination committee\b"], ["ای سی سی", "اقتصادی رابطہ کمیٹی"]),
    "imf": ([r"\bimf\b"], ["آئی ایم ایف"]),
    "adb": ([r"\badb\b", r"\basian development bank\b"], ["اے ڈی بی", "ایشیائی ترقیاتی بینک"]),
    "sbp": ([r"\bsbp\b", r"\bstate bank\b"], ["اسٹیٹ بینک"]),
    "fbr": ([r"\bfbr\b"], ["ایف بی آر"]),
    "psx": ([r"\bpsx\b", r"\bkse-?100\b"], ["اسٹاک ایکسچینج", "پی ایس ایکس"]),
    "ogra": ([r"\bogra\b"], ["اوگرا"]),
    "nepra": ([r"\bnepra\b"], ["نیپرا"]),
    "pta": ([r"\bpta\b"], ["پی ٹی اے"]),
    "pia": ([r"\bpia\b"], ["پی آئی اے"]),
    "pcb": ([r"\bpcb\b"], ["پی سی بی"]),
    "un": ([r"\bunited nations\b", r"\bun\b"], ["اقوام متحدہ"]),
    "hamas": ([r"\bhamas\b"], ["حماس"]),
    "houthi": ([r"\bhouthis?\b"], ["حوثی"]),
    "irgc": ([r"\birgc\b"], ["پاسداران"]),
    "openai": ([r"\bopenai\b"], ["اوپن اے آئی"]),
    "apple": ([r"\bapple\b"], ["ایپل"]),
    "spacex": ([r"\bspacex\b", r"\bstarlink\b"], ["اسپیس ایکس", "اسٹار لنک"]),
    "netflix": ([r"\bnetflix\b"], ["نیٹ فلکس"]),
    "msf": ([r"\bmsf\b", r"\bdoctors without borders\b"], ["ڈاکٹرز ود آؤٹ بارڈرز"]),
    "railways": ([r"\brailways?\b"], ["ریلوے"]),
    "taliban": ([r"\btaliban\b", r"\bttp\b"], ["طالبان", "ٹی ٹی پی"]),
    # places
    "islamabad": ([r"\bislamabad\b"], ["اسلام آباد"]),
    "karachi": ([r"\bkarachi\b"], ["کراچی"]),
    "lahore": ([r"\blahore\b"], ["لاہور"]),
    "peshawar": ([r"\bpeshawar\b"], ["پشاور"]),
    "quetta": ([r"\bquetta\b"], ["کوئٹہ"]),
    "rawalpindi": ([r"\brawalpindi\b"], ["راولپنڈی"]),
    "multan": ([r"\bmultan\b"], ["ملتان"]),
    "punjab": ([r"\bpunjab\b"], ["پنجاب"]),
    "sindh": ([r"\bsindh\b"], ["سندھ"]),
    "kp": ([r"\bkhyber[- ]pakhtunkhwa\b", r"\bk-p\b", r"\bkp\b"], ["خیبر پختونخوا", "خیبرپختونخوا", "کے پی"]),
    "balochistan": ([r"\bbalochistan\b"], ["بلوچستان"]),
    "ajk": ([r"\bajk\b", r"\bazad (jammu and )?kashmir\b"], ["آزاد کشمیر"]),
    "gilgit_baltistan": ([r"\bgilgit"], ["گلگت"]),
    "bannu": ([r"\bbannu\b"], ["بنوں"]),
    "charsadda": ([r"\bcharsadda\b"], ["چارسدہ"]),
    "rawalakot": ([r"\brawalakot\b"], ["راولاکوٹ"]),
    "talagang": ([r"\btalagang\b"], ["تلہ گنگ"]),
    "baloch_colony": ([r"\bbaloch colony\b"], ["بلوچ کالونی"]),
    "basima": ([r"\bbasima\b"], ["باسیمہ"]),
    "kunar": ([r"\bkunar\b"], ["کنڑ"]),
    "india": ([r"\bindia\b", r"\bindian\b"], ["بھارت", "بھارتی"]),
    "afghanistan": ([r"\bafghanistan\b", r"\bafghan\b"], ["افغانستان", "افغان"]),
    "iran": ([r"\biran\b", r"\biranian\b", r"\btehran\b"], ["ایران", "تہران"]),
    "china": ([r"\bchina\b", r"\bchinese\b", r"\bbeijing\b"], ["چین", "چینی", "بیجنگ"]),
    "usa": ([r"\bunited states\b", r"\bus\b", r"\bwashington\b", r"\bamerican\b"], ["امریکا", "امریکہ", "امریکی", "واشنگٹن"]),
    "saudi_arabia": ([r"\bsaudi\b", r"\briyadh\b"], ["سعودی", "ریاض"]),
    "israel": ([r"\bisrael\b", r"\bisraeli\b"], ["اسرائیل", "اسرائیلی"]),
    "gaza": ([r"\bgaza\b"], ["غزہ"]),
    "yemen": ([r"\byemen\b"], ["یمن"]),
    "russia": ([r"\brussia\b", r"\bmoscow\b", r"\brussian\b"], ["روس", "ماسکو"]),
    "turkiye": ([r"\bturkiye\b", r"\bturkey\b"], ["ترکیہ", "ترکی"]),
    "kuwait": ([r"\bkuwait\b"], ["کویت"]),
    "qatar": ([r"\bqatar\b", r"\bdoha\b"], ["قطر", "دوحہ"]),
    "uae": ([r"\buae\b", r"\bdubai\b"], ["متحدہ عرب امارات", "دبئی"]),
    "bangladesh": ([r"\bbangladesh\b", r"\bdhaka\b"], ["بنگلہ دیش", "ڈھاکا", "ڈھاکہ"]),
    "sri_lanka": ([r"\bsri lanka\b"], ["سری لنکا"]),
    "oman": ([r"\boman\b"], ["عمان"]),
    "makkah": ([r"\bmakkah\b", r"\bmecca\b"], ["مکہ"]),
    "hormuz": ([r"\bhormuz\b"], ["ہرمز"]),
    "tiangong": ([r"\btiangong\b", r"\bshenzhou\b"], ["تیانگونگ", "شینژو"]),
}

_EN = {k: [re.compile(p, re.I) for p in v[0]] for k, v in GAZETTEER.items()}
_UR = {k: v[1] for k, v in GAZETTEER.items()}

_YEAR = re.compile(r"^(19|20)\d{2}$")


def entities(text: str, language: str) -> set:
    if not isinstance(text, str):
        return set()
    if language == "English":
        return {k for k, pats in _EN.items() if any(p.search(text) for p in pats)}
    return {k for k, subs in _UR.items() if any(s in text for s in subs)}


def numbers(text: str) -> set:
    """Distinct numbers with >= 2 significant digits (commas removed), years excluded.
    Urdu/Arabic-Indic digits are converted to ASCII first."""
    if not isinstance(text, str):
        return set()
    t = to_ascii_digits(text)
    out = set()
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", t):
        n = n.replace(",", "").rstrip(".")
        if len(n.replace(".", "")) >= 2 and not _YEAR.match(n):
            out.add(n.lstrip("0") or "0")
    return out


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0
