"""Experimental page relevance model trained by benchmarks/train_page_ranker.mjs."""
from collections import Counter
from pathlib import Path
import json
import math
import re

MODEL = json.loads(Path(__file__).with_name("page_ranker.json").read_text(encoding="utf-8"))
STOP = set("the of and at for in a to with what is".split())

def tokens(text):
    return [t for t in re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower()) if t not in STOP]

def page_scores(question, pages):
    query = list(dict.fromkeys(tokens(question)))
    words = [tokens(p["text"]) for p in pages]
    counts = Counter(t for row in words for t in set(row))
    weights = [math.log(1 + (len(pages) + 1) / (1 + counts[t])) for t in query]
    pairs = [f"{query[i]} {query[i+1]}" for i in range(len(query)-1)]
    scores = {}
    for page, row in zip(pages, words):
        present = set(row)
        matched = sum(w for t, w in zip(query, weights) if t in present)
        normalized = " ".join(row)
        features = [1, matched / (sum(weights) or 1),
                    sum(t in present for t in query) / (len(query) or 1),
                    sum(p in normalized for p in pairs) / (len(pairs) or 1),
                    min(1, matched / 12), min(1, len(row) / 1000)]
        z = sum(a*b for a,b in zip(features, MODEL["weights"]))
        scores[page["page_number"]] = 1 / (1 + math.exp(-max(-50, min(50, z))))
    return scores
