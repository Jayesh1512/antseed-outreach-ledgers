# Antseed outreach ledgers

One repo, two channels, rebuilt from the send logs and enriched with the live CRM.
Kept private on purpose: the rows are real people and companies we have contacted.

    x/events.csv         one row per X DM attempt (sent or failed)
    x/people.csv         one row per handle, rolled up
    x/summary.json       totals, per-day counts, date range
    linkedin/events.csv  one row per LinkedIn invite attempt, every result
    linkedin/people.csv  one row per person, rolled up
    linkedin/summary.json

## Columns

events.csv: channel, event_at_ist, event_date_ist, company, person, target, campaign_icp,
result, detail, crm_card_id, crm_company_id

people.csv: channel, company, person, target, campaign_icp, first_contact_ist,
last_contact_ist, attempts, contacts, failures, latest_result, replied, crm_card_id,
crm_company_id

## What counts as a contact

  X          result = sent. A failed send is an attempt on the person's row, not a contact.
  LinkedIn   sent, sent_unverified, already_pending, already_connected. `error`, `no_connect`
             and `limit_hit` are attempts only: limit_hit is our cap, not a person's fault.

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
