import json
import os
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

st.set_page_config(page_title="CRM Automation Audit", page_icon="🔍", layout="wide")

STALE_LEAD_DAYS = 14


def load_contacts(file) -> pd.DataFrame:
    df = pd.read_csv(file, parse_dates=["created_date", "last_activity_date"])
    return df


def load_execution_log(file) -> list:
    return json.load(file)


def find_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    dupes = df[df.duplicated(subset="email", keep=False)].sort_values("email")
    return dupes


def find_stale_leads(df: pd.DataFrame, as_of: datetime) -> pd.DataFrame:
    cutoff = as_of - timedelta(days=STALE_LEAD_DAYS)
    stale = df[
        (df["pipeline_stage"] == "New Lead")
        & (df["last_activity_date"] <= cutoff)
    ]
    return stale


def find_orphaned_leads(df: pd.DataFrame) -> pd.DataFrame:
    orphaned = df[df["owner"].isna() | (df["owner"].astype(str).str.strip() == "")]
    return orphaned


def analyze_automation_failures(log: list) -> dict:
    failures = []
    for execution in log:
        for node in execution["nodes"]:
            if node["status"] == "error":
                failures.append(
                    {
                        "execution_id": execution["execution_id"],
                        "workflow": execution["workflow_name"],
                        "started_at": execution["started_at"],
                        "node": node["node"],
                        "error": node.get("error", ""),
                    }
                )
    total = len(log)
    failed = len({f["execution_id"] for f in failures})
    return {
        "failures": failures,
        "total_executions": total,
        "failed_executions": failed,
        "silent_failure_rate": round(failed / total * 100, 1) if total else 0,
    }


def _mock_summary(stats: dict) -> str:
    return (
        f"**Executive Summary (mock — no ANTHROPIC_API_KEY set)**\n\n"
        f"This CRM has {stats['duplicate_count']} duplicate contact records and "
        f"{stats['stale_count']} leads stuck in 'New Lead' with no activity for "
        f"{STALE_LEAD_DAYS}+ days. Most critically, {stats['orphaned_count']} leads have no "
        f"assigned owner — meaning they were never routed to a rep.\n\n"
        f"The root cause traces back to automation: {stats['silent_failure_rate']}% of the "
        f"'New Lead Router' n8n workflow's recent executions failed at the owner-assignment step, "
        f"but the workflow reported 'success' every time because the failing node had "
        f"`continueOnFail` enabled. Leads have been silently falling through the cracks since the "
        f"HubSpot payload field name changed from `contact_owner` to `hubspot_owner_id` and the "
        f"n8n Set node was never updated to match.\n\n"
        f"**Recommended fix:** update the field mapping in the Set node, replace the silent "
        f"`continueOnFail` with an explicit error branch that alerts #automation-alerts on Slack, "
        f"and manually re-route the {stats['orphaned_count']} orphaned leads sitting unassigned "
        f"right now. See `fixed_workflow.json` for the corrected n8n workflow."
    )


def generate_summary(stats: dict) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _mock_summary(stats)
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        prompt = (
            "You are writing a short executive summary (150-200 words) of a CRM automation "
            "audit for a business owner who is not technical. Be direct and specific. Findings:\n"
            f"- {stats['duplicate_count']} duplicate contact records\n"
            f"- {stats['stale_count']} leads stuck in 'New Lead' stage with no activity for "
            f"{STALE_LEAD_DAYS}+ days\n"
            f"- {stats['orphaned_count']} leads with no assigned owner (never routed)\n"
            f"- {stats['silent_failure_rate']}% of 'New Lead Router' n8n executions silently "
            "failed at the owner-assignment step due to a field-name mismatch "
            "('contact_owner' vs 'hubspot_owner_id'), but reported success because of "
            "continueOnFail error handling.\n"
            "End with a one-sentence recommended fix."
        )
        message = client.messages.create(
            model="claude-sonnet-5",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text
    except Exception as exc:  # pragma: no cover - network/env dependent
        return _mock_summary(stats) + f"\n\n_(Claude API call failed: {exc})_"


def main():
    st.title("🔍 CRM Automation Audit")
    st.caption(
        "Upload a CRM contact export and an n8n/Zapier execution log — get a severity-ranked "
        "audit of broken automations, orphaned leads, and duplicate records, plus a fixed "
        "workflow you can drop straight in."
    )

    with st.sidebar:
        st.header("Data Sources")
        contacts_file = st.file_uploader("CRM contacts export (CSV)", type="csv")
        log_file = st.file_uploader("Automation execution log (JSON)", type="json")
        use_sample = st.checkbox("Use sample data", value=not (contacts_file and log_file))
        st.divider()
        st.caption(
            "Set `ANTHROPIC_API_KEY` as an environment variable for a live Claude-generated "
            "executive summary. Without it, the demo shows a realistic mock summary."
        )

    if use_sample:
        contacts_file = "sample_data/crm_contacts_sample.csv"
        log_file = "sample_data/n8n_execution_log_sample.json"

    if not contacts_file or not log_file:
        st.info("Upload both files or check 'Use sample data' in the sidebar to see the audit.")
        return

    df = load_contacts(contacts_file)
    if isinstance(log_file, str):
        with open(log_file) as f:
            log = json.load(f)
    else:
        log = json.load(log_file)

    as_of = df["last_activity_date"].max() + timedelta(days=1)

    dupes = find_duplicates(df)
    stale = find_stale_leads(df, as_of)
    orphaned = find_orphaned_leads(df)
    automation_stats = analyze_automation_failures(log)

    stats = {
        "duplicate_count": len(dupes),
        "stale_count": len(stale),
        "orphaned_count": len(orphaned),
        "silent_failure_rate": automation_stats["silent_failure_rate"],
    }

    st.subheader("Audit Findings")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Duplicate contacts", stats["duplicate_count"])
    c2.metric(f"Stale leads (>{STALE_LEAD_DAYS}d)", stats["stale_count"])
    c3.metric("Orphaned leads (no owner)", stats["orphaned_count"])
    c4.metric(
        "Silent automation failures",
        f"{automation_stats['failed_executions']}/{automation_stats['total_executions']}",
        delta=f"{stats['silent_failure_rate']}% of runs",
        delta_color="inverse",
    )

    st.divider()
    st.subheader("Executive Summary")
    with st.spinner("Generating summary..."):
        summary = generate_summary(stats)
    st.markdown(summary)

    st.divider()
    tab1, tab2, tab3, tab4 = st.tabs(
        ["🔴 Orphaned Leads", "🟠 Broken Automation", "🟡 Duplicates", "⚪ Stale Leads"]
    )

    with tab1:
        st.write(
            "These leads have **no assigned owner** — they were captured but never routed "
            "to anyone. This is the most urgent fix: revenue sitting unattended."
        )
        st.dataframe(orphaned, use_container_width=True)
        csv = orphaned.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Download priority follow-up list (CSV)",
            csv,
            "priority_followup_list.csv",
            "text/csv",
        )

    with tab2:
        st.write(
            "The `New Lead Router` n8n workflow has been **silently failing** at the "
            "owner-assignment step. It still reports 'success' because the failing node has "
            "`continueOnFail` enabled — that's why nobody noticed."
        )
        st.dataframe(pd.DataFrame(automation_stats["failures"]), use_container_width=True)
        st.write("**Root cause:** field name mismatch introduced when HubSpot's webhook payload changed.")
        st.code(
            "Set Lead Fields node writes to: contact_owner\n"
            "Assign Owner node reads from:  hubspot_owner_id\n"
            "→ Assign Owner always sees 'undefined' and errors silently",
            language="text",
        )
        with open("fixed_workflow.json") as f:
            fixed = f.read()
        st.write("**Fixed workflow** (field mapping corrected, silent failure replaced with a Slack alert branch):")
        st.download_button("⬇️ Download fixed_workflow.json", fixed, "fixed_workflow.json", "application/json")
        with st.expander("View fixed workflow JSON"):
            st.code(fixed, language="json")

    with tab3:
        st.write("Same person, multiple contact records — these split activity history and confuse pipeline reporting.")
        st.dataframe(dupes, use_container_width=True)

    with tab4:
        st.write(f"Leads sitting in 'New Lead' with zero activity for {STALE_LEAD_DAYS}+ days.")
        st.dataframe(stale, use_container_width=True)

    st.divider()
    st.caption(
        "This is an MVP audit demo built against sample data before applying. Production version: "
        "live HubSpot + n8n API connections, scheduled daily re-audit, and Slack digest of new findings."
    )


if __name__ == "__main__":
    main()
