"""Transparent, domain-calibrated sentiment and topic classifier for data center discourse."""

from __future__ import annotations

import re

# Weighted domain terms: negative = resistance / complaint, positive = welcoming / support
RESISTANCE_TERMS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\b(moratoriums?|moratoria|permanent\s+ban|ban\s+data\s*cent(?:er|re)s?|banned|block(?:s|ed|ing)?|halts?|halted|halting|cancel(?:s|led|ed|ling)?|withdrawn|withdraws?|rejected|rejects?|denied|denies|voided|data\s*cent(?:er|re)\s+pause|\d+-(?:month|day|year)\s+(?:data\s*cent(?:er|re)\s+)?pause)\b", re.I), -0.75),
    (re.compile(r"\b(approv(?:e|ed|es|ing)|pass(?:ed|es|ing)?|enact(?:s|ed|ing)?|adopt(?:s|ed|ing)?|sign(?:s|ed|ing)?)\s+(?:a\s+|the\s+|new\s+)?(?:\d+-\w+\s+)?(?:data\s*cent(?:er|re)\s+)?(?:moratorium|ban|pause|freeze|curb|restriction|cap|rules?|regulations?|ordinance|guardrails?|limits?|tax)\b", re.I), -0.82),
    (re.compile(r"\b(rules?|regulations?|restrictions?|limits?|curbs?|ordinance|moratorium|ban|pause|cap|guardrails?)\b[^.?!;]{0,35}\b(approved|passed|enacted|adopted|signed|advanced)\b", re.I), -0.68),
    (re.compile(r"\b(pauses?|paused|pausing|suspends?|suspended|suspending|freezes?|frozen|freezing|curtails?|curtailed|curtailing)\b[^.?!;]{0,45}\b(data\s*cent(?:er|re)s?|grid|power|connections?|approvals?|applications?|construction|projects?|incentives?|tax\s+(?:breaks?|exemptions?|credits?))\b", re.I), -0.78),
    (re.compile(r"\b(lawsuits?|sued|suing|litigation|injunction|class[- ]action|court\s+challenge)\b", re.I), -0.65),
    (re.compile(r"\b(protest(?:s|ers|ing)?|rally|rallies|petition|backlash|outrage|pushback|fight(?:s|ing)?\s+back|oppos(?:e|ed|es|ition|ing)|stop\s+the\s+data\s*cent(?:er|re)|no\s+data\s*cent(?:er|re)|activists?|crackdown|rethink(?:s|ing)?|at\s+risk|under\s+fire)\b", re.I), -0.62),
    (re.compile(r"\b(noise|hum(?:ming)?|buzz(?:ing)?|loud|blackout\s+curtains?|light\s+pollution|glare|eyesore|unbearable|nuisance|sleep)\b", re.I), -0.58),
    (re.compile(r"\b(electric(?:ity)?\s+bills?|utility\s+bills?|rate\s+hikes?|bill\s+hikes?|price\s+hikes?|rate\s+increases?|ratepayer|skyrocket(?:s|ing)?|higher\s+bills?|power\s+bills?|grid\s+strain|grid\s+congestion|strain(?:s|ed|ing)?|overload(?:s|ed|ing)?|bottlenecks?|blackouts?|subsidiz(?:e|ing)|costly)\b", re.I), -0.55),
    (re.compile(r"\b(water\s+(?:usage|drain|shortage|crisis|depletion|contamination|stress)|aquifer|drought|millions\s+of\s+gallons|drying\s+up|pollut(?:e|es|ion|ing)|diesel\s+generators?|gas\s+turbines?|emissions)\b", re.I), -0.55),
    (re.compile(r"\b(farmland|sprawl|property\s+values?|destroying|ruining|secretive|nda|non[- ]disclosure|lack\s+of\s+transparency|loophole|tax\s+giveaway|corporate\s+welfare|clawback)\b", re.I), -0.50),
    (re.compile(r"\b(concerns?|concerned|worried|worries|fears?|warns?|warning|complaints?|frustrated|skeptic(?:al|ism)?|scrutiny|criticiz(?:e|ed|es|ing)|criticism|curbs?|restrict(?:s|ion|ions|ing)?|limits?|threaten(?:s|ed|ing)?)\b", re.I), -0.40),
]

WELCOMING_TERMS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\b(unanimously\s+approved|wins?\s+approval|greenlit|greenlights?|cleared|welcomed|welcomes|celebrated|breaks?\s+ground|groundbreaking|ribbon[- ]cutting)\b(?!\s+(?:a\s+|the\s+|new\s+)?(?:\d+-\w+\s+)?(?:data\s*cent(?:er|re)\s+)?(?:moratorium|ban|pause|freeze|curb|restriction|cap|rules?|regulations?|ordinance|tax))", re.I), 0.58),
    (re.compile(r"\b(approved|approves)\b(?!\s+(?:a\s+|the\s+|new\s+)?(?:\d+-\w+\s+)?(?:data\s*cent(?:er|re)\s+)?(?:moratorium|ban|pause|freeze|curb|restriction|cap|rules?|regulations?|ordinance|guardrails?|limits?|tax))", re.I), 0.48),
    (re.compile(r"\b(tax\s+revenue|school\s+funding|property\s+tax\s+boost|economic\s+boom|economic\s+development|windfall|millions\s+in\s+tax|budget\s+surplus)\b", re.I), 0.52),
    (re.compile(r"\b(new\s+jobs|high[- ]paying\s+jobs|construction\s+jobs|union\s+jobs|job\s+creation|workforce\s+training|community\s+benefit\s+agreement)\b", re.I), 0.50),
    (re.compile(r"\b(to\s+invest|invests?|investment\s+of|commits?)\s+\$?\d+(?:\.\d+)?\s*(?:m|million|b|billion)\b", re.I), 0.48),
    (re.compile(r"\b(tax\s+exemption|tax\s+break\s+approved|incentive\s+package|fast[- ]track(?:s|ed|ing)?|business[- ]friendly|pro[- ]growth|clean\s+energy\s+investment|nuclear\s+restart|solar\s+paired)\b", re.I), 0.42),
    (re.compile(r"\b(support(?:s|ed|ing|ive)?|favor(?:s|ed|able)?|opportunity|transformative|revitaliz(?:e|es|ing)|brownfield\s+redevelopment)\b", re.I), 0.34),
]

_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:can't|cannot|won't|wouldn't|shouldn't|don't|doesn't|didn't|isn't|aren't|not|no|never|without|against|oppose|opposes|opposed|ending|end|repeal|repeals|repealed|pause|pauses|paused|suspend|suspends|suspended|freeze|freezes|frozen|concerns?\s+(?:raised\s+)?(?:over|about)|criticism\s+(?:of|over)|debate\s+over|scrutiny\s+(?:of|over)|clawback\s+(?:of|on))\b",
    re.I,
)
_REGULATORY_SUBJECT_RE = re.compile(
    r"\b(?:rules?|regulations?|restrictions?|limits?|curbs?|ordinance|moratorium|ban|pause|cap|guardrails?|tariff|tax)\b",
    re.I,
)

TOPIC_PATTERNS: dict[str, re.Pattern[str]] = {
    "power_bills": re.compile(r"\b(electric(?:ity)?|power\s+bill|utility\s+bill|ratepayer|rate\s+hike|tariff|grid|megawatt|substation|transmission)\b", re.I),
    "water_usage": re.compile(r"\b(water|aquifer|cooling|drought|gallons|watershed|well|river)\b", re.I),
    "noise_light": re.compile(r"\b(noise|hum|buzz|decibel|light\s+pollution|glare|blackout\s+curtains?|generators?|sound)\b", re.I),
    "zoning_farmland": re.compile(r"\b(zoning|rezoning|farmland|rural|setback|land\s+use|annexation|parcel|property\s+values?)\b", re.I),
    "environmental": re.compile(r"\b(air\s+quality|diesel|turbine|emissions|climate|carbon|pollut|epa|environmental|ceqa)\b", re.I),
    "transparency_nda": re.compile(r"\b(nda|non[- ]disclosure|secret|foia|transparency|public\s+hearing|public\s+comment|shell\s+company)\b", re.I),
    "moratorium_ban": re.compile(r"\b(moratoriums?|moratoria|ban|pause|pauses|paused|halt|halts|halted|suspend|suspends|suspended|freeze|ballot\s+measure|referendum|lawsuit|sued)\b", re.I),
    "jobs_tax_revenue": re.compile(r"\b(tax\s+revenue|tax\s+break|tax\s+exemption|jobs|economic|school\s+funding|invest(?:s|ed|ing|ment)?|incentive)\b", re.I),
}


def _count_unnegated_welcoming(pat: re.Pattern[str], text: str) -> int:
    hits = 0
    for match in pat.finditer(text):
        prefix = text[max(0, match.start() - 42):match.start()]
        if _NEGATION_PREFIX_RE.search(prefix):
            continue
        matched_lower = match.group(0).lower()
        if matched_lower in ("approved", "approves", "cleared", "unanimously approved") and _REGULATORY_SUBJECT_RE.search(prefix):
            continue
        hits += 1
    return hits


def classify_text(title: str, snippet: str = "") -> tuple[float, str, list[str]]:
    """Score text in [-1.0, +1.0], assign label ('resistant'|'mixed'|'welcoming'), and extract topics."""
    combined = f"{title} . {title} . {snippet}".strip()  # Weight headline/title 2x with sentence boundary
    neg_sum = 0.0
    pos_sum = 0.0

    for pat, weight in RESISTANCE_TERMS:
        hits = len(pat.findall(combined))
        if hits:
            # Diminishing returns per pattern to prevent single-word saturation
            neg_sum += weight * min(hits, 2) * (0.75 if hits == 2 else 1.0)

    for pat, weight in WELCOMING_TERMS:
        hits = _count_unnegated_welcoming(pat, combined)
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
