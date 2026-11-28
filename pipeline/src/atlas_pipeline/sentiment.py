"""Transparent, domain-calibrated sentiment and topic classifier for data center discourse."""

from __future__ import annotations

import re

# Weighted domain terms: negative = resistance / complaint, positive = welcoming / support
RESISTANCE_TERMS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\b(moratorium|moratoria|permanent ban|ban data centers?|banned|block(?:ed|ing)?|halted|cancel(?:led|ed)?|withdrawn|rejected|denied|voided|data center pause|\d+-(?:month|day|year)\s+(?:data center\s+)?pause)\b", re.I), -0.75),
    (re.compile(r"\b(approv(?:e|ed|es|ing)\s+(?:a\s+|the\s+)?(?:\d+-\w+\s+)?(?:data center\s+)?(?:moratorium|ban|pause|curb|restriction|cap))\b", re.I), -0.85),
    (re.compile(r"\b(lawsuit|sued|suing|litigation|injunction|class[- ]action|court challenge)\b", re.I), -0.65),
    (re.compile(r"\b(protest(?:s|ers|ing)?|rally|petition|backlash|outrage|pushback|fight(?:ing)? back|oppos(?:e|ed|ition|ing)|stop the data center|no data center|activists?)\b", re.I), -0.62),
    (re.compile(r"\b(noise|hum(?:ming)?|buzz(?:ing)?|loud|blackout curtains?|light pollution|glare|eyesore|unbearable|nuisance|sleep)\b", re.I), -0.58),
    (re.compile(r"\b(electric(?:ity)? bills?|utility bills?|rate hikes?|ratepayer|skyrocket(?:ing)?|higher bills?|power bills?|grid strain|blackouts?|subsidiz(?:e|ing))\b", re.I), -0.55),
    (re.compile(r"\b(water (?:usage|drain|shortage|crisis|depletion|contamination)|aquifer|drought|millions of gallons|drying up|pollut(?:e|ion|ing)|diesel generators?|gas turbines?)\b", re.I), -0.55),
    (re.compile(r"\b(farmland|sprawl|property values?|destroying|ruining|secretive|nda|non[- ]disclosure|lack of transparency|loophole|tax giveaway|corporate welfare)\b", re.I), -0.50),
    (re.compile(r"\b(concerned|worried|complaints?|frustrated|skeptic(?:al|ism)|scrutiny|curbs?|restrict(?:ion|ions|ing)?)\b", re.I), -0.35),
]

WELCOMING_TERMS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\b(approved|unanimously approved|greenlit|cleared|welcomed|celebrated|breaks ground|groundbreaking|ribbon[- ]cutting)\b(?!\s+(?:a\s+|the\s+)?(?:\d+-\w+\s+)?(?:data center\s+)?(?:moratorium|ban|pause|curb|restriction|cap|tax))", re.I), 0.58),
    (re.compile(r"\b(tax revenue|school funding|property tax boost|economic boom|economic development|windfall|millions in tax|budget surplus)\b", re.I), 0.55),
    (re.compile(r"\b(new jobs|high[- ]paying jobs|construction jobs|union jobs|job creation|workforce training|community benefit agreement)\b", re.I), 0.52),
    (re.compile(r"\b(tax exemption|tax break approved|incentive package|fast[- ]track|business[- ]friendly|pro[- ]growth|clean energy investment|nuclear restart|solar paired)\b", re.I), 0.45),
    (re.compile(r"\b(support(?:s|ed|ing|ive)?|favor(?:s|ed|able)?|opportunity|transformative|revitaliz(?:e|ing)|brownfield redevelopment)\b", re.I), 0.35),
]

TOPIC_PATTERNS: dict[str, re.Pattern[str]] = {
    "power_bills": re.compile(r"\b(electric(?:ity)?|power bill|utility bill|ratepayer|rate hike|tariff|grid|megawatt|substation|transmission)\b", re.I),
    "water_usage": re.compile(r"\b(water|aquifer|cooling|drought|gallons|watershed|well|river)\b", re.I),
    "noise_light": re.compile(r"\b(noise|hum|buzz|decibel|light pollution|glare|blackout curtains?|generators?|sound)\b", re.I),
    "zoning_farmland": re.compile(r"\b(zoning|rezoning|farmland|rural|setback|land use|annexation|parcel|property values?)\b", re.I),
    "environmental": re.compile(r"\b(air quality|diesel|turbine|emissions|climate|carbon|pollut|epa|environmental|ceqa)\b", re.I),
    "transparency_nda": re.compile(r"\b(nda|non[- ]disclosure|secret|foia|transparency|public hearing|public comment|shell company)\b", re.I),
    "moratorium_ban": re.compile(r"\b(moratorium|moratoria|ban|pause|ballot measure|referendum|lawsuit|sued)\b", re.I),
    "jobs_tax_revenue": re.compile(r"\b(tax revenue|tax break|tax exemption|jobs|economic|school funding|investment|incentive)\b", re.I),
}


def classify_text(title: str, snippet: str = "") -> tuple[float, str, list[str]]:
    """Score text in [-1.0, +1.0], assign label ('resistant'|'mixed'|'welcoming'), and extract topics."""
    combined = f"{title} {title} {snippet}".strip()  # Weight headline/title 2x
    neg_sum = 0.0
    pos_sum = 0.0

    for pat, weight in RESISTANCE_TERMS:
        hits = len(pat.findall(combined))
        if hits:
            # Diminishing returns per pattern to prevent single-word saturation
            neg_sum += weight * min(hits, 2) * (0.75 if hits == 2 else 1.0)

    for pat, weight in WELCOMING_TERMS:
        hits = len(pat.findall(combined))
        if hits:
            pos_sum += weight * min(hits, 2) * (0.75 if hits == 2 else 1.0)

    raw = pos_sum + neg_sum
    # Smooth soft-clip into [-1.0, +1.0]
    if raw == 0.0:
        score = 0.0
    else:
        score = max(-1.0, min(1.0, raw / (1.0 + 0.55 * abs(raw))))
    score = round(score, 3)

    if score <= -0.18:
        label = "resistant"
    elif score >= 0.18:
        label = "welcoming"
    else:
        label = "mixed"

    topics = [topic for topic, pat in TOPIC_PATTERNS.items() if pat.search(combined)]
    if not topics:
        topics = ["general"]

    return score, label, topics[:5]
