#!/usr/bin/env python3
"""
Scrape Apple App Store & Google Play reviews (plus optional 3D opportunity scores
and Gemini AI pain-point reports) via `micalj/app-store-pain-points` and export
results to a clean UTF-8 BOM CSV file.

Zero third-party dependencies (Python 3 standard library only).

Usage:
    export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"
    python3 examples/app-store-reviews-to-csv.py --keyword "habit tracker" --store both --max-apps 5 --max-reviews 50 --out reviews.csv
    python3 examples/app-store-reviews-to-csv.py --app-id 389801252 --store apple_app_store --max-reviews 30 --critical-only --ai
"""

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ACTOR_ID = "micalj~app-store-pain-points"
API_BASE = "https://api.apify.com/v2"
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}

REVIEW_COLUMNS = [
    "store",
    "appId",
    "appName",
    "reviewId",
    "author",
    "rating",
    "reviewTitle",
    "reviewContent",
    "reviewVersion",
    "publishedAt",
    "voteSum",
    "appUrl",
    "scrapedAt",
]

OPPORTUNITY_COLUMNS = [
    "store",
    "appId",
    "appName",
    "keyword",
    "developer",
    "category",
    "price",
    "currency",
    "averageRating",
    "ratingCount",
    "currentVersion",
    "lastUpdatedAt",
    "daysSinceLastUpdate",
    "opportunityTag",
    "opportunityScore",
    "appUrl",
    "scrapedAt",
]


def api_request(method: str, path: str, token: str, payload: dict | None = None, timeout: int = 150):
    url = f"{API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Apify API HTTP {exc.code} on {method} {path}: {body}") from exc


def run_actor_and_fetch_items(token: str, run_input: dict, poll_timeout: int = 300):
    start_resp = api_request(
        "POST",
        f"/acts/{ACTOR_ID}/runs?waitForFinish=120",
        token,
        payload=run_input,
    )
    run = start_resp["data"]
    run_id = run["id"]
    status = run["status"]
    deadline = time.time() + poll_timeout

    while status not in TERMINAL_STATUSES:
        if time.time() > deadline:
            raise TimeoutError(f"Run {run_id} did not finish within {poll_timeout}s (last status: {status})")
        time.sleep(3)
        run = api_request("GET", f"/actor-runs/{run_id}", token)["data"]
        status = run["status"]

    if status != "SUCCEEDED":
        raise RuntimeError(f"Actor run {run_id} ended with status={status}")

    dataset_id = run["defaultDatasetId"]
    items = api_request(
        "GET",
        f"/datasets/{dataset_id}/items?clean=true&format=json",
        token,
    )
    return run, items


def write_csv(path: str, rows: list[dict], columns: list[str]) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in columns})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape App Store & Google Play reviews via micalj/app-store-pain-points and export to CSV."
    )
    parser.add_argument(
        "--keyword",
        action="append",
        dest="keywords",
        help="Search keyword (repeatable). Defaults to 'habit tracker' if no --app-id is supplied.",
    )
    parser.add_argument(
        "--app-id",
        action="append",
        dest="app_ids",
        help="Direct Apple numeric trackId (e.g. 389801252) or Google Play package ID (e.g. com.todoist).",
    )
    parser.add_argument(
        "--mode",
        choices=["opportunity_scan", "reviews_and_pain_points", "full_pipeline"],
        help="Pipeline mode (defaults to reviews_and_pain_points when only --app-id is given, else full_pipeline).",
    )
    parser.add_argument(
        "--store",
        choices=["apple_app_store", "google_play", "both"],
        default="both",
        help="Target store platform (default: both).",
    )
    parser.add_argument(
        "--country",
        default="us",
        help="2-letter ISO store country code (default: us).",
    )
    parser.add_argument(
        "--max-apps",
        type=int,
        default=5,
        help="Max apps to scan per keyword per store, 1-200 (default: 5).",
    )
    parser.add_argument(
        "--max-analyze",
        type=int,
        default=1,
        help="In full_pipeline mode, top-ranked apps selected for review scraping, 1-10 (default: 1).",
    )
    parser.add_argument(
        "--max-reviews",
        type=int,
        default=50,
        help="Max user reviews to fetch per analyzed app, 10-500 (default: 50).",
    )
    parser.add_argument(
        "--critical-only",
        action="store_true",
        help="Only output 1-3 star critical reviews (criticalStarsOnly=true).",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="Enable Gemini AI pain-point & feature-request clustering ($0.05/report; default: off for $0.20/1K raw reviews).",
    )
    parser.add_argument(
        "--out",
        default="app-store-reviews.csv",
        help="Output CSV file path (default: app-store-reviews.csv).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token or token == "YOUR_APIFY_API_TOKEN":
        print(
            "Error: Set APIFY_TOKEN in your environment first.\n"
            'Example: export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"',
            file=sys.stderr,
        )
        return 1

    keywords = args.keywords or ([] if args.app_ids else ["habit tracker"])
    mode = args.mode
    if not mode:
        mode = "reviews_and_pain_points" if (args.app_ids and not args.keywords) else "full_pipeline"

    run_input: dict = {
        "mode": mode,
        "store": args.store,
        "country": args.country,
        "maxAppsPerKeyword": max(1, min(200, args.max_apps)),
        "maxAppsToAnalyzeReviews": max(1, min(10, args.max_analyze)),
        "maxReviewsPerApp": max(10, min(500, args.max_reviews)),
        "criticalStarsOnly": args.critical_only,
        "analyzePainPoints": args.ai,
    }
    if keywords:
        run_input["keywords"] = keywords
    if args.app_ids:
        run_input["appIds"] = args.app_ids

    print(f"Running micalj/app-store-pain-points (mode={mode}, store={args.store}, analyzePainPoints={args.ai})...")
    run, items = run_actor_and_fetch_items(token, run_input)

    reviews = [item for item in items if item.get("recordType") == "app_review"]
    opportunities = [item for item in items if item.get("recordType") == "app_opportunity"]
    reports = [item for item in items if item.get("recordType") == "pain_point_report"]

    usage_usd = run.get("usageTotalUsd")
    cost_str = f"${usage_usd:.6f}" if isinstance(usage_usd, (int, float)) else "n/a"
    print(
        f"Run {run['id']} {run['status']} | total_items={len(items)} "
        f"(opportunities={len(opportunities)}, reviews={len(reviews)}, ai_reports={len(reports)}) | cost={cost_str}"
    )

    if reviews:
        write_csv(args.out, reviews, REVIEW_COLUMNS)
        print(f"Exported {len(reviews)} review rows to {args.out}")
        sample = reviews[0]
        snippet = (sample.get("reviewContent") or "").replace("\n", " ")[:120]
        print(f"Sample review: [{sample.get('store')}] {sample.get('appName')} ({sample.get('rating')}*) - {snippet}")
    elif opportunities:
        write_csv(args.out, opportunities, OPPORTUNITY_COLUMNS)
        print(f"Exported {len(opportunities)} opportunity rows to {args.out}")
    else:
        print("No review or opportunity items returned; CSV not written.")

    for report in reports:
        brief = (report.get("productOpportunityBrief") or "").strip()
        print(f"AI Pain-Point Brief ({report.get('appName')}): {brief[:200]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
