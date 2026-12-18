#!/usr/bin/env python3
"""build_dashboard.py - render the outreach ledgers as one self-contained dark dashboard.

  python3 tools/build_dashboard.py            # writes dashboard.html next to the ledgers

Reads x/ and linkedin/ (people.csv, summary.json) and embeds only what the page shows, so the
file opens offline: no network, no web fonts, no JS dependencies, no build step.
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


def recent(people, n=13):
    got = [p for p in people if p.get('first_contact_ist')]
    got.sort(key=lambda p: p['first_contact_ist'], reverse=True)
    return got[:n]


def icp_rows(people, n=6):
    c = collections.Counter(p.get('campaign_icp') or 'Unassigned'
                            for p in people if p.get('contacts') not in ('', '0'))
    return [{'name': k, 'n': v} for k, v in c.most_common(n)]


def build_data():
    data = {'channels': [], 'generated': datetime.datetime.now().astimezone().strftime('%d %b %Y, %H:%M %Z')}
    per_day_all = {}
    for ch, label in (('x', 'X DMs'), ('linkedin', 'LinkedIn invites')):
        s = summary(ch)
        ppl = rows(os.path.join(ROOT, ch, 'people.csv'))
        closed = sum(1 for p in ppl if p.get('status') == 'closed_inbox')
        replied = sum(1 for p in ppl if p.get('replied') == 'yes')
        per_day_all[ch] = dict(s.get('per_day', {}))
        data['channels'].append({
            'key': ch, 'label': label,
            'contacts': s['contacts'], 'people': s['people'], 'companies': s['companies'],
            'closed': closed, 'replied': replied, 'carded': s.get('with_crm_card', 0),
            'excluded': s.get('failures_excluded', 0),
            'first': s.get('first_date', ''), 'last': s.get('last_date', ''),
            'recent': [{'person': p.get('person') or p.get('target'), 'company': p.get('company', ''),
                        'icp': p.get('campaign_icp', ''), 'at': p.get('first_contact_ist', ''),
                        'closed': p.get('status') == 'closed_inbox', 'replied': p.get('replied') == 'yes'}
                       for p in recent(ppl)],
            'icps': icp_rows(ppl),
        })

    # every calendar day between the first and last send, so an empty day is a visible gap
    marks = sorted({d for ch in per_day_all for d in per_day_all[ch]})
    if marks:
        start = datetime.date.fromisoformat(min(marks))
        end = datetime.date.fromisoformat(max(marks))
        days = []
        d = start
        while d <= end:
            key = d.isoformat()
            days.append({'d': key, 'n': sum(per_day_all[ch].get(key, 0) for ch in per_day_all),
                         'x': per_day_all['x'].get(key, 0), 'li': per_day_all['linkedin'].get(key, 0)})
            d += datetime.timedelta(days=1)
    else:
        days = []
    data['timeline'] = days
    data['span'] = f"{days[0]['d']} → {days[-1]['d']}" if days else ''
    data['totals'] = {
        'contacts': sum(c['contacts'] for c in data['channels']),
        'people': sum(c['people'] for c in data['channels']),
        'closed': sum(c['closed'] for c in data['channels']),
        'replied': sum(c['replied'] for c in data['channels']),
        'excluded': sum(c['excluded'] for c in data['channels']),
        'companies': sum(c['companies'] for c in data['channels']),
    }
    return data


HTML = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Antseed · Outreach ledgers</title>
<style>
  :root{
    --ink:#0a0908; --surface:#121110; --line:#2a2724; --line-soft:#1e1b19;
    --text:#f0eae0; --muted:#a89f93; --muted-dim:#948a7d;
    --accent:#c9a227; --accent-dim:#8a6f1c;
    --pill:999px;
    --serif: ui-serif, "New York", "Iowan Old Style", Palatino, Georgia, serif;
    --sans: ui-sans-serif, -apple-system, "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    --mono: ui-monospace, "SF Mono", Menlo, monospace;
  }
  *{box-sizing:border-box}
  html,body{margin:0;background:var(--ink);color:var(--text)}
  body{font:14.5px/1.6 var(--sans);-webkit-font-smoothing:antialiased}
  .wrap{max-width:1180px;margin:0 auto;padding:56px 40px 72px}

  .eyebrow{font:11px/1 var(--sans);letter-spacing:.2em;text-transform:uppercase;color:var(--muted)}
  .mast{display:flex;align-items:flex-end;justify-content:space-between;gap:40px;
        border-bottom:1px solid var(--line);padding-bottom:24px}
  h1{font:400 58px/1 var(--serif);letter-spacing:-.02em;margin:16px 0 0}
  h1 em{font-style:italic;color:var(--accent)}
  .meta{text-align:right;font:12px/1.85 var(--mono);color:var(--muted);white-space:nowrap}
  .meta b{color:var(--text);font-weight:400}

  .band{display:grid;grid-template-columns:repeat(5,1fr);border-bottom:1px solid var(--line)}
  .kpi{padding:28px 24px 26px 0;border-right:1px solid var(--line-soft)}
  .kpi:last-child{border-right:0}
  .kpi .n{font:400 42px/1 var(--serif);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
  .kpi .k{margin-top:12px;font:11px/1 var(--sans);letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}
  .kpi .sub{margin-top:7px;font:11.5px/1.5 var(--mono);color:var(--muted-dim)}

  section{padding-top:48px}
  .sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:24px;margin-bottom:22px}
  h2{font:400 23px/1.2 var(--serif);margin:0;letter-spacing:-.01em}
  .sec-note{font:11.5px/1 var(--mono);color:var(--muted-dim)}

  /* chart: real calendar days, faint grid, labels that stay readable */
  .chartwrap{position:relative;padding-top:26px}
  .chartbox{position:relative}
  .grid{position:absolute;left:0;right:0;border-top:1px solid var(--line)}
  .grid span{position:absolute;right:0;top:-15px;font:10.5px var(--mono);color:var(--muted-dim);
             background:var(--ink);padding-left:6px}
  .chart{position:relative;display:grid;grid-template-columns:repeat(var(--cols),1fr);gap:3px;
         align-items:end;height:170px}
  .bar{position:relative;display:flex;align-items:flex-end;height:100%;cursor:default}
  .bar i{display:block;width:100%;border-radius:1px 1px 0 0;min-height:3px;
         background:linear-gradient(180deg, #c9a227, #8a6f1c)}
  .bar.zero i{background:var(--line)}
  .bar b{position:absolute;bottom:calc(100% + 6px);left:50%;transform:translateX(-50%);
         font:10.5px var(--mono);color:var(--accent);opacity:0;transition:opacity .15s}
  .bar:hover b{opacity:1}
  .axis{display:grid;grid-template-columns:repeat(var(--cols),1fr);gap:3px;margin-top:10px}
  .axis span{font:10px/1 var(--mono);color:var(--muted-dim);text-align:center;letter-spacing:-.02em}
  .axis span.hide{visibility:hidden}

  .chan{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid var(--line);column-gap:0}
  .chan .cell{padding:26px 28px 18px 0}
  .chan .cell+.cell{border-left:1px solid var(--line);padding-left:28px;padding-right:0}
  .chan h3{font:400 18px/1.3 var(--serif);margin:0 0 4px}
  .chan .lede{font:11.5px/1.7 var(--mono);color:var(--muted);margin:0 0 4px}
  .chan .lede i{color:var(--muted-dim);font-style:normal}
  .rows{border-top:1px solid var(--line);margin-top:2px}
  .rows col.gap{width:28px}
  .rows td.gap,.rows th.gap{border-left:1px solid var(--line);padding:0;width:28px}
  .rows th, .rows td{padding-left:0}

  table{width:100%;border-collapse:collapse;table-layout:fixed}
  th{text-align:left;font:10px/1 var(--sans);letter-spacing:.15em;text-transform:uppercase;
     color:var(--muted-dim);padding:0 0 9px;border-bottom:1px solid var(--line)}
  th.r,td.r{text-align:right}
  td{padding:10px 0;border-bottom:1px solid var(--line-soft);vertical-align:baseline}
  tbody tr:last-child td{border-bottom:0}
  tbody tr:hover td{background:#ffffff06}
  .who{font:13.5px/1.35 var(--sans);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
       overflow:hidden;overflow-wrap:anywhere}
  .sub{font:11.5px/1.45 var(--mono);color:var(--muted-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .num{font:12.5px var(--mono);font-variant-numeric:tabular-nums;color:var(--muted)}
  td .num{white-space:normal;overflow-wrap:anywhere;line-height:1.4}
  .flag{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--accent)}
  .flag.mute{background:var(--muted-dim)}
  .chip{display:inline-block;font:10px/1 var(--sans);letter-spacing:.1em;text-transform:uppercase;
        padding:4px 8px;border-radius:var(--pill);border:1px solid var(--line);color:var(--muted)}
  .chip.reply{color:#0a0908;background:var(--accent);border-color:var(--accent)}
  .chip.closed{color:var(--muted-dim);border-style:dashed}

  .icps{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0 4px}
  .icp{font:11.5px/1 var(--mono);color:var(--muted);border:1px solid var(--line-soft);
       border-radius:var(--pill);padding:6px 11px}
  .icp b{color:var(--text);font-weight:500;margin-right:5px}

  footer{margin-top:56px;padding-top:20px;border-top:1px solid var(--line);display:flex;
         justify-content:space-between;gap:32px;font:11.5px/1.75 var(--mono);color:var(--muted-dim)}
  footer b{color:var(--muted);font-weight:400}
  .empty{padding:32px 0;font:14px/1.6 var(--sans);color:var(--muted)}
  @media (max-width:900px){
    .wrap{padding:36px 20px 56px}
    h1{font-size:40px}
    .band{grid-template-columns:repeat(2,1fr)}
    .kpi:nth-child(2n){border-right:0}
    .cols{grid-template-columns:1fr}
    .col+.col{border-left:0;border-top:1px solid var(--line);padding-left:0;padding-top:28px}
    .meta{display:none}
    th:nth-child(2),td:nth-child(2){display:none}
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
      <b>__SPAN__</b><br>
      both channels · IST<br>
      generated __GENERATED__
    </div>
  </header>

  <div class="band">
    <div class="kpi"><div class="n">__T_CONTACTS__</div><div class="k">contacts reached</div><div class="sub">delivered only</div></div>
    <div class="kpi"><div class="n">__T_PEOPLE__</div><div class="k">people</div><div class="sub">__T_COMPANIES__ company rows</div></div>
    <div class="kpi"><div class="n">__T_REPLIED__</div><div class="k">replied</div><div class="sub">inbound, recorded</div></div>
    <div class="kpi"><div class="n">__T_CLOSED__</div><div class="k">closed inbox</div><div class="sub">marked, not counted</div></div>
    <div class="kpi"><div class="n">__T_EXCLUDED__</div><div class="k">excluded attempts</div><div class="sub">kept in the raw log</div></div>
  </div>

  <section>
    <div class="sec-head">
      <h2>Delivered per day</h2>
      <div class="sec-note">__SPAN__ · every calendar day shown, blanks are zero</div>
    </div>
    <div class="chartwrap">
      <div class="chartbox">
        <div class="grid" style="top:0"><span>__MAX__</span></div>
        <div class="grid" style="top:50%"><span>__HALF__</span></div>
        <div class="chart" style="--cols:__COLS__" id="chart"></div>
      </div>
    </div>
    <div class="axis" style="--cols:__COLS__" id="axis"></div>
  </section>

  <section>
    <div class="chan" id="chanhead"></div>
    <div class="rows" id="rows"></div>
  </section>

  <footer>
    <div>Each row is a person we actually reached. Failures, cap hits and diagnostics stay in the raw
      send logs; closed inboxes carry zero contacts so they never inflate a total.</div>
    <div style="text-align:right"><b>__TOT_LINE__</b></div>
  </footer>
</div>

<script>
const DATA = __DATA__;
const el=(t,c,x)=>{const n=document.createElement(t); if(c)n.className=c; if(x!=null)n.textContent=x; return n;};

const tl = DATA.timeline, max = Math.max(1, ...tl.map(d=>d.n));
const chart = document.getElementById('chart'), axis = document.getElementById('axis');
tl.forEach((d,i)=>{
  const bar = el('div', 'bar' + (d.n ? '' : ' zero'));
  const fill = el('i');
  fill.style.height = d.n ? Math.max(4, (d.n/max)*100) + '%' : '3px';
  bar.append(fill, el('b', null, String(d.n)));
  bar.title = d.d + ' — ' + d.n + ' delivered (X ' + d.x + ', LinkedIn ' + d.li + ')';
  chart.append(bar);
  const every = window.innerWidth < 700 ? 4 : (window.innerWidth < 1000 ? 2 : 1);
  const span = el('span', (tl.length > 10 && (i % every)) ? 'hide' : null, d.d.slice(8));
  axis.append(span);
});

// channel headers: title, one-line stats, ICP pills
const head = document.getElementById('chanhead');
DATA.channels.forEach(c=>{
  const cell = el('div','cell');
  cell.append(el('h3', null, c.label));
  const lede = el('p','lede');
  lede.innerHTML = c.contacts + ' contacts · ' + c.people + ' people · ' + c.companies + ' companies · '
    + c.carded + ' on CRM · <i>' + c.closed + ' closed inbox</i><br>' + c.first + ' → ' + c.last;
  cell.append(lede);
  if (c.icps.length){
    const wrap = el('div','icps');
    c.icps.forEach(i=>{const s=el('span','icp'); s.append(el('b',null,String(i.n)), document.createTextNode(i.name)); wrap.append(s);});
    cell.append(wrap);
  }
  head.append(cell);
});

// one table, two channel groups: the company/when/dot columns line up across the divider
const host = document.getElementById('rows');
const t = el('table');
const cg = el('colgroup');
[['',46],['',26],['',16],['',6],['gap',0],['',46],['',26],['',16],['',6]].forEach(([cls,w])=>{
  const c = el('col'); if (cls) c.className = cls; if (w) c.style.width = w + '%'; cg.append(c);
});
t.append(cg);
const thead = el('thead'), hr = el('tr');
['Person','Company','When',''].forEach((h,i)=>hr.append(el('th', i>=2?'r':null, h)));
hr.append(el('th','gap'));
['Person','Company','When',''].forEach((h,i)=>hr.append(el('th', i>=2?'r':null, h)));
thead.append(hr); t.append(thead);
const tb = el('tbody');
const rowsN = Math.max(...DATA.channels.map(c=>c.recent.length));
for (let i=0;i<rowsN;i++){
  const tr = el('tr');
  DATA.channels.forEach((c,ci)=>{
    if (ci===1) tr.append(el('td','gap'));
    const p = c.recent[i];
    if (!p){ tr.append(el('td'), el('td'), el('td'), el('td')); return; }
    const td1 = el('td');
    td1.append(el('div','who', p.person), el('div','sub', p.icp || 'Unassigned'));
    const td2 = el('td'); td2.append(el('div','num', p.company || '—'));
    const td3 = el('td','r'); td3.append(el('div','num', (p.at || '').slice(5,16)));
    const td4 = el('td','r');
    if (p.replied) td4.append(el('span','chip reply','replied'));
    else if (p.closed) td4.append(el('span','chip closed','closed'));
    else td4.append(el('span','flag'));
    tr.append(td1,td2,td3,td4);
  });
  tb.append(tr);
}
t.append(tb); host.append(t);
</script>
</body></html>
"""


def render(data):
    chans = data['channels']
    tl = data['timeline']
    mx = max([d['n'] for d in tl] or [1])
    t = data['totals']
    html = (HTML
            .replace('__GENERATED__', data['generated'])
            .replace('__SPAN__', data['span'] or 'no sends yet')
            .replace('__T_CONTACTS__', str(t['contacts']))
            .replace('__T_PEOPLE__', str(t['people']))
            .replace('__T_COMPANIES__', str(t['companies']))
            .replace('__T_REPLIED__', str(t['replied']))
            .replace('__T_CLOSED__', str(t['closed']))
            .replace('__T_EXCLUDED__', str(t['excluded']))
            .replace('__MAX__', str(mx))
            .replace('__HALF__', str(round(mx / 2)))
            .replace('__COLS__', str(len(tl) or 1))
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
    print('totals:', d['totals'], '| days:', len(d['timeline']), '| span:', d['span'])
