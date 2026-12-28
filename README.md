# Apify B2B & AI Agent MCP Starter Kit

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-mical479-apify-b2b-mcp-starter-37220e55/badge.svg)](https://www.tensorblock.co/mcp/servers/github-mical479-apify-b2b-mcp-starter-37220e55)

Ready-to-run **Model Context Protocol (MCP)** configs, Python scripts, and Node.js examples for five lightweight, pay-per-event Apify Actors built for AI agents (Claude Desktop, Cursor, Windsurf), GTM/RevOps workflows, and product research.

Every Actor in this collection enforces **zero-charge guards on blocked or empty responses**, outputs **strict JSON schemas**, requires **zero login cookies**, and works out of the box over REST, SDKs, or Apify's hosted MCP server (`https://mcp.apify.com`).

## Included Tools & Transparent Pricing

| Use Case | Apify Actor | Primary PPE Price | Highlights |
| :--- | :--- | :--- | :--- |
| **App Store & Google Play Reviews Scraper + AI** | [`micalj/app-store-pain-points`](https://apify.com/micalj/app-store-pain-points) | **$0.20 / 1K reviews** | Apple App Store + Google Play in one run, 3D Opportunity Matrix, optional Gemini bug/feature pain-point report (`$0.05/report`) |
| **Workday & ATS Jobs Scraper — Greenhouse, Lever, Ashby** | [`micalj/ats-b2b-signals`](https://apify.com/micalj/ats-b2b-signals) | **$1.00 / 1K jobs** | Direct public ATS JSON APIs (no headless browser), built-in 188-company tech directory, optional AI tech-stack & buying signals (`+$4.00/1K`) |
| **Contact Details & Email Scraper — MX, Tech & AI** | [`micalj/website-contact-enricher`](https://apify.com/micalj/website-contact-enricher) | **$1.50 / 1K domains** | Fast HTTP + Cheerio crawl, free DNS MX deliverability check, 70+ tech-stack fingerprints, optional AI ICP & outreach icebreaker (`+$4.00/1K`) |
| **Audio & Podcast Transcriber — SRT & Speakers** | [`micalj/audio-podcast-ai-transcriber`](https://apify.com/micalj/audio-podcast-ai-transcriber) | **$0.008 / minute** | Speaker diarization included, SRT/VTT subtitles, Podcast RSS feeds + Google Drive / Dropbox links, optional AI summary pack |
| **SaaS Pricing Page & Competitor Plan Scraper** | [`micalj/saas-pricing-vision`](https://apify.com/micalj/saas-pricing-vision) | **$0.02 / page** | Playwright + Gemini Vision captures monthly/annual toggles, plan tiers, seat/usage limits, overages, and footnotes |

> **Tip:** New Apify accounts include **$5/month in free usage credits**, which is enough to run thousands of raw reviews, ATS job postings, or website contact enrichments.

---

## Quickstart 1: Connect via Apify MCP (Claude Desktop / Cursor / Windsurf)

Copy [`mcp/claude-desktop-config.json`](./mcp/claude-desktop-config.json) into your MCP client configuration and replace `YOUR_APIFY_API_TOKEN` with your Apify personal API token:

```json
{
  "mcpServers": {
    "apify-b2b-tools": {
      "url": "https://mcp.apify.com/?tools=micalj/ats-b2b-signals,micalj/app-store-pain-points,micalj/website-contact-enricher,micalj/audio-podcast-ai-transcriber,micalj/saas-pricing-vision",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_API_TOKEN"
      }
    }
  }
}
```

Once connected, you can prompt Claude or Cursor directly:
- *"Scan iOS and Android apps for 'habit tracker', grab 50 critical 1–3 star reviews from the top opportunity app, and summarize missing features."*
- *"Search the curated AI infrastructure directory on Workday, Greenhouse, Lever, and Ashby for remote roles mentioning Kubernetes and extract their tech stack."*
- *"Enrich `linear.app` and `vercel.com` with MX-verified emails, social links, and detected tech stack."*

### Sub-Second HTTP Standby Endpoints (Multi-Tenant Server Actors)

For ultra-low-latency synchronous API calls without cold starts, two Actors also expose live Apify Actor Standby HTTP endpoints (authenticate with `Authorization: Bearer YOUR_APIFY_API_TOKEN`):

- **Website Contact & Tech Stack Enricher**: `https://micalj--website-contact-enricher.apify.actor`
- **Workday & ATS B2B Job Signals**: `https://micalj--ats-b2b-signals.apify.actor`

---

## Quickstart 2: Schema-Calibrated Python & Node.js Snippets

Every field name below is verified directly against each Actor's live `input_schema.json`.

### Python (`apify-client`)

```bash
pip install apify-client
export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"
```

```python
import os
from apify_client import ApifyClient

client = ApifyClient(os.environ["APIFY_TOKEN"])

# 1. Scrape Apple App Store & Google Play reviews ($0.20/1K raw reviews)
run = client.actor("micalj/app-store-pain-points").call(run_input={
    "mode": "full_pipeline",            # "opportunity_scan" | "reviews_and_pain_points" | "full_pipeline"
    "store": "both",                    # "apple_app_store" | "google_play" | "both"
    "keywords": ["habit tracker"],
    "country": "us",
    "maxAppsPerKeyword": 5,
    "maxAppsToAnalyzeReviews": 1,
    "maxReviewsPerApp": 50,
    "criticalStarsOnly": False,
    "analyzePainPoints": False,         # Set True for Gemini bug/feature clusters ($0.05/report)
})
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    if item["recordType"] == "app_review":
        print(item["store"], item["appName"], item["rating"], item["reviewContent"][:100])

# 2. Query Workday, Greenhouse, Lever & Ashby jobs + B2B buying signals ($1.00/1K raw, +$4.00/1K AI)
run = client.actor("micalj/ats-b2b-signals").call(run_input={
    "useCuratedDirectory": True,
    "directoryCategory": "ai_infra",    # "all" | "ai_infra" | "devtools_saas" | "fintech" | "enterprise_workday"
    "maxCompaniesFromDirectory": 15,
    "atsType": "auto",                  # "auto" | "greenhouse" | "lever" | "ashby" | "workday"
    "keywords": ["LLM", "Kubernetes"],
    "maxJobsPerCompany": 10,
    "maxTotalJobs": 25,
    "extractSignals": True,             # Set False for $1.00/1K raw structured jobs only
})
for job in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(job["companySlug"], job["atsType"], job["title"], job.get("techStack"))
```

### Node.js 20+ (Native `fetch`, Zero Dependencies)

```js
const token = process.env.APIFY_TOKEN;

const res = await fetch(
  "https://api.apify.com/v2/acts/micalj~website-contact-enricher/run-sync-get-dataset-items",
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      domainsOrUrls: ["https://linear.app", "https://apify.com"],
      maxPagesPerDomain: 4,
      verifyEmailMx: true,
      detectTechStack: true,
      enrichWithAi: false,              // Set true for AI ICP + outreach icebreaker (+$4.00/1K)
      concurrency: 5,
    }),
  }
);

const items = await res.json();
for (const site of items) {
  console.log(site.domain, site.emailAddresses, site.techStack);
}
```

### Other Included Actors (Quick Schema Reference)

- **`micalj/audio-podcast-ai-transcriber`**:
  ```json
  {
    "podcastRssUrls": ["https://feeds.transistor.fm/syntax-tasty-web-development-treats"],
    "maxEpisodesPerFeed": 1,
    "maxFilesTotal": 3,
    "enableSpeakerLabels": true,
    "generateSubtitles": true,
    "generateAiSummaryPack": true,
    "languageHint": "auto"
  }
  ```
- **`micalj/saas-pricing-vision`**:
  ```json
  {
    "urls": ["https://linear.app/pricing", "https://vercel.com/pricing"],
    "toggleBillingCycle": true,
    "dismissCookieBanners": true,
    "navigationTimeoutSecs": 45
  }
  ```

---

## Quickstart 3: Run the Zero-Dependency Examples Locally

All three scripts in `examples/` use only built-in Python 3 / Node.js 20+ standard libraries — no `pip install` or `npm install` required.

```bash
export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"
```

### 1. Export App Store & Google Play Reviews to CSV (`$0.20/1K` raw mode by default)

```bash
python3 examples/app-store-reviews-to-csv.py \
  --keyword "habit tracker" \
  --store both \
  --max-apps 5 \
  --max-analyze 1 \
  --max-reviews 50 \
  --out out/habit-tracker-reviews.csv
```

Pass `--ai` to also generate Gemini structured bug/feature pain-point reports, or `--app-id 389801252 --store apple_app_store` to target specific apps directly.

### 2. Pull Workday, Greenhouse, Lever & Ashby Jobs (`$1.00/1K` raw mode by default)

```bash
# Target a specific company slug
python3 examples/ats-workday-signals.py --company linear --max-jobs 10

# Or sweep the built-in 188-company curated directory by keyword + AI buying signals
python3 examples/ats-workday-signals.py \
  --category ai_infra \
  --keyword LLM \
  --max-companies 15 \
  --max-jobs 25 \
  --ai
```

### 3. Batch-Enrich B2B Domains with MX-Verified Emails & Tech Stack (`$1.50/1K` raw mode by default)

```bash
node examples/contact-enrich-batch.mjs https://linear.app https://apify.com

# Enable optional Gemini AI company profile & outreach icebreaker (+$4.00/1K)
node examples/contact-enrich-batch.mjs --ai --out out/contacts.json https://linear.app
```

---

## Repository Layout

```text
.
├── LICENSE
├── README.md
├── mcp/
│   └── claude-desktop-config.json     # Apify hosted MCP config for all 5 Actors
└── examples/
    ├── app-store-reviews-to-csv.py    # Zero-dep Python 3 script -> UTF-8 BOM CSV
    ├── ats-workday-signals.py         # Zero-dep Python 3 script -> ATS jobs & signals
    └── contact-enrich-batch.mjs       # Zero-dep Node.js 20+ ESM script -> MX + tech stack
```

## License

[MIT](./LICENSE) — Copyright (c) 2026 Mical479.
