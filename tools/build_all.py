#!/usr/bin/env python3
"""build_all.py - rebuild both outreach ledgers from the send logs and the CRM.

  python3 tools/build_all.py            # rebuild files only
  python3 tools/build_all.py --push     # rebuild, then commit + push if anything changed

Sources of truth
  X         ~/Documents/navam/x-dm-automation/logs/sends.jsonl  (appended by worker.js)
            ~/Documents/navam/x-dm-automation/ledger/cohort.json (handle -> company, with evidence)
  LinkedIn  ~/Documents/antseed/linkedin_invites/sent_log.jsonl   (appended by the invite sender)
            ~/Documents/antseed/pipeline/replier/reports/replied-ledger.md (inbound replies)

Enrichment
  CRM       one paged pull of every relationship, matched on the normalised company name
  ICP       ~/Documents/antseed sourcing DB, companies -> icp_profiles.company_name

Outputs, per channel: events.csv (one row per attempt), people.csv (one row per person),
summary.json (counts). Files are only rewritten when their content changes, so an idle
rebuild produces no git diff and therefore no commit.
"""
import csv, datetime, json, os, re, subprocess, sys

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(ROOT, ".cache")
X_REPO = os.path.join(HOME, "Documents/navam/x-dm-automation")
LI_REPO = os.path.join(HOME, "Documents/antseed")
ANTSEED = os.path.join(HOME, "Documents/antseed")

TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
norm = lambda s: re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def ist(stamp):
    """UTC ISO -> aware IST datetime. Sends are logged in UTC; every human date here is IST."""
    d = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(TZ)


def crm_client():
    """Borrow the shipped MCP client rather than retyping the handshake."""
    src_path = os.path.join(ANTSEED, "pipeline/bin/crm-bulk-leadsource.py")
    if not os.path.exists(src_path):
        return None
    src = open(src_path).read()
    ns = {}
    try:
        exec(compile(src.replace("\nmain()\n", "\n"), "crm-bulk-leadsource", "exec"), ns)
        m = ns["MCP"]()
        m.open()
        return m
    except Exception as e:
        print("warn: CRM unavailable:", str(e)[:120], file=sys.stderr)
        return None


def crm_cards(m):
    """Every relationship, keyed by normalised displayName. Cached for 30 minutes."""
    cache_file = os.path.join(CACHE, "crm_cards.json")
    fresh = os.path.exists(cache_file) and (datetime.datetime.now().timestamp() -
                                            os.path.getmtime(cache_file) < 1800)
    if fresh:
        return json.load(open(cache_file))
    if not m:
        return json.load(open(cache_file)) if os.path.exists(cache_file) else {}
    cards, cursor = {}, None
    for _ in range(30):
        args = {"limit": 100}
        if cursor:
            args["cursor"] = cursor
        try:
            page = m.call("list_outreach_relationships", args)
        except Exception as e:
            print("warn: CRM page failed:", str(e)[:120], file=sys.stderr)
            break
        if isinstance(page, dict) and page.get("error"):
            print("warn: CRM payload error:", str(page["error"])[:120], file=sys.stderr)
            break
        for it in page.get("items", []):
            key = norm(it.get("displayName"))
            prev = cards.get(key)
            # a company-kind card always wins over a contact_prospect stub
            if prev is None or (prev.get("kind") != "company" and it.get("kind") == "company"):
                cards[key] = {"id": it.get("id"), "displayName": it.get("displayName"),
                              "kind": it.get("kind"), "companyId": it.get("companyId"),
                              "campaign": it.get("campaign"), "stage": it.get("stage"),
                              "leadSource": it.get("leadSource"),
                              "nextAction": it.get("nextAction")}
        cursor = page.get("nextCursor")
        if not cursor:
            break
    os.makedirs(CACHE, exist_ok=True)
    json.dump(cards, open(cache_file, "w"))
    return cards


def icp_map(companies):
    """company name (normalised) -> sourcing ICP profile name. Cached for 6 hours."""
    cache_file = os.path.join(CACHE, "icp.json")
    have = {}
    if os.path.exists(cache_file):
        age = datetime.datetime.now().timestamp() - os.path.getmtime(cache_file)
        have = json.load(open(cache_file))
        missing = {norm(c) for c in companies if norm(c)} - set(have)
        if age < 6 * 3600 and not missing:
            return have
    names = sorted({c for c in companies if c and c.strip()})
    if not names:
        return have
    vals = ",".join("('" + c.replace("'", "''") + "')" for c in names)
    sql = ("with cohort(n) as (values " + vals + ") "
           "select c.name as company, ip.company_name as icp "
           "from public.companies c left join public.icp_profiles ip on ip.id = c.icp_profile_id "
           "where lower(regexp_replace(c.name,'[^a-z0-9]','','gi')) in "
           "(select lower(regexp_replace(n,'[^a-z0-9]','','gi')) from cohort)")
    tmp = os.path.join(CACHE, "icp.sql")
    os.makedirs(CACHE, exist_ok=True)
    open(tmp, "w").write(sql + ";\n")
    try:
        out = subprocess.run(["node", "pipeline/bin/sql-file.mjs", tmp], cwd=ANTSEED,
                             capture_output=True, text=True, timeout=120)
        rows = json.loads(out.stdout) if out.stdout.strip().startswith("[") else []
    except Exception as e:
        print("warn: ICP query failed:", str(e)[:120], file=sys.stderr)
        rows = []
    for r in rows if isinstance(rows, list) else []:
        have[norm(r.get("company"))] = r.get("icp") or ""
    json.dump(have, open(cache_file, "w"))
    return have


def write_if_changed(path, text):
    """Keeps an idle rebuild diff-free: identical content (timestamps aside) is not rewritten."""
    if os.path.exists(path):
        old = open(path).read()
        strip = lambda s: "\n".join(l for l in s.splitlines() if not l.startswith(("# generated_at",)))
        if strip(old) == strip(text):
            return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)
    return True


def csv_text(rows, cols):
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in cols})
    return buf.getvalue()


EVENT_COLS = ["channel", "event_at_ist", "event_date_ist", "company", "person", "target",
              "campaign_icp", "result", "detail", "crm_card_id", "crm_company_id"]
PEOPLE_COLS = ["channel", "company", "person", "target", "campaign_icp", "status",
               "first_contact_ist", "last_contact_ist", "contacts", "latest_result", "replied",
               "crm_card_id", "crm_company_id"]
# a closed inbox is not a failure to hide: the account exists and refused the DM, so it is marked
# rather than counted. It keeps the person out of the next batch without polluting the send totals.
CLOSED = re.compile(r"closed inbox", re.I)
# attempts that reached nobody (closed inbox, no_connect, cap hit) are excluded from the ledgers.
# Their reasons stay in the source send logs, and summary.json records how many were excluded.

LI_CONTACT = {"sent", "sent_unverified", "already_pending", "already_connected"}


def build_x(cards, icps):
    cohort = json.load(open(os.path.join(X_REPO, "ledger/cohort.json")))
    handles = {h.lower(): v for h, v in cohort.get("handles", {}).items()}
    internal = {h.lower() for h in cohort.get("internal", {})}
    events = []
    for line in open(os.path.join(X_REPO, "logs/sends.jsonl")):
        try:
            x = json.loads(line)
        except Exception:
            continue
        if x.get("dry"):
            continue
        h = str(x.get("to", "")).lstrip("@")
        if h.lower() in internal:
            continue
        meta = handles.get(h.lower(), {})
        company = meta.get("company") or ""
        d = ist(x["at"])
        ok = bool(x.get("ok"))
        events.append({
            "channel": "x", "event_at_ist": d.strftime("%Y-%m-%d %H:%M"),
            "event_date_ist": d.date().isoformat(), "company": company,
            "person": meta.get("who") or ("@" + h), "target": "@" + h,
            "campaign_icp": icps.get(norm(company), ""),
            "result": "sent" if ok else "failed",
            "detail": (x.get("picked") or x.get("note") or "") if ok else (x.get("error") or ""),
            "crm_card_id": (cards.get(norm(company)) or {}).get("id", ""),
            "crm_company_id": (cards.get(norm(company)) or {}).get("companyId", ""),
        })
    people = rollup([e for e in events if e["result"] == "sent"], "x")
    delivered = {r["target"].lower() for r in people}
    closed = {}
    for e in events:
        if e["result"] == "sent" or not CLOSED.search(str(e.get("detail") or "")):
            continue
        if e["target"].lower() in delivered:
            continue
        r = closed.setdefault(e["target"].lower(), {
            "channel": "x", "company": e["company"], "person": e["person"], "target": e["target"],
            "campaign_icp": e["campaign_icp"], "status": "closed_inbox",
            "first_contact_ist": "", "last_contact_ist": "", "contacts": 0,
            "latest_result": "closed inbox", "replied": "",
            "crm_card_id": e["crm_card_id"], "crm_company_id": e["crm_company_id"]})
        for k in ("campaign_icp", "company", "crm_card_id"):
            if not r[k] and e[k]:
                r[k] = e[k]
    people = sorted(people + list(closed.values()), key=lambda r: (r["company"], r["person"]))
    return events, people


def build_linkedin(cards, icps):
    replies = {}
    rep_path = os.path.join(LI_REPO, "pipeline/replier/reports/replied-ledger.md")
    if os.path.exists(rep_path):
        for line in open(rep_path, errors="replace"):
            if not line.startswith("|") or line.startswith("|---") or "thread_id" in line:
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3:
                continue
            person, company = cells[1], cells[2]
            status = cells[-1] if len(cells) > 3 else ""
            replies[(norm(company), norm(person))] = status or "replied"
    events = []
    for line in open(os.path.join(LI_REPO, "linkedin_invites/sent_log.jsonl")):
        try:
            x = json.loads(line)
        except Exception:
            continue
        if not x.get("ts"):
            continue
        company = x.get("company") or ""
        person = x.get("name") or ""
        result = x.get("result") or "unknown"
        d = ist(x["ts"])
        events.append({
            "channel": "linkedin", "event_at_ist": d.strftime("%Y-%m-%d %H:%M"),
            "event_date_ist": d.date().isoformat(), "company": company, "person": person,
            "target": x.get("url") or x.get("code") or "",
            "campaign_icp": icps.get(norm(company), ""),
            "result": result,
            "detail": x.get("error") or x.get("note") or x.get("code") or "",
            "crm_card_id": (cards.get(norm(company)) or {}).get("id", ""),
            "crm_company_id": (cards.get(norm(company)) or {}).get("companyId", ""),
        })
    events.sort(key=lambda e: e["event_at_ist"])
    people = rollup([e for e in events if e["result"] in LI_CONTACT], "linkedin")
    for row in people:
        key = (norm(row["company"]), norm(row["person"]))
        row["replied"] = "yes" if key in replies else ""
    return events, people


def rollup(events, channel):
    by = {}
    for e in events:
        key = (e["company"], e["person"], e["target"])
        r = by.setdefault(key, {"channel": channel, "company": e["company"], "person": e["person"],
                                "target": e["target"], "campaign_icp": e["campaign_icp"],
                                "first_contact_ist": None, "last_contact_ist": None,
                                "contacts": 0,
                                "latest_result": "", "replied": "",
                                "crm_card_id": e["crm_card_id"], "crm_company_id": e["crm_company_id"]})
        r["contacts"] += 1
        if not r["first_contact_ist"]:
            r["first_contact_ist"] = e["event_at_ist"]
        r["last_contact_ist"] = e["event_at_ist"]
        r["latest_result"] = e["result"]
        if not r["campaign_icp"]:
            r["campaign_icp"] = e["campaign_icp"]
    rows = sorted(by.values(), key=lambda r: (r["company"], r["person"]))
    return rows


def is_contact(result, channel):
    return (result == "sent") if channel == "x" else (result in LI_CONTACT)


def summary(events, people, channel, failed=0):
    dates = sorted({e["event_date_ist"] for e in events})
    per_day = {}
    for e in events:
        if is_contact(e["result"], channel):
            per_day[e["event_date_ist"]] = per_day.get(e["event_date_ist"], 0) + 1
    contacts = sum(1 for e in events if is_contact(e["result"], channel))
    return {
        "channel": channel,
        "events": len(events),
        "attempts": len(events),
        "contacts": contacts,
        "failures_excluded": failed,
        "people": len(people),
        "companies": len({e["company"] for e in events if e["company"]}),
        "with_crm_card": len({p["company"] for p in people if p["crm_card_id"]}),
        "replied": sum(1 for p in people if p.get("replied") == "yes"),
        "closed_inbox": sum(1 for p in people if p.get("status") == "closed_inbox"),
        "first_date": dates[0] if dates else "",
        "last_date": dates[-1] if dates else "",
        "per_day": dict(sorted(per_day.items())),
    }


def main():
    push = "--push" in sys.argv
    quiet = "--quiet" in sys.argv
    os.makedirs(CACHE, exist_ok=True)
    lock = os.path.join(CACHE, "build.lock")
    try:
        if os.path.exists(lock) and datetime.datetime.now().timestamp() - os.path.getmtime(lock) < 600:
            if not quiet:
                print("another build is running, skipping")
            return 0
        open(lock, "w").write(str(os.getpid()))
    except Exception:
        pass
    try:
        return _main(push, quiet)
    finally:
        try:
            os.remove(lock)
        except Exception:
            pass


def _main(push, quiet):
    os.makedirs(CACHE, exist_ok=True)
    m = crm_client()
    cards = crm_cards(m)

    x_events, x_people = build_x(cards, {})
    li_events, li_people = build_linkedin(cards, {})
    # one ICP pull covers both channels
    companies = {e["company"] for e in x_events + li_events if e["company"]}
    icps = icp_map(sorted(companies))
    for e in x_events + li_events:
        e["campaign_icp"] = icps.get(norm(e["company"]), "")
    for rows in (x_people, li_people):
        for r in rows:
            r["campaign_icp"] = icps.get(norm(r["company"]), "")

    changed = []
    stamp = datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M IST")
    for ch, all_events, people in (("x", x_events, x_people), ("linkedin", li_events, li_people)):
        events = [e for e in all_events if is_contact(e["result"], ch)]
        fails = [e for e in all_events if not is_contact(e["result"], ch)]
        head = f"# generated_at {stamp} from the send log and live CRM - do not edit by hand\n"
        if write_if_changed(os.path.join(ROOT, ch, "events.csv"), head + csv_text(events, EVENT_COLS)):
            changed.append(f"{ch}/events.csv")
        if write_if_changed(os.path.join(ROOT, ch, "people.csv"), head + csv_text(people, PEOPLE_COLS)):
            changed.append(f"{ch}/people.csv")
        s = summary(events, people, ch, len(fails))
        if write_if_changed(os.path.join(ROOT, ch, "summary.json"), json.dumps(s, indent=1) + "\n"):
            changed.append(f"{ch}/summary.json")
        if not quiet:
            print(f"{ch:<9} {s['events']:>5} events | {s['contacts']:>4} contacts | "
                  f"{s['people']:>4} people | {s['companies']:>3} companies | "
                  f"{s['with_crm_card']:>3} with a CRM card | {s['replied']:>3} replied | "
                  f"{s['first_date']} .. {s['last_date']}")

    if not changed:
        if not quiet:
            print("no ledger changes")
    else:
        print("changed:", ", ".join(changed))

    if push:
        subprocess.run(["git", "add", "-A"], cwd=ROOT, check=False)
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        if not dirty:
            if not quiet:
                print("nothing to commit")
            return 0
        msg = "ledger: rebuild " + datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M IST")
        subprocess.run(["git", "-c", "user.name=Jayesh1512",
                        "-c", "user.email=jayesh@antseed.local", "commit", "-q", "-m", msg],
                       cwd=ROOT, check=False)
        r = subprocess.run(["git", "push", "-q", "origin", "main"], cwd=ROOT,
                           capture_output=True, text=True)
        if r.returncode != 0:
            # another writer (worker hook vs cron tick) can land a commit between add and push
            subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", "main"],
                           cwd=ROOT, check=False)
            r = subprocess.run(["git", "push", "-q", "origin", "main"], cwd=ROOT,
                               capture_output=True, text=True)
        print(("pushed " + msg) if r.returncode == 0 else f"push failed: {r.stderr.strip()[:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
