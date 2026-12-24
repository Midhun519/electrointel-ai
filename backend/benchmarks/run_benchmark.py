"""Run datasheet retrieval checks against an ElectroIntel API deployment."""

import argparse
import json
from pathlib import Path

import httpx


DEFAULT_CASES = Path(__file__).with_name("csd18540q5b.json")


def ask(base_url: str, document_id: str, question: str, timeout: int) -> dict:
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/documents/{document_id}/ask",
        json={"question": question},
        headers={"User-Agent": "ElectroIntel-Retrieval-Benchmark/1.0"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="ElectroIntel origin, e.g. https://electrointel.vercel.app")
    parser.add_argument("--document-id", help="Default document ID for cases without a document key")
    parser.add_argument("--document", action="append", default=[], metavar="KEY=ID", help="Document ID for a keyed benchmark document; repeat as needed")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--timeout", type=int, default=90, help="Per-question request timeout in seconds")
    args = parser.parse_args()

    benchmark = json.loads(args.cases.read_text(encoding="utf-8"))
    top_k = benchmark.get("top_k", 3)
    document_ids = {}
    for binding in args.document:
        key, separator, document_id = binding.partition("=")
        if not separator or not key or not document_id:
            parser.error(f"Invalid --document {binding!r}; expected KEY=ID")
        document_ids[key] = document_id
    passed = 0
    by_document = {}
    for case in benchmark["cases"]:
        document_key = case.get("document")
        document_id = document_ids.get(document_key, args.document_id)
        if not document_id:
            print(f"ERROR {case['id']}: no document ID supplied for {document_key or 'default'}")
            continue
        try:
            result = ask(args.base_url, document_id, case["question"], args.timeout)
        except Exception as error:
            print(f"ERROR {case['id']}: {type(error).__name__}: {error}")
            continue
        evidence = result.get("evidence", [])
        top = evidence[:top_k]
        expected_pages = set(case["expected_pages"])
        hit = any(item["page"] in expected_pages for item in top)
        expected_terms = [term.casefold() for term in case.get("expected_terms", [])]
        term_hit = any(
            item["page"] in expected_pages
            and all(term in item["excerpt"].casefold() for term in expected_terms)
            for item in top
        ) if expected_terms else hit
        passed += int(hit and term_hit)
        group = by_document.setdefault(document_key or "default", {"passed": 0, "total": 0})
        group["passed"] += int(hit and term_hit)
        group["total"] += 1
        status = "PASS" if hit and term_hit else "MISS"
        pages = ", ".join(str(item["page"]) for item in top) or "none"
        print(f"{status} {case['id']}: expected {sorted(expected_pages)}, top-{top_k} pages {pages}")
        if not term_hit and expected_terms:
            print(f"  expected evidence terms: {', '.join(expected_terms)}")

    total = len(benchmark["cases"])
    print(f"Recall@{top_k}: {passed}/{total} ({passed / total:.0%})")
    for key, counts in by_document.items():
        print(f"  {key}: {counts['passed']}/{counts['total']}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
