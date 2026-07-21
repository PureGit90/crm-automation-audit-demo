# CRM Automation Audit — Working Demo

## What This Does
Upload a CRM contact export and an n8n/Zapier execution log — the app finds duplicate
contacts, stale leads, leads with no assigned owner, and silently-failing automation runs,
then hands back a severity-ranked audit plus a corrected n8n workflow ready to import.

## How It Works
Upload CRM export + automation log → dedupe/stale/orphan detection + failed-execution
parsing → Claude-generated executive summary (mock fallback if no API key) → dashboard with
downloadable priority follow-up list and a fixed workflow JSON.

## Quick Start
```bash
pip install -r requirements.txt
streamlit run app.py
```
Check "Use sample data" in the sidebar (on by default) to see the audit run against the
included sample CRM export and n8n execution log — no setup required.

## Configuration
- `ANTHROPIC_API_KEY` (optional) — set this env var for a live Claude-written executive
  summary. Without it, the app shows a realistic mock summary built from the same audit
  numbers.

## Demo Limitations
- This is an MVP demo built against sample data — production version would connect live to
  HubSpot's API and the client's actual n8n instance instead of file uploads.
- Duplicate detection here is exact-match on email; production would add fuzzy name/phone
  matching.
- Stale-lead threshold (14 days) and the specific failure pattern shown are illustrative —
  the real audit would be tuned to the client's actual pipeline stages and workflow list.
