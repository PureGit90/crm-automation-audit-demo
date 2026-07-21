# Workflow — CRM Automation Audit

```mermaid
graph LR
    A[Trigger: CRM export + n8n execution log uploaded] --> B[Input: contacts CSV, automation run log JSON]
    B --> C1[Process: dedupe contacts by email]
    B --> C2[Process: flag stale New Lead records >14d idle]
    B --> C3[Process: flag leads with no owner assigned]
    B --> C4[Process: parse n8n log for silent node failures]
    C1 --> D[Output: severity-ranked audit dashboard]
    C2 --> D
    C3 --> D
    C4 --> D
    D --> E1[Output: downloadable priority follow-up CSV]
    D --> E2[Output: downloadable fixed_workflow.json]
    E1 --> F[Verify: orphaned-lead count drops to 0 after re-routing]
    E2 --> F
```

## What the audit catches in the sample data

1. **Silent automation failure** — the `New Lead Router` n8n workflow has been failing at the
   "Assign Owner" step in 5 of 6 recent executions, but reports `success` because the failing
   node has `continueOnFail` enabled. Root cause: a HubSpot webhook field rename
   (`contact_owner` → `hubspot_owner_id`) that the n8n Set node was never updated to match.
2. **Orphaned leads** — every lead touched by the broken run has no `owner` value, meaning it
   was captured but never routed to a rep.
3. **Duplicate contacts** — the same person submitted the web form twice under slightly
   different name casing, creating two contact records with split activity history.
4. **Stale leads** — leads sitting in "New Lead" stage with zero activity past the 14-day
   threshold.

## The fix

`fixed_workflow.json` corrects the field mapping and replaces the silent `continueOnFail`
with an explicit error branch that posts to `#automation-alerts` on Slack — so the next time
a payload field changes, someone finds out the same day instead of weeks later.
