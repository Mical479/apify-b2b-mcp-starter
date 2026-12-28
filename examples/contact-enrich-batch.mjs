#!/usr/bin/env node
/**
 * Batch-enrich B2B company domains with verified emails (DNS MX check), social
 * links, 70+ tech-stack fingerprints, and optional Gemini AI company profiles
 * via `micalj/website-contact-enricher`.
 *
 * Zero npm dependencies (requires Node.js 20+ with built-in fetch).
 *
 * Usage:
 *   export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"
 *   node examples/contact-enrich-batch.mjs linear.app apify.com
 *   node examples/contact-enrich-batch.mjs --ai --max-pages 4 --out out/contacts.json https://linear.app
 */

import fs from "node:fs";
import path from "node:path";

const ACTOR_ID = "micalj~website-contact-enricher";
const API_BASE = "https://api.apify.com/v2";
const TERMINAL_STATUSES = new Set(["SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"]);

function parseArgs(argv) {
  const opts = {
    domainsOrUrls: [],
    maxPagesPerDomain: 4,
    verifyEmailMx: true,
    detectTechStack: true,
    enrichWithAi: false,
    concurrency: 5,
    out: null,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--max-pages") {
      opts.maxPagesPerDomain = Math.max(1, Math.min(10, Number(argv[++i]) || 4));
    } else if (arg === "--concurrency") {
      opts.concurrency = Math.max(1, Math.min(15, Number(argv[++i]) || 5));
    } else if (arg === "--no-mx") {
      opts.verifyEmailMx = false;
    } else if (arg === "--no-tech") {
      opts.detectTechStack = false;
    } else if (arg === "--ai") {
      opts.enrichWithAi = true;
    } else if (arg === "--out") {
      opts.out = argv[++i] || null;
    } else if (arg === "-h" || arg === "--help") {
      console.log(
        [
          "Usage: node examples/contact-enrich-batch.mjs [options] [domain1 domain2 ...]",
          "",
          "Options:",
          "  --max-pages <1-10>     Max pages crawled per domain (default: 4)",
          "  --concurrency <1-15>   Parallel domains (default: 5)",
          "  --no-mx                Skip DNS MX verification",
          "  --no-tech              Skip 70+ tech-stack fingerprinting",
          "  --ai                   Enable Gemini AI company enrichment (+$4.00/1K; default: off for $1.50/1K raw crawl)",
          "  --out <file.json>      Save full JSON results to file",
        ].join("\n")
      );
      process.exit(0);
    } else if (!arg.startsWith("-")) {
      opts.domainsOrUrls.push(arg);
    } else {
      throw new Error(`Unknown flag: ${arg}`);
    }
  }

  if (opts.domainsOrUrls.length === 0) {
    opts.domainsOrUrls = ["https://linear.app", "https://apify.com"];
  }
  return opts;
}

async function apiRequest(method, endpoint, token, payload = undefined) {
  const headers = {
    Authorization: `Bearer ${token}`,
    Accept: "application/json",
  };
  let body;
  if (payload !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(payload);
  }

  const res = await fetch(`${API_BASE}${endpoint}`, { method, headers, body });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Apify API HTTP ${res.status} on ${method} ${endpoint}: ${text}`);
  }
  return res.json();
}

async function runActorAndFetchItems(token, runInput, pollTimeoutMs = 300_000) {
  const started = await apiRequest(
    "POST",
    `/acts/${ACTOR_ID}/runs?waitForFinish=120`,
    token,
    runInput
  );
  let run = started.data;
  const deadline = Date.now() + pollTimeoutMs;

  while (!TERMINAL_STATUSES.has(run.status)) {
    if (Date.now() > deadline) {
      throw new Error(`Run ${run.id} timed out after ${pollTimeoutMs / 1000}s (last status: ${run.status})`);
    }
    await new Promise((resolve) => setTimeout(resolve, 3000));
    run = (await apiRequest("GET", `/actor-runs/${run.id}`, token)).data;
  }

  if (run.status !== "SUCCEEDED") {
    throw new Error(`Actor run ${run.id} ended with status=${run.status}`);
  }

  const items = await apiRequest(
    "GET",
    `/datasets/${run.defaultDatasetId}/items?clean=true&format=json`,
    token
  );
  return { run, items };
}

function formatSocialLinks(socialLinks) {
  if (!socialLinks || typeof socialLinks !== "object") return "none";
  const entries = Object.entries(socialLinks)
    .flatMap(([network, val]) => {
      if (Array.isArray(val) && val.length > 0) return [`${network}: ${val[0]}`];
      if (typeof val === "string" && val) return [`${network}: ${val}`];
      return [];
    });
  return entries.length > 0 ? entries.join(" | ") : "none";
}

async function main() {
  const token = (process.env.APIFY_TOKEN || "").trim();
  if (!token || token === "YOUR_APIFY_API_TOKEN") {
    console.error('Error: Set APIFY_TOKEN in your environment first.\nExample: export APIFY_TOKEN="YOUR_APIFY_API_TOKEN"');
    process.exit(1);
  }

  const opts = parseArgs(process.argv.slice(2));
  const runInput = {
    domainsOrUrls: opts.domainsOrUrls,
    maxPagesPerDomain: opts.maxPagesPerDomain,
    verifyEmailMx: opts.verifyEmailMx,
    detectTechStack: opts.detectTechStack,
    enrichWithAi: opts.enrichWithAi,
    concurrency: opts.concurrency,
  };

  console.log(
    `Running micalj/website-contact-enricher for ${runInput.domainsOrUrls.length} domain(s) (enrichWithAi=${runInput.enrichWithAi})...`
  );
  const { run, items } = await runActorAndFetchItems(token, runInput);

  const costStr = typeof run.usageTotalUsd === "number" ? `$${run.usageTotalUsd.toFixed(6)}` : "n/a";
  console.log(`Run ${run.id} ${run.status} | domains=${items.length} | cost=${costStr}\n`);

  for (const item of items) {
    const emails = Array.isArray(item.emailAddresses) ? item.emailAddresses : [];
    const tech = Array.isArray(item.techStack) ? item.techStack : [];
    const forms = Array.isArray(item.contactFormUrls) ? item.contactFormUrls : [];

    console.log(`=== ${item.domain || item.input} (HTTP ${item.httpStatus ?? "n/a"}, pages=${item.pagesCrawled ?? 0}) ===`);
    console.log(`  Emails (${emails.length}, MX-valid: ${item.validEmailCount ?? 0}): ${emails.join(", ") || "none"}`);
    console.log(`  Socials (${item.socialLinkCount ?? 0}): ${formatSocialLinks(item.socialLinks)}`);
    console.log(`  Contact forms: ${forms.slice(0, 3).join(", ") || "none"}`);
    console.log(`  Tech stack (${tech.length}): ${tech.join(", ") || "none"}`);
    if (item.aiEnriched) {
      console.log(`  AI Profile: ${item.companyName || "n/a"} | ${item.businessModel || "n/a"} | ${item.industry || "n/a"}`);
      if (item.oneLineSummary) console.log(`  Summary: ${item.oneLineSummary}`);
      if (item.outreachIcebreaker) console.log(`  Icebreaker: ${item.outreachIcebreaker}`);
    }
    console.log("");
  }

  if (opts.out) {
    const dir = path.dirname(path.resolve(opts.out));
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(opts.out, JSON.stringify(items, null, 2), "utf8");
    console.log(`Saved ${items.length} enriched domain record(s) to ${opts.out}`);
  }
}

main().catch((err) => {
  console.error(err.message || err);
  process.exit(1);
});
