"""Offline link review. Paths, headings and URLs only appear as escaped text."""

from .html import _page, _safe
from .page import CSS
from .terminal import counts, patch_note, path

_STATES = {"new": "New", "retargeted": "Retargeted", "existing": "Pre-existing", "fixed": "Fixed"}
_REASONS = {
    "retargeted-anchor": ("Retargeted anchor", "The link still opens, but a different section has "
                          "its old anchor. If the original section is still intended, review the "
                          "suggested destination before changing the link."),
    "missing-anchor": ("Missing anchor", "Check the heading in the target file. If it changed, "
                       "update the fragment after # or restore the original heading."),
    "missing-file": ("Missing file", "Check the spelling and case of the path. If the file moved, "
                     "update the link relative to the source file."),
    "outside-repo": ("Outside repository", "The path goes above the repository root. "
                     "Count parent directories from the folder containing the source file."),
}

_STYLE = """
.hero{padding:32px 0;gap:20px}
.totals{display:flex;gap:7px}
.totals button{color:var(--muted);font-size:13px;min-width:96px;padding:9px 15px;white-space:nowrap;
border:1px solid transparent;border-radius:8px}
.totals b{display:block;font:36px/1.2 var(--serif);color:var(--tone,var(--forest))}
.new{--tone:#a43e29;--wash:#fae1d6}
.retargeted{--tone:#64438a;--wash:#eee4fa}
.existing{--tone:#835a18;--wash:#f7ebcc}
.fixed{--tone:#1b694c;--wash:#d8eee0}
.totals button:disabled{cursor:default}
.totals button:enabled:hover{border-color:#bbbfb2}
.totals button[aria-pressed=true]{color:var(--tone,var(--forest));background:var(--card);
border-color:#cdd2c6;box-shadow:inset 0 -3px var(--tone,var(--forest))}
.review{border-top:1px solid #c6cec1;padding-top:22px;margin-bottom:42px}
.controls,.tools,.pager,.row{display:flex;align-items:center;gap:10px}
.tools{justify-content:space-between}
.controls{min-width:0}
input,select{background:var(--card);border-radius:6px;font:14px system-ui,sans-serif;
color:var(--ink);padding:10px 12px;border:1px solid #c7cdc3;min-width:0;height:43px}
input{width:clamp(200px,31vw,385px)}
select{cursor:pointer}
select:focus-visible{outline:3px solid #bd7627;outline-offset:3px}
.pager{gap:6px}
#shown{margin-right:9px}
.pager button{display:grid;place-items:center;width:39px;height:39px;border:1px solid #c7cec3;
border-radius:6px;color:var(--forest);background:var(--card)}
.pager button:disabled{color:#969e94;background:transparent;cursor:default}
.pager button:enabled:hover{background:#e2e9de}
svg{flex:none;width:18px}
.js .review-body{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:26px}
.js .index:not([hidden]){display:block!important;max-height:calc(100vh - 70px);overflow:auto}
.index button{display:block;text-align:left;width:100%;border-left:3px solid transparent;padding:15px 17px;
border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.index button:hover{background:#eaece3}
.index button:focus-visible{outline-offset:-4px}
.index button[aria-current=true]{background:#e0e9df;border-left-color:var(--forest)}
.row{justify-content:space-between;flex-wrap:wrap;gap:3px 9px;font-size:12px;color:var(--muted)}
.row strong{color:var(--forest);font:600 14px/1.5 var(--mono)}
.row small{font:inherit;color:var(--tone)}
.row small:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;background:currentColor}
.index:not(.mixed) small span{display:none}
.index code{display:block;color:#4c5e56;margin-top:6px;font:13px/1.5 var(--mono)}
article{overflow-wrap:anywhere}
.js article:not(.selected){display:none}
.headline,.route,.advice{padding:24px 29px}
.headline{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
border-bottom:1px solid var(--line)}
.headline h2{font-size:34px}
.state{border-radius:5px;color:var(--tone);background:var(--wash);font-size:13px;
font-weight:600;padding:4px 10px}
.route{margin:0;padding-block:28px}
.route div{position:relative;padding-left:32px}
.route div:not(:last-child){padding-bottom:25px}
.route div:not(:last-child):before{position:absolute;content:"";left:6px;top:11px;
border-left:1px dashed #9daf9e;height:100%}
.route div:after{position:absolute;content:"";width:9px;height:9px;border-radius:50%;background:var(--card);
border:2px solid #6b867a;left:0;top:3px}
.route div:last-child:after{border-color:var(--tone);background:var(--wash)}
dt{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:5px}
.find{font:13px system-ui,sans-serif;color:#2b6356;text-decoration:underline;text-underline-offset:3px;padding:0}
.find:hover{color:var(--brick)}
dd{margin:6px 0 0;font:16px/1.55 var(--mono);color:var(--forest);white-space:pre-wrap}
.route div:last-child dd{color:var(--tone)}
mark{color:inherit;background:var(--wash);border-radius:3px}
.advice{background:#f9f9f3;border-top:1px solid var(--line);border-radius:0 0 10px 10px;
font-size:14px;line-height:1.65;color:#40584d}
.advice .kicker{display:block;margin-bottom:5px}
#clear{color:var(--forest);padding:9px 0;text-decoration:underline}
#none{grid-column:1/-1;text-align:center}
@media(max-width:1050px){
  .hero{align-items:center;flex-direction:row}
  .totals button{min-width:68px;padding:8px 10px}
  .eyebrow{letter-spacing:1px;font-size:10px}
  .js .review-body{gap:16px}
  .headline,.route,.advice{padding:19px}
  .index button{padding:14px 10px}
  dd{font-size:14px}
}
@media(max-width:840px){
  .hero{flex-direction:column;align-items:start;padding:22px 0 17px;gap:14px}
  .totals{width:100%;gap:3px}
  .totals button{min-width:0;flex:auto;padding:6px 4px;font-size:12px}
  .totals b{font-size:27px}
  .review{padding-top:15px}
  .controls,.pager{width:100%}
  input{flex:1;width:auto;font-size:16px}
  select{width:42%;padding:6px}
  .tools{gap:11px;margin-bottom:10px}
  #shown{margin-right:auto}
  .js .review-body{display:flex;flex-direction:column-reverse;gap:0}
  .js .index:not([hidden]){max-height:none}
  .headline h2{font-size:26px}
  .headline,.route,.advice{padding:16px}
  .route div{padding-left:25px}
  .route div:not(:last-child){padding-bottom:16px}
  .find{font-size:12px}
}
@media(max-width:420px){
  .totals{flex-wrap:wrap}
  .totals button{flex:1 0 29%}
}
@media(max-width:380px){
  .controls{display:grid;gap:8px}
  input,select{width:100%}
}
@media print{
  .js .index.js-only:not([hidden]){display:none!important}
  .js .review-body,.js article:not([hidden]){display:block}
  article{break-inside:avoid}
  .totals button[aria-pressed=true]{box-shadow:none}
}
"""

_SCRIPT = r"""
(() => {
  const get = id => document.getElementById(id);
  const cards = Array.from(document.querySelectorAll('article'));
  if (!cards.length) return;
  const tabs = Array.from(document.querySelectorAll('[data-filter]'));
  const rows = Array.from(document.querySelectorAll('.index button'));
  const field = get('search'), reason = get('reason');
  const text = cards.map(card =>
    Array.from(card.querySelectorAll('dd'), el => el.textContent).join('\n').toLowerCase());
  let status = cards[0].dataset.state, visible, position, active;
  function show(i, scroll = false) {
    position = i;
    cards[active]?.classList.remove('selected');
    rows[active]?.removeAttribute('aria-current');
    active = visible[i];
    cards[active]?.classList.add('selected');
    rows[active]?.setAttribute('aria-current', 'true');
    const total = visible.length;
    get('none').hidden = !!total;
    get('index').hidden = !total;
    get('shown').textContent = total ? 'Finding ' + (i+1) + ' of ' + total : 'No findings';
    get('prev').disabled = !i;
    get('next').disabled = i >= total-1;
    if (!total) return;
    const index = get('index');
    if (index.scrollHeight > index.clientHeight) {
      const row = rows[active];
      const y = row.getBoundingClientRect().top - index.getBoundingClientRect().top;
      if (y < 0 || y + row.offsetHeight > index.clientHeight) index.scrollTop += y;
    }
    if (scroll || (get('tools').getBoundingClientRect().bottom < 0 && !field.matches(':focus')))
      get('tools').scrollIntoView({block:'nearest'});
  }
  function filter() {
    tabs.forEach(tab => tab.setAttribute('aria-pressed', String(tab.dataset.filter === status)));
    get('index').classList.toggle('mixed', status === 'all');
    const term = field.value.trim().toLowerCase();
    visible = [];
    cards.forEach((card,i) => {
      const match = (status === 'all' || status === card.dataset.state)
        && (!reason.value || reason.value === card.dataset.reason) && text[i].includes(term);
      rows[i].hidden = card.hidden = !match;
      if (match) visible.push(i);
    });
    show(0);
  }
  tabs.forEach(tab => {
    tab.disabled = false;
    tab.onclick = () => {status = tab.dataset.filter; filter();};
  });
  rows.forEach((row,i) => {row.onclick = () => show(visible.indexOf(i), true);});
  document.querySelectorAll('.find').forEach(button => {
    button.onclick = () => {
      field.value = button.closest('dt').nextElementSibling.textContent;
      reason.value = ''; status = 'all'; filter(); field.focus(); field.select();
    };
  });
  field.oninput = reason.onchange = filter;
  get('prev').onclick = () => show(position-1);
  get('next').onclick = () => show(position+1);
  get('print').onclick = () => window.print();
  get('clear').onclick = () => {
    status = 'all'; field.value = ''; reason.value = ''; filter(); field.focus();
  };
  document.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || [field,reason].includes(e.target)) return;
    if (e.key === '/') {e.preventDefault(); field.focus(); return;}
    if (e.key === 'j') get('next').click();
    if (e.key === 'k') get('prev').click();
  });
  document.documentElement.classList.add('js');
  filter();
})();
"""


def _literal(text):
    return _safe(text).replace("\t", r"\t").replace("\n", r"\n")


def _finding(state, issue):
    reason = issue["reason"]
    title, advice = _REASONS[reason]
    source = _literal(issue["source"]) + ":" + str(int(issue["line"]))
    dest = _literal(issue["destination"])
    target = _literal(issue["target"])
    if reason in ("missing-anchor", "retargeted-anchor"):
        target += f'<mark>#{_literal(issue["fragment"])}</mark>'
    kind = "Image" if issue["kind"] == "image" else "Link"
    revision = "head"
    caption = "What to check"
    details = ""
    row_title = title
    if state == "retargeted":
        old, new = issue["before"], issue["after"]
        confidence = " · High confidence" if issue["confidence"] == "high" else ""
        caption = patch_note(issue)
        row_title = "Patch available" if issue.get("patchable") else "Review only"
        if issue.get("patch_reason") == "edited-context":
            advice = ("This inline link appears once in each revision. The surrounding text changed. "
                      "Check whether the author still intended the original section. "
                      "Inkdiff leaves this suggestion out of the patch.")
        details = f"""
        <div><dt class="kicker">Base section · L{int(old["line"])}</dt><dd>{_literal(path(old))}</dd></div>
        <div><dt class="kicker">Head section · L{int(new["line"])}</dt><dd>{_literal(path(new))}</dd></div>
        <div><dt class="kicker">Suggested destination · L{int(issue["suggested_line"])}{confidence}</dt>
          <dd>{_literal(issue["suggested_destination"])}</dd></div>"""
    if state == "fixed":
        revision = "base"
        caption = "No longer reported"
        advice = ("This finding was present in the base commit. The destination may have been "
                  "repaired, or the link itself may have changed or been removed.")
    row = f"""
      <button class="{state}">
        <span class="row"><strong>{source}</strong><small><span>{_STATES[state]} · </span>{row_title}</small></span>
        <code>{dest}</code>
      </button>"""
    card = f"""
    <article class="{state}" data-state="{state}" data-reason="{reason}">
      <div class="headline"><h2>{title}</h2><span class="state">{_STATES[state]}</span></div>
      <dl class="route">
        <div><dt class="kicker">Source in {revision}</dt><dd>{source}</dd></div>
        <div><dt class="kicker">{kind} destination</dt><dd>{dest}</dd></div>
        <div><dt><span class="kicker">Target from repo root</span>
          <button class="find js-only">Find this target</button></dt><dd>{target}</dd></div>{details}
      </dl>
      <div class="advice"><strong class="kicker">{caption}</strong>{advice}</div>
    </article>"""
    return row, card


def _arrow(name, direction, points):
    return f"""<button id="{name}" aria-label="{direction} finding">
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor"
           stroke-linejoin="round" stroke-linecap="round" stroke-width="1.8">
        <path d="{points}"/>
      </svg></button>"""


def render_links(report: dict) -> str:
    """Render every finding for reading without scripts, with optional drilldown."""
    stats = report["summary"]
    base, head = (_safe(report[key][:12]) for key in ("before_commit", "after_commit"))
    records = [_finding(state, item) for state in _STATES for item in report.get(state, ())]
    totals = "".join(
        f'<button class="{key}" data-filter="{key}" disabled>'
        f'<b>{stats.get(key, 0) if key != "all" else len(records)}</b>{label}</button>'
        for key, label in {**_STATES, "all": "All"}.items()
    )
    body = f"""
    <div class="hero">
      <div>
        <div class="eyebrow">Head / {counts(stats['after_files'], 'Markdown file')}
          · {counts(stats['after_links'], 'local link')}</div>
        <h1>Local link review</h1>
        <div class="files">{base}<span>→</span>{head}</div>
      </div>
      <div class="totals" role="group" aria-label="Filter findings by status">{totals}</div>
    </div>"""
    if records:
        options = "".join(f'<option value="{k}">{v[0]}</option>' for k, v in _REASONS.items())
        rows, cards = zip(*records)
        body += f"""
    <main class="review">
      <div class="tools js-only" id="tools">
        <div class="controls">
          <input type="search" id="search" aria-label="Search sources, destinations and headings"
                 placeholder="Path, anchor or heading…">
          <select id="reason" aria-label="Filter by reason"><option value="">All reasons</option>{options}</select>
        </div>
        <div class="pager">
          <span id="shown" role="status"></span>
          {_arrow('prev', 'Previous', 'M12 4 6 10 12 16')}
          {_arrow('next', 'Next', 'M8 4 14 10 8 16')}
        </div>
      </div>
      <div class="review-body">
        <div class="index js-only" id="index" role="group" aria-label="Findings">{''.join(rows)}</div>
        <div aria-live="polite">{''.join(cards)}</div>
        <div class="empty" id="none" hidden>
          <h2>No matching findings</h2><button id="clear">Clear all filters</button>
        </div>
      </div>
    </main>"""
    else:
        body += '<main class="empty"><h2>No broken local links detected</h2></main>'
    return _page("Local link review", body, CSS + _STYLE, _SCRIPT, "Findings",
                 footer="Fixed findings show base source lines. All other source lines refer to the head.")
