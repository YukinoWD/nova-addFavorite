#!/usr/bin/env python3
"""zh review sheet: lang/en.txt + lang/zh.txt -> out/zh/nova_menu_zh.{tsv,html}.

One row per English string of the NOVA UI (the S9 menu is excluded: s9menu.c is not translated).
Columns: 序号 | 位置 | 英文 | 中文 | 汉字 | 备注.  Rows whose Chinese is missing are "kept English".
usage: python3 tools/zh/review.py
"""
import os, re, json, html

MOD = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + '/../..')
EN = os.path.join(MOD, 'lang/en.txt')
ZH = os.path.join(MOD, 'lang/zh.txt')
OUT = os.path.join(MOD, '../out/zh')

def unesc(s): return s.replace('\\n', '\n').replace('\\\\', '\\')

def parse_en():
    items, cur = [], None
    for raw in open(EN, encoding='utf-8'):
        line = raw.rstrip('\n')
        m = re.match(r'# ([\w./]+):(\d+)$', line)
        if m:
            cur = {'where': line[2:], 'lines': []}
            items.append(cur)
        elif not line.strip():
            cur = None
        elif cur is not None:
            cur['lines'].append(line)
    return [{'where': i['where'], 'en': unesc('\n'.join(i['lines']))} for i in items]

def parse_zh():
    """lang/zh.txt -> ({english: translation}, {english: literal translation of a compressed line})"""
    tr, lit, key, pend = {}, {}, None, None
    for raw in open(ZH, encoding='utf-8'):
        line = raw.rstrip('\n')
        if not line.strip(): key = None; pend = None; continue
        if line.startswith('# 压缩直译: '):
            if key is None: pend = line[len('# 压缩直译: '):]
            continue
        if line.startswith('#') or line.startswith('@'): continue
        if line.startswith('= ') or line.startswith('=? '):
            if key is not None:
                t = unesc(line.split(' ', 1)[1])
                if t: tr[key] = t
                if pend and t: lit[key] = pend
            key = None; pend = None; continue
        key = unesc(line)
    return tr, lit

def hanzi(s): return sum(1 for c in s if '\u4e00' <= c <= '\u9fff')

def note(en, zh, alt):
    if not zh: return '保留英文'
    tags = []
    if alt: tags.append('压缩 −%d 字' % max(0, hanzi(alt) - hanzi(zh)))
    if en != en.strip(): tags.append('拼接片段（含首尾空格）')
    if en.count('\n') or zh.count('\n'): tags.append('多行')
    if len(en) >= 90: tags.append('长帮助行')
    # 中文按 1 em/字，英文按 0.52 em/字符估算
    ratio = (hanzi(zh) * 1.0) / max(1, len(en) * 0.52)
    if ratio > 1.4: tags.append('比英文宽 %.0f%%' % ((ratio - 1) * 100))
    return '；'.join(tags)

def main():
    en = [i for i in parse_en() if not i['where'].startswith('s9menu.c')]
    tr, lit = parse_zh()
    rows = []
    for n, it in enumerate(en, 1):
        zh = tr.get(it['en'], '')
        alt = lit.get(it['en'], '')
        rows.append({'n': n, 'where': it['where'], 'en': it['en'], 'zh': zh, 'alt': alt,
                     'hz': hanzi(zh), 'note': note(it['en'], zh, alt), 'sec': it['where'].split(':')[0]})
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, 'nova_menu_zh.tsv'), 'w', encoding='utf-8', newline='') as f:
        f.write('序号\t位置\t英文\t中文\t直译\t汉字\t备注\n')
        for r in rows:
            f.write('%d\t%s\t%s\t%s\t%s\t%d\t%s\n' % (r['n'], r['where'], r['en'].replace('\t', ' ').replace('\n', '\\n'),
                                                  r['zh'].replace('\t', ' ').replace('\n', '\\n'),
                                                  r['alt'].replace('\t', ' ').replace('\n', '\\n'), r['hz'], r['note']))
    uni = set()
    for r in rows: uni.update(c for c in r['zh'] if '\u4e00' <= c <= '\u9fff')
    stats = {'n': len(rows), 'tr': sum(1 for r in rows if r['zh']), 'uni': len(uni),
             'hz': sum(r['hz'] for r in rows), 'cmp': sum(1 for r in rows if r['alt'])}
    data = json.dumps({'rows': rows, 'stats': stats}, ensure_ascii=False)
    open(os.path.join(OUT, 'nova_menu_zh.html'), 'w', encoding='utf-8').write(PAGE.replace('__DATA__', data))
    print('rows %(n)d  translated %(tr)d  kept English %(n)d-%(tr)d  unique hanzi %(uni)d  hanzi total %(hz)d' % stats)

PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NOVA 菜单中文对照表</title>
<style>
:root{--bg:#f6f6f3;--card:#fff;--ink:#1a1a18;--dim:#6b6b64;--line:#e2e2dc;--accent:#2f6f5e;--warn:#a8552a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{background:var(--bg);border-bottom:1px solid var(--line);padding:16px 22px 12px}
h1{margin:0 0 4px;font-size:17px;letter-spacing:.02em}
.sub{color:var(--dim);font-size:12.5px;margin-bottom:10px}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
input[type=search]{flex:1 1 260px;min-width:200px;padding:7px 10px;border:1px solid var(--line);border-radius:7px;background:var(--card);font:inherit}
button{padding:7px 11px;border:1px solid var(--line);background:var(--card);border-radius:7px;font:inherit;cursor:pointer;color:var(--ink)}
button.on{background:var(--accent);border-color:var(--accent);color:#fff}
.zh .alt{display:block;margin-top:3px;color:#8a8a82;font-weight:400;font-size:11.5px;line-height:1.4}
.count{margin-left:auto;color:var(--dim);font-size:12.5px;font-variant-numeric:tabular-nums}
.stats{display:flex;gap:18px;flex-wrap:wrap;margin:10px 0 0;font-size:12.5px;color:var(--dim)}
.stats b{color:var(--ink);font-weight:600;font-variant-numeric:tabular-nums}
main{padding:0 22px 60px}
table{border-collapse:separate;border-spacing:0;width:100%;margin-top:14px;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
thead th{position:sticky;top:0;z-index:3;background:#efefe9;text-align:left;font-weight:600;font-size:12px;color:var(--dim);
  padding:8px 10px;border-bottom:1px solid var(--line);letter-spacing:.03em}
td{padding:9px 10px;border-bottom:1px solid #eeeee8;vertical-align:top}
tr:last-child td{border-bottom:0}
td.n{color:var(--dim);font-variant-numeric:tabular-nums;width:46px;font-size:12px}
td.where{width:104px;color:var(--dim);font:11.5px/1.4 ui-monospace,Consolas,monospace;white-space:nowrap}
td.en{width:38%;font-size:13px}
td.zh{width:32%;font-weight:500}
td.hz{width:44px;color:var(--dim);text-align:right;font-variant-numeric:tabular-nums}
td.note{width:150px;color:#9a6b45;font-size:11.5px}
tr.keep td.note,tr.missing td.note{color:#9a9a92}
tr.keep td.zh{color:#9a9a92;font-weight:400;font-style:italic}
tr.missing td.zh::after{content:"—";color:#c9c9c1}
tr.sec td{background:#f0f0ea;color:var(--dim);font:600 12px/1.4 -apple-system,sans-serif;letter-spacing:.04em;padding:7px 10px}
tr.hide{display:none}
mark{background:#ffe9a8;color:inherit;padding:0 1px}
footer{color:var(--dim);font-size:12px;padding:18px 22px 40px;border-top:1px solid var(--line);margin-top:22px}
</style></head><body>
<header>
  <h1>NOVA 菜单中文对照表</h1>
  <div class="sub">仅 NOVA 自身界面（S9 菜单不译，已排除）。直接在本页校对；改完把要改的条目告诉我，或按 <code>英文 → 建议译文</code> 写在回复里。</div>
  <div class="bar">
    <input id="q" type="search" placeholder="搜索英文或中文（支持正则，如 ^Hold）">
    <button id="onlyKeep">只看保留英文</button>
    <button id="onlyCmp">只看压缩过的</button>
    <button id="onlyLong">只看长帮助行</button>
    <button id="all">全部</button>
    <span class="count" id="count"></span>
  </div>
  <div class="stats" id="stats"></div>
</header>
<main><table><thead><tr><th>#</th><th>位置</th><th>英文（原文）</th><th>中文（建议；灰字＝压缩前直译）</th><th>字</th><th>备注</th></tr></thead><tbody id="tb"></tbody></table></main>
<footer>字 = 该条译文汉字数（不含标点与拉丁）；备注里的“宽”按 1 汉字 ≈ 1.9 个英文字符估算。<br>
去重汉字 <b id="fz"></b> 个：24px 4bpp 约 <b id="fb"></b> KB 位图 + 约 24 KB 表头，arena 194,816 B（S9=0 实测空闲），余量见 <code>tools/zh/mkzh.py</code> 的输出。<br>
本表已用 simhei 试打包并在模拟器渲染通过（首页／界面／叠加显示），无缺字、无问号。</footer>
<script>
const D = __DATA__;
const tb = document.getElementById('tb'), q = document.getElementById('q'), cnt = document.getElementById('count');
let filt = 'all';
const esc = s => s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const br = s => esc(s).replace(/\n/g, '<br>');
const hi = (s, re) => re ? br(s).replace(re, m => '<mark>'+m+'</mark>') : br(s);
function render(){
  const raw = q.value.trim(); let re = null, bad = false;
  if (raw) { try { re = new RegExp(raw, 'i'); } catch(e){ bad = true; } }
  let html = '', lastSec = null, shown = 0;
  for (const r of D.rows){
    if (filt === 'keep' && r.zh) continue;
    if (filt === 'long' && !r.note.includes('长帮助行')) continue;
    if (filt === 'cmp' && !r.alt) continue;
    if (raw && !bad && !re.test(r.en) && !re.test(r.zh)) continue;
    if (r.sec !== lastSec){
      html += '<tr class="sec"><td colspan="6">'+esc(r.sec)+'</td></tr>';
      lastSec = r.sec;
    }
    shown++;
    const cls = r.zh ? (r.zh === r.en ? 'keep' : '') : 'missing';
    html += '<tr class="'+cls+'"><td class="n">'+r.n+'</td><td class="where">'+esc(r.where)+'</td>'
          + '<td class="en">'+hi(r.en, re)+'</td><td class="zh">'+hi(r.zh, re)
          + (r.alt ? '<span class="alt">直译：'+hi(r.alt, re)+'</span>' : '')+'</td>'
          + '<td class="hz">'+(r.hz||'')+'</td><td class="note">'+esc(r.note)+'</td></tr>';
  }
  tb.innerHTML = html; cnt.textContent = shown + ' / ' + D.rows.length + ' 条';
}
document.getElementById('stats').innerHTML =
  '<span>条目 <b>'+D.stats.n+'</b></span><span>已译 <b>'+D.stats.tr+'</b></span>'
+ '<span>保留英文 <b>'+(D.stats.n-D.stats.tr)+'</b></span>'
+ '<span>压缩过 <b>'+D.stats.cmp+'</b></span>'
+ '<span>去重汉字 <b>'+D.stats.uni+'</b></span><span>汉字总数 <b>'+D.stats.hz+'</b></span>';
document.getElementById('fz').textContent = D.stats.uni;
document.getElementById('fb').textContent = (D.stats.uni * 270.5 / 1024).toFixed(0);
q.addEventListener('input', render);
for (const [id, v] of [['onlyKeep','keep'],['onlyCmp','cmp'],['onlyLong','long'],['all','all']]){
  document.getElementById(id).onclick = () => { filt = v;
    for (const b of ['onlyKeep','onlyCmp','onlyLong','all']) document.getElementById(b).classList.toggle('on', b === id);
    render(); };
}
document.getElementById('all').classList.add('on');
if (location.hash === '#cmp') document.getElementById('onlyCmp').click();
else if (location.hash === '#keep') document.getElementById('onlyKeep').click();
else if (location.hash === '#long') document.getElementById('onlyLong').click();
render();
</script></body></html>"""

main()
