#!/usr/bin/env python3
"""
Query public Workday CXS, Greenhouse, Lever, and Ashby job boards (plus optional
Gemini B2B buying-signal & tech-stack extraction) via `micalj/ats-b2b-signals`.

Zero third-party dependencies (Python 3 standard library only).

Usage:
    export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"
    python3 examples/ats-workday-signals.py --company linear --max-jobs 10
    python3 examples/ats-workday-signals.py --keyword LLM --keyword Kubernetes --category ai_infra --max-jobs 20 --ai
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

ACTOR_ID = "micalj~ats-b2b-signals"
API_BASE = "https://api.apify.com/v2"
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}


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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch Workday, Greenhouse, Lever, and Ashby jobs + B2B tech signals via micalj/ats-b2b-signals."
    )
    parser.add_argument(
        "--company",
        action="append",
        dest="company_slugs",
        help="Explicit company ATS slug (repeatable, e.g. linear, stripe, nvidia). Omit to sweep the curated directory.",
    )
    parser.add_argument(
        "--workday-url",
        action="append",
        dest="workday_urls",
        help="Explicit public Workday career site URL (repeatable).",
    )
    parser.add_argument(
        "--category",
        choices=["all", "ai_infra", "devtools_saas", "fintech", "enterprise_workday"],
        default="all",
        help="Curated directory category when no explicit --company/--workday-url is set (default: all).",
    )
    parser.add_argument(
        "--max-companies",
        type=int,
        default=10,
        help="Max companies to sweep from curated directory, 1-100 (default: 10).",
    )
    parser.add_argument(
        "--ats",
        choices=["auto", "greenhouse", "lever", "ashby", "workday"],
        default="auto",
        help="Target ATS provider (default: auto).",
    )
    parser.add_argument(
        "--keyword",
        action="append",
        dest="keywords",
        help="Case-insensitive keyword pre-filter (repeatable, e.g. --keyword LLM --keyword Kubernetes).",
    )
    parser.add_argument(
        "--location",
        action="append",
        dest="locations",
        help="Case-insensitive location pre-filter (repeatable, e.g. --location 'San Francisco').",
    )
    parser.add_argument(
        "--remote-only",
        action="store_true",
        help="Pre-filter for remote/distributed roles only.",
    )
    parser.add_argument(
        "--since-days",
        type=int,
        help="Only include jobs published/updated within the last N days (1-365).",
    )
    parser.add_argument(
        "--max-jobs-per-company",
        type=int,
        default=10,
        help="Max jobs per company after pre-filtering, 1-200 (default: 10).",
    )
    parser.add_argument(
        "--max-jobs",
        type=int,
        default=25,
        help="Global cap on total jobs returned/billed, 1-500 (default: 25).",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="Enable Gemini B2B buying-signal & tech-stack extraction (+$4.00/1K; default: off for $1.00/1K raw jobs).",
    )
    parser.add_argument(
        "--out",
        help="Optional path to save full JSON dataset items.",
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

    has_explicit_targets = bool(args.company_slugs or args.workday_urls)
    run_input: dict = {
        "companySlugs": args.company_slugs or [],
        "workdayUrls": args.workday_urls or [],
        "useCuratedDirectory": not has_explicit_targets,
        "directoryCategory": args.category,
        "maxCompaniesFromDirectory": max(1, min(100, args.max_companies)),
        "atsType": args.ats,
        "keywords": args.keywords or [],
        "locationKeywords": args.locations or [],
        "remoteOnly": args.remote_only,
        "maxJobsPerCompany": max(1, min(200, args.max_jobs_per_company)),
        "maxTotalJobs": max(1, min(500, args.max_jobs)),
        "extractSignals": args.ai,
    }
    if args.since_days is not None:
        run_input["sinceDays"] = max(1, min(365, args.since_days))

    target_desc = (
        f"targets={args.company_slugs or args.workday_urls}"
        if has_explicit_targets
        else f"curated_directory={args.category}"
    )
    print(f"Running micalj/ats-b2b-signals ({target_desc}, maxTotalJobs={run_input['maxTotalJobs']}, extractSignals={args.ai})...")
    run, items = run_actor_and_fetch_items(token, run_input)

    usage_usd = run.get("usageTotalUsd")
    cost_str = f"${usage_usd:.6f}" if isinstance(usage_usd, (int, float)) else "n/a"
    print(f"Run {run['id']} {run['status']} | jobs={len(items)} | cost={cost_str}\n")

    for idx, job in enumerate(items, start=1):
        company = job.get("companySlug", "unknown")
        ats = job.get("atsType", "unknown")
        title = job.get("title", "Untitled")
        location = job.get("location") or "Unspecified"
        url = job.get("jobUrl") or ""
        print(f"{idx:2d}. [{company} | {ats}] {title} — {location}")
        if job.get("signalsExtracted"):
            tech = ", ".join(job.get("techStack") or []) or "none"
            ai_stack = ", ".join(job.get("aiStackMentioned") or []) or "none"
            signals = "; ".join(job.get("buyingSignals") or []) or "none"
            salary_min = job.get("salaryMinUsd")
            salary_max = job.get("salaryMaxUsd")
            salary_str = f"${salary_min:,}-${salary_max:,}" if salary_min and salary_max else "n/a"
            print(f"    Remote: {job.get('remotePolicy')} | Seniority: {job.get('seniorityLevel')} | Salary: {salary_str}")
            print(f"    Tech: {tech} | AI Stack: {ai_stack}")
            print(f"    Signals: {signals}")
        if url:
            print(f"    URL: {url}")

    if args.out:
        parent = os.path.dirname(os.path.abspath(args.out))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(items, fh, indent=2, ensure_ascii=False)
        print(f"\nSaved {len(items)} job records to {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
