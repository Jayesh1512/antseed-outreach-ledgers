#!/usr/bin/env python3
"""build_dashboard.py - render the outreach ledgers as one self-contained dark dashboard.

  python3 tools/build_dashboard.py            # writes dashboard.html next to the ledgers

Reads x/ and linkedin/ (people.csv, events.csv, summary.json) and embeds only what the page
shows, so the file opens offline with no network, no fonts to fetch, no JS dependencies.
"""
import csv, json, os, datetime, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'dashboard.html')


def rows(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(csv.DictReader(l for l in f if not l.startswith('#')))


def summary(ch):
    with open(os.path.join(ROOT, ch, 'summary.json')) as f:
        return json.load(f)


def iso_day(s):
    return (s or '')[:10]


def recent(people, n=14):
    got = [p for p in people if p.get('first_contact_ist')]
    got.sort(key=lambda p: p['first_contact_ist'], reverse=True)
    return got[:n]


def icp_rows(people, n=7):
    c = collections.Counter(p.get('campaign_icp') or 'unassigned' for p in people if p.get('contacts') not in ('', '0'))
    return [{'name': k, 'n': v} for k, v in c.most_common(n)]


def build_data():
    data = {'channels': [], 'generated': datetime.datetime.now().astimezone().strftime('%d %b %Y, %H:%M %Z')}
    for ch, label in (('x', 'X DMs'), ('linkedin', 'LinkedIn invites')):
        s = summary(ch)
        ppl = rows(os.path.join(ROOT, ch, 'people.csv'))
        days = sorted(s.get('per_day', {}).items())
        closed = sum(1 for p in ppl if p.get('status') == 'closed_inbox')
        replied = sum(1 for p in ppl if p.get('replied') == 'yes')
        data['channels'].append({
            'key': ch, 'label': label,
            'contacts': s['contacts'], 'people': s['people'], 'companies': s['companies'],
            'closed': closed, 'replied': replied,
            'carded': s.get('with_crm_card', 0),
            'excluded': s.get('failures_excluded', 0),
            'first': s.get('first_date', ''), 'last': s.get('last_date', ''),
            'days': [{'d': d, 'n': n} for d, n in days],
            'recent': [{'person': p.get('person') or p.get('target'), 'company': p.get('company', ''),
                        'icp': p.get('campaign_icp', ''), 'at': p.get('first_contact_ist', ''),
                        'status': p.get('status') or 'contacted', 'replied': p.get('replied') == 'yes'}
                       for p in recent(ppl)],
            'icps': icp_rows(ppl),
        })
    all_days = collections.Counter()
    for c in data['channels']:
        for d in c['days']:
            all_days[d['d']] += d['n']
    span = sorted(all_days)
    data['timeline'] = [{'d': d, 'n': all_days[d]} for d in span]
    data['totals'] = {
        'contacts': sum(c['contacts'] for c in data['channels']),
        'people': sum(c['people'] for c in data['channels']),
        'closed': sum(c['closed'] for c in data['channels']),
        'replied': sum(c['replied'] for c in data['channels']),
        'companies': len({p.get('company') for ch in ('x', 'linkedin')
                          for p in rows(os.path.join(ROOT, ch, 'people.csv')) if p.get('company')}),
    }
    return data


HTML = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Antseed · Outreach ledgers</title>
<style>
  :root{
    --ink:#0a0908; --surface:#121110; --surface-2:#17151499; --line:#272421; --line-soft:#1d1a18;
    --text:#efe9de; --muted:#8d857a; --muted-dim:#5f584f; --accent:#c9a227; --accent-dim:#8a6f1c;
    --radius:2px; --pill:999px;
    --serif: ui-serif, "New York", "Iowan Old Style", Palatino, Georgia, serif;
    --sans: ui-sans-serif, -apple-system, "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    --mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;background:var(--ink);color:var(--text)}
  body{font:14px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
  .wrap{max-width:1180px;margin:0 auto;padding:56px 40px 72px}
  a{color:inherit}

  /* masthead */
  .eyebrow{font:11px/1 var(--sans);letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}
  .mast{display:flex;align-items:flex-end;justify-content:space-between;gap:32px;
        border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:0}
  h1{font:400 56px/1.02 var(--serif);letter-spacing:-.015em;margin:14px 0 0}
  h1 em{font-style:italic;color:var(--accent)}
  .meta{text-align:right;font:12px/1.7 var(--mono);color:var(--muted);white-space:nowrap}

  /* kpi band */
  .band{display:grid;grid-template-columns:repeat(5,1fr);border-bottom:1px solid var(--line)}
  .kpi{padding:26px 24px 24px 0;border-right:1px solid var(--line-soft)}
  .kpi:last-child{border-right:0}
  .kpi .n{font:400 40px/1 var(--serif);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
  .kpi .n small{font:400 13px var(--sans);color:var(--muted);margin-left:6px;letter-spacing:0}
  .kpi .k{margin-top:10px;font:11px/1 var(--sans);letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}
  .kpi .sub{margin-top:6px;font:11px/1.5 var(--mono);color:var(--muted-dim)}

  /* sections */
  section{padding-top:44px}
  .sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:24px;margin-bottom:20px}
  h2{font:400 22px/1.2 var(--serif);margin:0;letter-spacing:-.01em}
  .sec-note{font:11px/1 var(--mono);color:var(--muted-dim);letter-spacing:.04em}

  /* timeline chart */
  .chart{display:grid;grid-template-columns:repeat(var(--cols),1fr);gap:2px;align-items:end;height:150px;
         border-bottom:1px solid var(--line);padding-bottom:0}
  .bar{position:relative;background:transparent;display:flex;align-items:flex-end;height:100%}
  .bar i{display:block;width:100%;background:var(--accent);opacity:.85;border-radius:1px 1px 0 0;
         transition:opacity .18s ease}
  .bar:hover i{opacity:1}
  .bar b{position:absolute;top:-18px;left:0;font:10px var(--mono);color:var(--muted);opacity:0}
  .bar:hover b{opacity:1}
  .axis{display:grid;grid-template-columns:repeat(var(--cols),1fr);gap:2px;margin-top:8px}
  .axis span{font:10px/1 var(--mono);color:var(--muted-dim);writing-mode:vertical-rl;transform:rotate(180deg);
             height:34px;justify-self:start}

  /* two column channel detail */
  .cols{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:1px solid var(--line)}
  .col{padding:26px 28px 8px 0}
  .col+.col{border-left:1px solid var(--line);padding-left:28px}
  .col h3{font:400 17px/1.3 var(--serif);margin:0 0 2px}
  .col .lede{font:12px/1.6 var(--mono);color:var(--muted);margin:0 0 18px}

  table{width:100%;border-collapse:collapse}
  th{text-align:left;font:10px/1 var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted-dim);
     padding:0 0 8px;border-bottom:1px solid var(--line)}
  th.r,td.r{text-align:right}
  td{padding:9px 0;border-bottom:1px solid var(--line-soft);vertical-align:baseline}
  tr:last-child td{border-bottom:0}
  tbody tr:hover td{background:#ffffff05}
  .who{font:13px/1.35 var(--sans)}
  .who span{display:block;font:11px/1.4 var(--mono);color:var(--muted-dim)}
  .num{font:12px var(--mono);font-variant-numeric:tabular-nums;color:var(--muted)}

  .chip{display:inline-block;font:10px/1 var(--sans);letter-spacing:.1em;text-transform:uppercase;
        padding:4px 8px;border-radius:var(--pill);border:1px solid var(--line);color:var(--muted)}
  .chip.ok{color:var(--accent);border-color:var(--accent-dim)}
  .chip.reply{color:#0a0908;background:var(--accent);border-color:var(--accent)}
  .chip.closed{color:var(--muted-dim);border-style:dashed}

  /* icp list */
  .icps{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 4px}
  .icp{font:11px/1 var(--mono);color:var(--muted);border:1px solid var(--line-soft);border-radius:var(--pill);
       padding:6px 10px}
  .icp b{color:var(--text);font-weight:500}

  footer{margin-top:56px;padding-top:18px;border-top:1px solid var(--line);display:flex;
         justify-content:space-between;gap:24px;font:11px/1.7 var(--mono);color:var(--muted-dim)}
  .empty{padding:28px 0;font:13px/1.6 var(--sans);color:var(--muted)}
  @media (max-width:900px){
    .wrap{padding:36px 20px 56px}
    h1{font-size:38px}
    .band{grid-template-columns:repeat(2,1fr)}
    .kpi:nth-child(2n){border-right:0}
    .cols{grid-template-columns:1fr}
    .col+.col{border-left:0;border-top:1px solid var(--line);padding-left:0;padding-top:26px}
    .meta{display:none}
  }
</style>
</head><body>
<div class="wrap">

  <header class="mast">
    <div>
      <div class="eyebrow">Antseed · outreach</div>
      <h1>The <em>ledgers</em></h1>
    </div>
    <div class="meta">
      generated __GENERATED__<br>
      __SPAN__<br>
      rebuilt from the send logs
    </div>
  </header>

  <div class="band">
    <div class="kpi"><div class="n">__T_CONTACTS__</div><div class="k">contacts reached</div><div class="sub">delivered only</div></div>
    <div class="kpi"><div class="n">__T_PEOPLE__</div><div class="k">people</div><div class="sub">across __T_COMPANIES__ companies</div></div>
    <div class="kpi"><div class="n">__T_REPLIED__</div><div class="k">replied</div><div class="sub">inbound, recorded</div></div>
    <div class="kpi"><div class="n">__T_CLOSED__</div><div class="k">closed inbox</div><div class="sub">marked, never counted</div></div>
    <div class="kpi"><div class="n">__T_EXCLUDED__</div><div class="k">excluded attempts</div><div class="sub">stay in the raw log</div></div>
  </div>

  <section>
    <div class="sec-head">
      <h2>Delivered per day</h2>
      <div class="sec-note">both channels, IST</div>
    </div>
    <div class="chart" style="--cols:__COLS__" id="chart"></div>
    <div class="axis" style="--cols:__COLS__" id="axis"></div>
  </section>

  <section>
    <div class="cols" id="cols"></div>
  </section>

  <footer>
    <div>Every row is a person we actually reached. Failures, cap hits and diagnostics live in the raw
      send logs; closed inboxes are marked with zero contacts so they never inflate a total.</div>
    <div style="text-align:right">__TOT_LINE__</div>
  </footer>
</div>

<script>
const DATA = __DATA__;

function el(tag, cls, txt){const n=document.createElement(tag); if(cls)n.className=cls; if(txt!=null)n.textContent=txt; return n;}

// timeline
const tl = DATA.timeline, max = Math.max(1, ...tl.map(d=>d.n));
const chart = document.getElementById('chart'), axis = document.getElementById('axis');
tl.forEach(d=>{
  const bar = el('div','bar'); const fill = el('i');
  fill.style.height = (6 + (d.n/max)*100) + '%';
  const label = el('b', null, d.n);
  bar.append(fill, label); bar.title = d.d + ' — ' + d.n;
  chart.append(bar);
  const tick = el('span', null, d.d.slice(5)); axis.append(tick);
});

// channel columns
const cols = document.getElementById('cols');
DATA.channels.forEach(c=>{
  const col = el('div','col');
  col.append(el('h3', null, c.label));
  col.append(el('p','lede', c.contacts + ' contacts · ' + c.people + ' people · ' + c.companies +
    ' companies · ' + c.carded + ' on CRM · ' + c.closed + ' closed inbox · ' + c.first + ' → ' + c.last));

  const t = el('table');
  const head = el('thead'); const hr = el('tr');
  ['Person','Company','When',''].forEach((h,i)=>{const th=el('th', i===2?'r':null, h); hr.append(th);});
  head.append(hr); t.append(head);
  const tb = el('tbody');
  c.recent.forEach(p=>{
    const tr = el('tr');
    const td1 = el('td'); td1.append(el('div','who', p.person), el('span', null, p.icp || 'no ICP'));
    const td2 = el('td'); td2.append(el('div','num', p.company || '—'));
    const td3 = el('td','r'); td3.append(el('div','num', (p.at||'').slice(5,16)));
    const td4 = el('td','r');
    const chip = el('span','chip ' + (p.replied ? 'reply' : (p.status==='closed_inbox' ? 'closed' : 'ok')),
      p.replied ? 'replied' : (p.status==='closed_inbox' ? 'closed' : 'delivered'));
    td4.append(chip);
    tr.append(td1,td2,td3,td4); tb.append(tr);
  });
  t.append(tb); col.append(t);

  if (c.icps.length){
    const wrap = el('div','icps');
    c.icps.forEach(i=>{const s=el('span','icp'); s.append(el('b',null, String(i.n)), document.createTextNode(' '+i.name)); wrap.append(s);});
    col.append(wrap);
  }
  cols.append(col);
});
</script>
</body></html>
"""


def render(data):
    chans = data['channels']
    span = f"{chans[0]['first']} → {chans[1]['last']}" if chans else ""
    if not data['timeline']:
        body = "<div class='empty'>No sends recorded yet.</div>"
    t = data['totals']
    excluded = sum(c['excluded'] for c in chans)
    html = (HTML
            .replace('__GENERATED__', data['generated'])
            .replace('__SPAN__', span)
            .replace('__T_CONTACTS__', str(t['contacts']))
            .replace('__T_PEOPLE__', str(t['people']))
            .replace('__T_COMPANIES__', str(t['companies']))
            .replace('__T_REPLIED__', str(t['replied']))
            .replace('__T_CLOSED__', str(t['closed']))
            .replace('__T_EXCLUDED__', str(excluded))
            .replace('__COLS__', str(len(data['timeline'])))
            .replace('__TOT_LINE__',
                     f"{t['contacts']} contacts · {chans[0]['label']} {chans[0]['contacts']} · "
                     f"{chans[1]['label']} {chans[1]['contacts']}")
            .replace('__DATA__', json.dumps(data, ensure_ascii=False)))
    with open(OUT, 'w') as f:
        f.write(html)
    return OUT


if __name__ == '__main__':
    d = build_data()
    path = render(d)
    print('wrote', path, os.path.getsize(path), 'bytes')
    print('totals:', d['totals'], '| timeline days:', len(d['timeline']))
