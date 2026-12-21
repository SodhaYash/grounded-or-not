#!/usr/bin/env python3
"""Deterministic, standard-library checker for claims grounded in reference text."""
import argparse
import json
import math
import re
import sys
from pathlib import Path

STOPWORDS = set("a an and are as at be been being but by for from had has have he her hers him his i if in into is it its may me my of on or our ours she that the their them they this to was we were will with you your".split())
NEGATIONS = {"not", "no", "never", "non", "none", "neither", "nor", "cannot", "without", "unable"}
REQUIRED = re.compile(r"\b(?:must|only|required|requires|requirements?|never|cannot|may\s+not|mandatory|prohibited)\b", re.I)
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*\s*%?")
SYNONYMS = {"cost": "price", "costs": "price", "fee": "price", "fees": "price", "cancel": "cancel", "cancellation": "cancel", "refund": "refund", "refundable": "refund", "pay": "pay", "payment": "pay", "paid": "pay", "subscribe": "subscribe", "subscription": "subscribe", "delete": "delete", "deleted": "delete", "expire": "expire", "expiry": "expire", "expired": "expire", "upload": "upload", "share": "share", "shared": "share", "recover": "recover", "recoverable": "recover", "respond": "respond", "response": "respond", "receive": "receive", "received": "receive", "include": "include", "includes": "include", "require": "require", "required": "require", "requires": "require", "available": "available", "availability": "available", "dedicated": "dedicated", "separate": "separate"}
CONTRACTIONS = {"can't": "cannot", "won't": "will not", "n't": " not", "'re": " are", "'ve": " have", "'ll": " will", "'d": " would", "'m": " am", "'s": " is"}


def normalize_text(text):
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "−": "-"}))
    for suffix, expansion in CONTRACTIONS.items():
        text = re.sub(re.escape(suffix) + r"\b", expansion, text, flags=re.I)
    return text


def tokenize(text):
    return re.findall(r"[a-z]+", re.sub(r"[-/]", " ", normalize_text(text).lower()))


def stem(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            if suffix == "s" and word.endswith("ss"):
                continue
            return word[:-len(suffix)]
    return word


def content_terms(text):
    return {SYNONYMS.get(stem(w), stem(w)) for w in tokenize(text) if w not in STOPWORDS and w not in NEGATIONS}


def number_set(text):
    values = set()
    for match in NUMBER_RE.findall(normalize_text(text)):
        value = match.replace(" ", "").rstrip("%")
        value = value.replace(",", "")
        try:
            value = format(float(value), "g")
        except ValueError:
            pass
        values.add(value + ("%" if match.rstrip().endswith("%") else ""))
    return values


def split_sentences(text):
    text = re.sub(r"(?m)^\s*#{1,6}.*$", "", text)
    text = re.sub(r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", text)
    return [part.strip() for block in text.splitlines() if block.strip() for part in re.split(r"(?<=[.!?])\s+", block) if part.strip()]


def split_claims(text):
    return [part.strip() for sentence in split_sentences(text) for part in re.split(r";|,\s+(?:and|but)\s+", sentence) if part.strip()]


def check_grounding(reference_text, answer_text):
    refs = split_sentences(reference_text)
    if not any(s.strip() for s in refs):
        raise ValueError("reference text is empty")
    claims = split_claims(answer_text)
    ref_terms = [content_terms(r) for r in refs]
    all_numbers = set().union(*(number_set(r) for r in refs))
    results = []
    for claim in claims:
        ct, cn = content_terms(claim), number_set(claim)
        ranked = [(len(ct & rt) + 1.5 * len(cn & number_set(r)), -len(r), r, ct & rt) for r, rt in zip(refs, ref_terms)]
        score, _, evidence, matched = max(ranked, default=(0, 0, "", set()))
        if score == 0: evidence = ""
        coverage = len(matched) / len(ct) if ct else 0
        missing_numbers = cn - all_numbers
        opposite = next((r for r, rt in zip(refs, ref_terms) if len(ct & rt) >= max(2, math.ceil(.5 * len(ct))) and bool(set(tokenize(claim)) & NEGATIONS) != bool(set(tokenize(r)) & NEGATIONS)), None)
        number_conflict = next((r for r, rt in sorted(zip(refs, ref_terms), key=lambda x: len(ct & x[1]) / max(1, len(ct)), reverse=True) if missing_numbers and number_set(r) - cn and len(ct & rt) / max(1, len(ct)) >= .6), None)
        if opposite or number_conflict:
            verdict, evidence, reason = "contradicted", opposite or number_conflict, "number mismatch" if number_conflict else "opposite negation in reference"
        elif missing_numbers:
            verdict, reason = "unsupported", "number(s) not found in reference"
        elif coverage >= .9:
            verdict, reason = "supported", "content terms match the reference"
        elif coverage >= .5:
            verdict, reason = "partial", "some content terms are missing"
        else:
            verdict, reason = "unsupported", "off-topic" if not matched else "insufficient reference coverage"
        if verdict == "unsupported":
            evidence = ""
        results.append(dict(claim=claim, verdict=verdict, coverage=round(coverage, 3), matched_terms=sorted(matched), missing_terms=sorted(ct - matched), evidence=[evidence] if evidence else [], reason=reason))
    # Required facts are checked against all answer claims below.

    facts = [r for r in refs if REQUIRED.search(r)]
    answer_terms, answer_numbers = content_terms(answer_text), number_set(answer_text)
    missing = []
    for fact in facts:
        ft, fn = content_terms(fact), number_set(fact)
        denominator = len(ft) + len(fn)
        coverage = (len(ft & answer_terms) + len(fn & answer_numbers)) / denominator if denominator else 1
        if coverage < .6:
            missing.append(dict(fact=fact, coverage=round(coverage, 3), missing_terms=sorted(ft - answer_terms) + sorted(fn - answer_numbers)))
    summary = {v: sum(c["verdict"] == v for c in results) for v in ("supported", "partial", "unsupported", "contradicted")}
    return dict(claims=results, summary=summary, required_fact_count=len(facts), missing_required_facts=missing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("answer")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        reference = Path(args.reference).read_text(encoding="utf-8")
        answer = Path(args.answer).read_text(encoding="utf-8")
        result = check_grounding(reference, answer)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for claim in result["claims"]:
            print(f"{claim['verdict'].upper()} ({claim['coverage']:.0%}) {claim['claim']}")
            for evidence in claim["evidence"]:
                print(f"  Evidence: {evidence}")
            print(f"  {claim['reason']}")
            if claim["missing_terms"]: print(f"  missing: {', '.join(claim['missing_terms'])}")
        print(f"\nSummary: {result['summary']}")
        print(f"Required facts: {result['required_fact_count']}; missing: {len(result['missing_required_facts'])}")
        for fact in result["missing_required_facts"]:
            print(f"  Missing ({fact['coverage']:.0%}): {fact['fact']}; terms: {', '.join(fact['missing_terms'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
