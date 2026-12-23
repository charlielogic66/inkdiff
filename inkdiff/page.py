"""Fixed presentation assets, embedded directly in each standalone review."""

CSS = """
:root{--paper:#f6f4ed;--card:#fffefa;--forest:#153f38;--ink:#242f2d;--muted:#626b65;--line:#d9dcd1;--mint:#d6efdf;--brick:#983d2b;--rose:#f9e0d6;--gold:#e6bd6c;--serif:Georgia,"Times New Roman",serif;--mono:"SFMono-Regular",Consolas,"Liberation Mono",monospace}
*{box-sizing:border-box}
html{scroll-padding-top:20px}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
button,input{font:inherit;color:inherit}
button{cursor:pointer;border:0;background:none}
button:focus-visible,input:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #bd7627;outline-offset:3px}
[hidden],.js-only{display:none!important}
.js .js-only:not([hidden]){display:flex!important}
.wrap{width:min(1180px,92%);margin:auto}
header{background:var(--forest);color:white}
.bar,.brand,.actions,.hero,.metrics,.tools,.filters,.switch,.subline,.chips,.rowhead,.meta{display:flex;align-items:center}
.bar,.hero,.tools,.subline{justify-content:space-between}
.bar{height:66px}
.brand{gap:9px;font:bold italic 30px var(--serif);letter-spacing:-1px}
.brand svg{width:30px;color:var(--gold)}
.actions{gap:22px;color:#c5d9d1;font-size:13px}
.actions button{border:1px solid #ffffff55;color:white;border-radius:6px;padding:6px 12px}
.actions button:hover{background:#ffffff20}
.hero{padding:38px 0;gap:30px}
.eyebrow,.sectionno,.rowhead,.kicker{font:600 11px/1.5 var(--mono);text-transform:uppercase;letter-spacing:1.6px}
.hero>div:first-child{min-width:0;max-width:100%}
.eyebrow{color:var(--brick)}
h1,h2,h3,p{margin:0}
h1,h2,h3{font-family:var(--serif);color:var(--forest);font-weight:normal;overflow-wrap:anywhere}
h1{font-size:clamp(36px,4.2vw,58px);letter-spacing:-.04em;line-height:1.09;margin:7px 0 13px}
.files{font:13px/1.65 var(--mono);color:var(--muted);overflow-wrap:anywhere}
.files span{margin:0 .5em}
.metrics{gap:25px}
.stat{border-left:1px solid #c8cec2;padding-left:20px;font-size:13px;color:var(--muted)}
.stat b{font:38px/1.2 var(--serif);display:block;color:var(--forest)}
.stat:nth-child(2) b{color:#15634d}.stat:nth-child(3) b{color:var(--brick)}
.layout{border-top:1px solid #c7cfc2;display:grid;grid-template-columns:246px minmax(0,1fr);gap:36px;padding:26px 0 60px}
aside{position:sticky;top:18px;align-self:start;max-height:calc(100vh - 32px);overflow:auto;padding:4px}
.subline{margin:2px 0 14px}
.kicker{color:var(--forest)}
#shown{font:12px var(--mono);color:var(--muted)}
input{background:#fffefa80;width:100%;padding:9px 11px;border:1px solid #c9cfc4;border-radius:6px;font-size:14px}
nav{margin-top:14px}
nav a{display:flex;align-items:baseline;gap:11px;padding:10px 9px;color:#384c45;text-decoration:none;line-height:1.4;border-left:3px solid transparent;font-size:14px;overflow-wrap:anywhere}
nav a span{font:12px var(--mono);color:var(--muted)}
nav a:hover{background:#e9ebe1}
nav a[aria-current=true]{border-left-color:var(--forest);color:var(--forest);background:#e1e9df;font-weight:600}
aside p{margin-top:24px;border-top:1px solid var(--line);padding:18px 4px;color:var(--muted);font-size:13px}
.tools,.filters,.switch,.chips,.rowhead,.meta{flex-wrap:wrap;gap:7px}
.tools{margin:0 0 21px;gap:14px}
.filters button,.switch button{padding:7px 12px;border-radius:6px;font-size:13px;font-weight:500;color:#475750}
.filters button{border:1px solid #d0d5cb}
.filters button span{font:12px var(--mono);opacity:.86;margin-left:4px}
.filters button:hover,.switch button:hover{background:#e9ebe1}
.filters button[aria-pressed=true]{background:var(--forest);border-color:var(--forest);color:white}
.switch{border-radius:7px;background:#e6e7de;padding:3px;gap:0}
.switch button{padding:5px 11px}
.switch button[aria-pressed=true]{background:var(--card);box-shadow:0 1px 3px #15281521;color:var(--forest)}
article,.empty{background:var(--card);border:1px solid var(--line);border-radius:10px;box-shadow:0 2px 4px #32453204;margin-bottom:20px}
.empty{padding:40px}
.empty p{margin-top:8px;color:var(--muted)}
.sectionhead{padding:24px 28px 22px}
.meta{justify-content:space-between;margin-bottom:9px;color:var(--muted)}
.sectionno{color:#53736b;overflow-wrap:anywhere;min-width:0}
.line{font:12px var(--mono);color:var(--muted);text-transform:none;letter-spacing:0}
h2{font-size:30px;letter-spacing:-.025em;line-height:1.2}
.chips{margin-top:12px}
.chips span{font-size:12px;color:#365953;background:#e4eee9;padding:3px 8px;border-radius:4px}
.chips .added{color:#1b6245;background:var(--mint)}.chips .removed{color:var(--brick);background:var(--rose)}
.block{border-top:1px solid #e2e4db;padding:19px 28px 21px}
.rowhead{letter-spacing:1px;color:#686f66;margin-bottom:10px;gap:12px}
.rowhead:before{content:"";width:8px;height:8px;border-radius:50%;background:#ba8332}
.rowhead.added:before{background:#33865f}.rowhead.removed:before{background:#b8563e}.rowhead.moved:before{background:#537889}
.rowhead .line{margin-left:auto}
.diff{font:19px/1.72 var(--serif);overflow-wrap:anywhere;white-space:pre-wrap;unicode-bidi:plaintext}
.diff.code{font:14px/1.65 var(--mono);background:#f1f2eb;padding:15px 18px;border-radius:6px}
ins,del{padding:.06em .08em;border-radius:3px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
ins{background:var(--mint);color:#0a533b;text-decoration:none;border-bottom:1px solid #88bd99}
del{background:var(--rose);color:var(--brick);text-decoration:line-through}
del+ins{margin-left:.18em}
.signal,.motion{margin-top:11px;color:var(--muted);font-size:13px;overflow-wrap:anywhere}
.signal strong{font-weight:600;color:#80561f;margin-right:10px}.signal code{font:12px/1.6 var(--mono)}
.motion{color:#476368}
.split{display:none;grid-template-columns:1fr 1fr;gap:22px}
.split .diff{min-width:0}
.split .diff:before{display:block;font:11px/1.4 var(--mono);color:var(--muted);margin-bottom:5px;text-transform:uppercase;letter-spacing:1px}
.split .diff:first-child:before{content:"Before"}.split .diff:last-child:before{content:"After"}
body[data-mode=split] .split{display:grid}
body[data-mode=split] .inline{display:none}
footer{padding:22px 0;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
@media(max-width:960px){.layout{grid-template-columns:200px minmax(0,1fr);gap:20px}.metrics{gap:16px}.stat{padding-left:12px}.hero{align-items:start;flex-direction:column;gap:22px}.stat:first-child{padding-left:0;border:0}.stat b{font-size:30px}}
@media(max-width:720px){.layout{display:block;padding-top:15px}aside{position:static;max-height:none;margin-bottom:17px}nav{display:flex;overflow:auto}nav a{white-space:nowrap}.metrics{flex-wrap:wrap}aside p,.actions span{display:none}.hero{padding:25px 0}.sectionhead,.block{padding:17px}.filters button{padding:6px 8px}.diff{font-size:18px}.split{grid-template-columns:minmax(0,1fr)}.stat{font-size:12px}.metrics{gap:13px}.stat b{font-size:26px}.tools{margin-bottom:15px}}
@media print{body{background:white}.wrap{width:100%}header,aside,.js .js-only:not([hidden]){display:none!important}.layout{display:block}.block,.sectionhead{break-inside:avoid}ins{text-decoration:underline}.hero{padding:0 0 18px}.diff{font-size:13pt}}
"""

JS = """
(() => {
  const all = q => Array.from(document.querySelectorAll(q));
  const cards = all('article');
  const links = all('nav a');
  if (!cards.length) return;
  const field = document.getElementById('search');
  let category = 'all';
  let selected = null;
  const visible = () => cards.filter(card => !card.hidden);
  function highlight() {
    const shown = visible();
    const atEnd = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
    if (!atEnd) selected = null;
    const current = selected || shown.filter(el => el.getBoundingClientRect().top <= 100).pop() || shown[0];
    links.forEach(a => a.setAttribute('aria-current', String(a.hash === '#' + current?.id)));
    return current;
  }
  function filter() {
    selected = null;
    const term = field.value.trim().toLowerCase();
    cards.forEach((el, i) => {
      const tag = category === 'all' || el.dataset.tags.split(' ').includes(category);
      el.hidden = links[i].hidden = !tag || !el.textContent.toLowerCase().includes(term);
    });
    const count = visible().length;
    document.getElementById('shown').textContent = count + ' of ' + cards.length;
    document.getElementById('none').hidden = count > 0;
    highlight();
  }
  function select(set, button) {
    set.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
  }
  const filters = all('[data-filter]');
  filters.forEach(b => b.addEventListener('click', () => {
    category = b.dataset.filter;
    select(filters, b);
    filter();
    document.querySelector('.layout').scrollIntoView({block:'start'});
  }));
  const modes = all('[data-view]');
  modes.forEach(b => b.addEventListener('click', () => {
    document.body.dataset.mode = b.dataset.view;
    select(modes, b);
  }));
  links.forEach((link, i) => link.addEventListener('click', () => {
    selected = cards[i];
    requestAnimationFrame(highlight);
  }));
  field.addEventListener('input', filter);
  document.getElementById('print').addEventListener('click', () => window.print());
  window.addEventListener('scroll', highlight, {passive:true});
  document.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.target === field) return;
    if (e.key === '/') { e.preventDefault(); field.focus(); return; }
    if (!['j','k'].includes(e.key)) return;
    const shown = visible();
    const i = shown.indexOf(highlight());
    const next = shown[i + (e.key === 'j' ? 1 : -1)];
    if (next) {
      selected = next;
      next.scrollIntoView();
      highlight();
    }
  });
  document.documentElement.classList.add('js');
  filter();
})();
"""
