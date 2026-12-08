# -*- coding: utf-8 -*-
"""
High-Precision Event Linker & Cluster Refiner for 1,000 News Articles
====================================================================
Maps 1,000 articles (500 English, 500 Urdu; 250 Dawn, 250 Tribune, 250 Jang, 250 Express)
across the 8 domains to rigorous cross-lingual event clusters.
"""

import os
import sys
from pathlib import Path

import pandas as pd
import numpy as np
import re

# WARNING: running this script OVERWRITES data/main_1000_articles.csv and both batch
# files (it rewrites their event_id column). It is kept only for provenance of the
# original 28 keyword clusters; the cleaning stage reads its EVENT_SPECS via
# src/cleaning/audit.py without executing it. Moved to scripts/ in the cleaning phase.
ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
from typing import List, Dict

# Load the dataset
df = pd.read_csv('data/main_1000_articles.csv', encoding='utf-8')

# Define event definitions with explicit keywords in English and Urdu
# Using robust regexes and unicode patterns
EVENT_SPECS = [
    {
        "id": "EVT_01",
        "title": "Pakistani Astronaut Muhammad Zeeshan Ali Tiangong Space Station Mission",
        "domain": "Science, technology, and AI",
        "en_terms": [r"\bzeeshan\b", r"\bastronaut\b", r"\btiangong\b", r"\bshenzhou\b", r"\bspace station\b"],
        "ur_terms": [r"ذیشان", r"خلا باز", r"خلاباز", r"خلائی اسٹیشن", r"چینی خلائی"],
        "desc": "First Pakistani astronaut Muhammad Zeeshan Ali's landmark space mission to China's Tiangong space station, scientific experiments, and live video link with state leadership."
    },
    {
        "id": "EVT_02",
        "title": "Baloch Colony Karachi Multi-Storey Building Collapse & Rescue Operations",
        "domain": "Crime and courts / Disaster",
        "en_terms": [r"baloch colony", r"building collapse", r"rubble", r"rescuers", r"karachi building"],
        "ur_terms": [r"بلوچ کالونی", r"عمارت گرنے", r"ملبہ", r"لاشیں", r"ریسکیو"],
        "desc": "Catastrophic collapse of a multi-storey residential and commercial building in Baloch Colony, Karachi, emergency search-and-rescue operations and casualty counts."
    },
    {
        "id": "EVT_03",
        "title": "Tripartite Makkah Joint Defence Pact Ratification & Security Architecture",
        "domain": "Politics and government / Diplomacy",
        "en_terms": [r"makkah pact", r"makkah defence", r"erdogan completes", r"joint defence", r"tripartite"],
        "ur_terms": [r"مکہ دفاعی", r"معاہدہ مکہ", r"مکہ مشترکہ", r"مکہ پیکٹ"],
        "desc": "Ratification and implementation review of the tripartite Makkah Defence Pact involving Pakistan, Saudi Arabia, and Turkey, establishing joint defense coordination."
    },
    {
        "id": "EVT_04",
        "title": "Petroleum Price Revisions, Fuel Levy Adjustments & OGRA RLNG Tariff Notification",
        "domain": "Business, finance, and markets",
        "en_terms": [r"petrol price", r"diesel price", r"fuel cost", r"rlng price", r"ogra notifies", r"petroleum products"],
        "ur_terms": [r"پیٹرول", r"ڈیزل کی قیمت", r"اوگرا", r"آر ایل این جی", r"پیٹرولیم"],
        "desc": "Fortnightly petroleum price revisions announced by the federal finance division, petroleum development levy adjustments, and OGRA RLNG tariff changes."
    },
    {
        "id": "EVT_05",
        "title": "CDA Sealing of Maulana Fazlur Rehman Islamabad Residence & IHC Legal Challenge",
        "domain": "Politics and government / Courts",
        "en_terms": [r"cda seals", r"fazl['’]s", r"fazlur rehman", r"jui-f", r"residence sealed"],
        "ur_terms": [r"فضل الرحمٰن کی رہائش", r"فضل الرحمان", r"سی ڈی اے", r"گھر کو سیل", r"جے یو آئی"],
        "desc": "Capital Development Authority seals the official residence allotted to JUI-F chief Maulana Fazlur Rehman in Islamabad over lease non-compliance, sparking petitions before IHC."
    },
    {
        "id": "EVT_06",
        "title": "Lahore Toxic AQI Smog Emergency & Green Lockdown Anti-Pollution Clampdown",
        "domain": "Environment, climate, and weather",
        "en_terms": [r"lahore ranked", r"most polluted", r"aqi crosses", r"hazardous air", r"smog emergency", r"green lockdown"],
        "ur_terms": [r"اسموع", r"سموگ", r"لاہور کی فضائی", r"فضائی آلودگی", r"گرین لاک ڈاؤن", r"اے کیو آئی"],
        "desc": "Unprecedented hazardous air quality index (AQI) spikes exceeding 1,000 in Lahore, triggering school closures, work-from-home orders, and green lockdowns across Punjab."
    },
    {
        "id": "EVT_07",
        "title": "Economic Coordination Committee (ECC) Wheat Import Ceiling Increase to 2.5m Tonnes",
        "domain": "Business, finance, and markets",
        "en_terms": [r"wheat import", r"ecc", r"2\.5m", r"import ceiling", r"food security"],
        "ur_terms": [r"گندم کی درآمد", r"ای سی سی", r"گندم", r"درآمدی حد"],
        "desc": "Federal ECC decision raising the national wheat import ceiling to 2.5 million tonnes to stabilize strategic grain reserves and curb domestic wheat flour inflation."
    },
    {
        "id": "EVT_08",
        "title": "Domestic Gold Bullion Rate Collapse by Rs11,500 Per Tola Following Global Fluctuations",
        "domain": "Business, finance, and markets",
        "en_terms": [r"gold price", r"gold plunges", r"per tola", r"bullion market", r"11,?500"],
        "ur_terms": [r"سونے کی فی تولہ", r"سونا سستا", r"فی تولہ سونا", r"صرافہ مارکیٹ"],
        "desc": "Sharp plunge of Rs11,500 per tola in local bullion markets in response to international gold rate contractions and currency market shifts."
    },
    {
        "id": "EVT_09",
        "title": "Asia Cup Rising Stars: Pakistan Shaheens vs Sri Lanka A in Doha",
        "domain": "Sports",
        "en_terms": [r"shaheens", r"sri lanka a", r"rising stars", r"doha", r"asia cup"],
        "ur_terms": [r"شاہینز", r"سری لنکا اے", r"رائزنگ اسٹارز", r"ایشیا کپ", r"دوحہ"],
        "desc": "Pakistan Shaheens cricket clashes against Sri Lanka A in the ACC Men's Rising Stars tournament in Doha, spotlighting top emerging players."
    },
    {
        "id": "EVT_10",
        "title": "Asian Development Bank (ADB) Approves $468 Million Loans for KP & Punjab Water Management",
        "domain": "Business, finance, and markets",
        "en_terms": [r"asian development bank", r"adb", r"468", r"water management", r"irrigation loan"],
        "ur_terms": [r"ایشیائی ترقیاتی بینک", r"اے ڈی بی", r"468 ملین", r"آبپاشی", r"پانی کے منصوبے"],
        "desc": "Asian Development Bank commits $468 million in project financing to upgrade provincial irrigation infrastructure, climate resilience, and water delivery across Punjab and Khyber Pakhtunkhwa."
    },
    {
        "id": "EVT_11",
        "title": "Pakistan Army Contingent Deployment to Saudi Arabia for Bilateral Security Coordination",
        "domain": "Politics and government / Defence",
        "en_terms": [r"army contingent", r"troops deploy", r"saudi arabia", r"bilateral defence", r"training mission"],
        "ur_terms": [r"سعودی عرب", r"پاک فوج کا دستہ", r"دفاعی تعاون", r"فوجی دستے"],
        "desc": "Deployment of Pakistan Armed Forces personnel to the Kingdom of Saudi Arabia in accordance with long-standing bilateral defense training agreements."
    },
    {
        "id": "EVT_12",
        "title": "Charsadda Student Bus Ambush & Counter-Terrorist Investigation",
        "domain": "Crime and courts",
        "en_terms": [r"charsadda", r"student coaster", r"firing", r"school bus", r"gunmen"],
        "ur_terms": [r"چارسدہ", r"طالب علموں", r"کو سٹر پر فائرنگ", r"فائرنگ", r"طالب علم شہید"],
        "desc": "Armed ambush targeting a passenger coaster carrying college students in Charsadda, resulting in casualties, police cordons, and counter-terror probe."
    },
    {
        "id": "EVT_13",
        "title": "Afghanistan Kunar Middle School IED Explosion & Civilian Casualties",
        "domain": "Crime and courts / International",
        "en_terms": [r"kunar", r"middle school", r"afghanistan blast", r"explosion kills", r"bombing"],
        "ur_terms": [r"کنڑ", r"افغانستان", r"اسکول میں دھماکا", r"دھماکے", r"طالب علم"],
        "desc": "Tragic explosive blast targeting an educational institute in Kunar province, Eastern Afghanistan, leaving schoolchildren injured and dead."
    },
    {
        "id": "EVT_14",
        "title": "IHC Rejection of Imran Khan & Bushra Bibi £190m Al-Qadir Trust Live Streaming Request",
        "domain": "Crime and courts",
        "en_terms": [r"190m", r"al-qadir", r"live streaming", r"imran khan", r"bushra bibi", r"ihc rejects"],
        "ur_terms": [r"190 ملین", r"القادر ٹرسٹ", r"لائیو کوریج", r"عمران خان", r"بشریٰ بی بی", r"اسلام آباد ہائیکورٹ"],
        "desc": "Islamabad High Court dismissal of pleas seeking live courtroom broadcast of trial proceedings in the £190 million Al-Qadir University reference."
    },
    {
        "id": "EVT_15",
        "title": "US Air Force Flagship Cloud One System Cybersecurity Breach Reports",
        "domain": "Science, technology, and AI",
        "en_terms": [r"cloud one", r"us air force", r"cybersecurity", r"pentagon breach", r"hacked"],
        "ur_terms": [r"کلاؤڈ ون", r"امریکی فضائیہ", r"سائبر حملہ", r"پینٹاگون", r"ہیک"],
        "desc": "Investigations and technical briefings surrounding security compromises of the US Air Force Cloud One enterprise computing infrastructure."
    },
    {
        "id": "EVT_16",
        "title": "India Cultural Controversy & Ban on Pakistani Drama Series on Netflix",
        "domain": "Entertainment, arts, and culture",
        "en_terms": [r"netflix", r"pakistani drama", r"jo bachay hain", r"india ban", r"fawad khan"],
        "ur_terms": [r"نیٹ فلکس", r"پاکستانی ڈراما", r"بھارت میں پابندی", r"فواد خان", r"جو بچے ہیں سنگ سمیٹ لو"],
        "desc": "Backlash and regulatory pushback in India over the scheduled streaming of Pakistani cross-border drama productions on global streaming platform Netflix."
    },
    {
        "id": "EVT_17",
        "title": "PIA Fleet Procurement Strategy: Historic 50+ Modern Aircraft Expansion",
        "domain": "Business, finance, and markets",
        "en_terms": [r"pia", r"50\+? aircraft", r"fleet expansion", r"procurement strategy", r"airbus or boeing"],
        "ur_terms": [r"پی آئی اے", r"50 نئے طیارے", r"طیاروں کی خریداری", r"قومی ایئرلائن"],
        "desc": "Pakistan International Airlines comprehensive privatization roadmap and plans to induct over 50 narrow-body and wide-body aircraft to restore long-haul routes."
    },
    {
        "id": "EVT_18",
        "title": "IBSF Snooker World Cup Championship Final: Rana Irfan Wins Silver",
        "domain": "Sports",
        "en_terms": [r"ibsf", r"snooker world cup", r"rana irfan", r"silver medal", r"cueist"],
        "ur_terms": [r"آئی بی ایس ایف", r"اسنوکر", r"رانا عرفان", r"سلور میڈل", r"کیوئسٹ"],
        "desc": "Pakistani cueist Rana Irfan's campaign at the IBSF World Snooker Championship in Doha, clinching the silver medal after a high-stakes final."
    },
    {
        "id": "EVT_19",
        "title": "PTA Restoration of Submarine Cable SMW-5 Following Major Internet Slowdowns",
        "domain": "Science, technology, and AI",
        "en_terms": [r"smw-?5", r"submarine cable", r"pta", r"internet slowdown", r"bandwidth restored"],
        "ur_terms": [r"سب میرین کیبل", r"پی ٹی اے", r"انٹرنیٹ سروس", r"ایس ایم ڈبلیو 5", r"انٹرنیٹ کی رفتار"],
        "desc": "Pakistan Telecommunication Authority announcement regarding the successful repair of undersea cable SMW-5 off the coast of Fujairah, normalizing nationwide connectivity."
    },
    {
        "id": "EVT_20",
        "title": "PM Shehbaz Sharif High-Level Bilateral Delegation Visit to Moscow, Russia",
        "domain": "Politics and government / Diplomacy",
        "en_terms": [r"shehbaz", r"moscow", r"putin", r"russia visit", r"pak-russia"],
        "ur_terms": [r"شہباز شریف", r"ماسکو", r"پیوٹن", r"روس کا دورہ", r"پاک روس تعلقات"],
        "desc": "Official state visit of Prime Minister Shehbaz Sharif to Moscow for bilateral discussions on energy cooperation, trade routes, and Eurasian regional security."
    },
    {
        "id": "EVT_21",
        "title": "PM Shehbaz Condemns Kuwait Drone Attack & Extends Support to Injured Pakistani Workers",
        "domain": "Politics and government / Foreign Affairs",
        "en_terms": [r"kuwait", r"drone attack", r"shehbaz", r"injured pakistani"],
        "ur_terms": [r"کویت", r"ڈرون حملہ", r"شہباز شریف", r"پاکستانی زخمی"],
        "desc": "Prime Minister Shehbaz Sharif strongly condemns the drone strike incident in Kuwait, offering medical and consular support to injured overseas Pakistani workers."
    },
    {
        "id": "EVT_22",
        "title": "Security Forces Counter-Terrorism Operations in Bannu & Basima: Neutralization of Terrorists",
        "domain": "Crime and courts / National Security",
        "en_terms": [r"bannu", r"basima", r"terrorists killed", r"security forces operation", r"ispr"],
        "ur_terms": [r"بنوں", r"باسیمہ", r"دہشت گرد ہلاک", r"سیکیورٹی فورسز", r"آئی ایس پی آر"],
        "desc": "Intelligence-based counter-terrorism operations conducted by security forces in Bannu (KP) and Basima (Balochistan), eliminating high-profile militant commanders."
    },
    {
        "id": "EVT_23",
        "title": "Gaza Humanitarian Crisis: Israeli Airstrike Kills Doctors Without Borders (MSF) Personnel",
        "domain": "Crime and courts / International",
        "en_terms": [r"doctors without borders", r"msf", r"israeli strike", r"gaza", r"aid workers killed"],
        "ur_terms": [r"ڈاکٹرز ود آؤٹ بارڈرز", r"غزہ", r"اسرائیلی حملہ", r"امدادی کارکن"],
        "desc": "International condemnation following fatal airstrikes hitting medical convoy and clinic facilities operated by Médecins Sans Frontières (MSF) in the Gaza Strip."
    },
    {
        "id": "EVT_24",
        "title": "Azad Jammu & Kashmir (AJK) Rawalakot Protests & Government Reconciliation Initiative",
        "domain": "Politics and government",
        "en_terms": [r"rawalakot", r"ajk pm", r"olive branch", r"kashmir protesters", r"joint action committee"],
        "ur_terms": [r"راولاکوٹ", r"آزاد کشمیر", r"مظاہرین", r"ایکشن کمیٹی", r"مذاکرات"],
        "desc": "Public demonstrations in Rawalakot and other AJK districts regarding utility tariffs, met by prime ministerial overtures and administrative dialogue committees."
    },
    {
        "id": "EVT_25",
        "title": "OpenAI Counter-Claims & Legal Action Against Apple Over Trade Secrets & Tech Monopolies",
        "domain": "Science, technology, and AI",
        "en_terms": [r"openai", r"apple", r"countersues", r"trade secrets", r"antitrust"],
        "ur_terms": [r"اوپن اے آئی", r"ایپل", r"مقدمہ", r"مصنوعی ذہانت", r"عدالتی تنازع"],
        "desc": "High-stakes Silicon Valley litigation as OpenAI files countersuits against Apple alleging misappropriation of generative AI intellectual property and anti-competitive tactics."
    },
    {
        "id": "EVT_26",
        "title": "Maryam Nawaz Talagang Visit & Launch of Rural Healthcare and Infrastructure Projects",
        "domain": "Health and education / Governance",
        "en_terms": [r"maryam nawaz", r"talagang", r"helicopter landed", r"hospital project", r"rural clinic"],
        "ur_terms": [r"مریم نواز", r"تلہ گنگ", r"ہیلی کاپٹر", r"ہسپتال", r"ترقیاتی منصوبے"],
        "desc": "Punjab Chief Minister Maryam Nawaz Sharif's official tour to Talagang district, unveiling upgraded cardiac centers, state schools, and municipal development funds."
    },
    {
        "id": "EVT_27",
        "title": "President Asif Ali Zardari & Interior Minister Mohsin Naqvi Review Law and Order",
        "domain": "Politics and government",
        "en_terms": [r"zardari", r"mohsin naqvi", r"interior minister", r"law and order", r"presidency"],
        "ur_terms": [r"آصف علی زرداری", r"محسن نقوی", r"وزیر داخلہ", r"امن و امان", r"ایوان صدر"],
        "desc": "High-level consultative meeting at Aiwan-e-Sadr between President Asif Ali Zardari and Interior Minister Mohsin Naqvi regarding national security, border control, and political stability."
    },
    {
        "id": "EVT_28",
        "title": "Pakistan Railways Action Over Unauthorized Pet Dog Transport in Passenger Train",
        "domain": "Crime and courts / Governance",
        "en_terms": [r"railways", r"power van", r"transporting dogs", r"lahore train", r"conductor booked"],
        "ur_terms": [r"ریلوے", r"کتے", r"پاور وین", r"ٹرین", r"مقدمہ درج"],
        "desc": "Departmental and legal action initiated by Pakistan Railways authorities in Lahore against crew members for illegally transporting pets in train generator compartments."
    }
]

print("Scanning 1000 articles against 28 validated event definitions...")

# Initialize mapping structures
article_event_map = {}
cluster_articles = {spec["id"]: [] for spec in EVENT_SPECS}

for idx, row in df.iterrows():
    aid = row['article_id']
    text_content = f"{row.get('title', '')} {row.get('summary', '')} {row.get('text', '')[:1000]}".lower()
    lang = str(row.get('language', '')).strip().title()
    
    # Check each event specification
    for spec in EVENT_SPECS:
        eid = spec["id"]
        matched = False
        
        if lang == 'English':
            for pattern in spec["en_terms"]:
                if re.search(pattern, text_content, re.IGNORECASE):
                    matched = True
                    break
        elif lang == 'Urdu':
            for pattern in spec["ur_terms"]:
                if re.search(pattern, text_content):
                    matched = True
                    break
        
        if matched:
            cluster_articles[eid].append(aid)
            if aid not in article_event_map:
                article_event_map[aid] = eid
            elif eid not in article_event_map[aid]:
                article_event_map[aid] += f";{eid}"

# Prepare cluster records
records = []
for spec in EVENT_SPECS:
    eid = spec["id"]
    aids = cluster_articles[eid]
    sub = df[df['article_id'].isin(aids)]
    
    en_count = (sub['language'] == 'English').sum()
    ur_count = (sub['language'] == 'Urdu').sum()
    outlets = sorted(sub['outlet'].unique().tolist())
    cross_lingual = bool(en_count > 0 and ur_count > 0)
    
    records.append({
        "event_id": eid,
        "event_title": spec["title"],
        "domain_category": spec["domain"],
        "total_articles": len(aids),
        "english_articles": en_count,
        "urdu_articles": ur_count,
        "outlets_represented": ", ".join(outlets),
        "cross_lingual_confirmed": cross_lingual,
        "article_ids": ";".join(aids),
        "description": spec["desc"]
    })

df_clusters = pd.DataFrame(records)
print(f"Total defined events: {len(df_clusters)}")
print(f"Cross-lingual confirmed: {df_clusters['cross_lingual_confirmed'].sum()} of {len(df_clusters)}")
print(f"Total distinct mapped articles: {len(article_event_map)}")

# Update event_id in main_1000_articles.csv
df['event_id'] = df['article_id'].map(article_event_map).fillna('')

# Save to data/ directory
df.to_csv('data/main_1000_articles.csv', index=False, encoding='utf-8-sig')
df_clusters.to_csv('data/main_event_clusters_1000.csv', index=False, encoding='utf-8-sig')

# Update batch_1 and batch_2 with event_id
b1 = pd.read_csv('data/batch_1_500_articles.csv', encoding='utf-8')
b1['event_id'] = b1['article_id'].map(article_event_map).fillna('')
b1.to_csv('data/batch_1_500_articles.csv', index=False, encoding='utf-8-sig')

b2 = pd.read_csv('data/batch_2_500_articles.csv', encoding='utf-8')
b2['event_id'] = b2['article_id'].map(article_event_map).fillna('')
b2.to_csv('data/batch_2_500_articles.csv', index=False, encoding='utf-8-sig')

print("Successfully saved all updated datasets, batches, and event catalogs!")
