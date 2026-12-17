# Antseed outreach ledgers

One repo, two channels, rebuilt from the send logs and enriched with the live CRM.
Kept private on purpose: the rows are real people and companies we have contacted.

    x/events.csv         one row per delivered X DM
    x/people.csv         one row per handle reached, rolled up
    x/summary.json       totals, per-day counts, date range, excluded-attempt count
    linkedin/events.csv  one row per LinkedIn invite that reached someone
    linkedin/people.csv  one row per person reached, rolled up
    linkedin/summary.json

## Columns

events.csv: channel, event_at_ist, event_date_ist, company, person, target, campaign_icp,
result, detail, crm_card_id, crm_company_id

people.csv: channel, company, person, target, campaign_icp, status, first_contact_ist,
last_contact_ist, contacts, latest_result, replied, crm_card_id, crm_company_id

`status` is `contacted` for anyone we reached, or `closed_inbox` for an account that exists but
refuses DMs from accounts it does not follow. A closed inbox is marked, not counted: it keeps the
handle out of the next batch and out of the send totals.

## What is in the ledgers

Only people we actually reached. An attempt that delivered nothing (closed inbox, no_connect,
error, our own daily cap, a diagnostic row) is not written here at all, so no row is a maybe.

  X          result = sent
  LinkedIn   sent, sent_unverified, already_pending, already_connected

The excluded attempts are still in the source send logs, and each `summary.json` records how many
were left out (`failures_excluded`) so the totals reconcile against the raw log rather than
silently shrinking. Closed inboxes are the exception: they get a row with `status: closed_inbox`
and `contacts: 0`, and `summary.json` counts them under `closed_inbox`.

`replied` is set from the replier ledger for LinkedIn; X has no reply rail yet, so the column
stays empty there rather than guessing from the Chat UI.

## Rebuilding

    python3 tools/build_all.py           # rebuild files only
    python3 tools/build_all.py --push    # rebuild, commit and push if anything changed

Sources
    X         ~/Documents/navam/x-dm-automation/logs/sends.jsonl + ledger/cohort.json
    LinkedIn  ~/Documents/antseed/linkedin_invites/sent_log.jsonl
              ~/Documents/antseed/pipeline/replier/reports/replied-ledger.md
    CRM       paged pull of every relationship, matched on the normalised company name
    ICP       sourcing DB companies -> icp_profiles.company_name

Enrichment caches live in `.cache/` (gitignored): CRM cards for 30 minutes, ICP names for
6 hours. A rebuild only rewrites a file when its content changed, so an idle run produces no
commit.

## Keeping it current

Two paths, both calling the same builder:

  X          worker.js runs the builder detached after every successful send, so a DM lands
             here within seconds of being delivered.
  both       cron job `outreach-ledger-sync` every 5 minutes covers LinkedIn invites (their
             sender is a separate pipeline) and repairs any missed run.

The job prints nothing when there is nothing to push.
