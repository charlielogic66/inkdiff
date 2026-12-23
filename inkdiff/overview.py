"""An offline file index with the same section cards as the two-draft viewer."""

from .html import _article, _page, _safe
from .page import CSS
from .terminal import counts, printable, render_text


def _name(path):
    return printable(path).replace("\t", r"\t").replace("\n", r"\n")


def _label(file):
    if file["status"] == "renamed":
        return _name(file["before_path"]) + " → " + _name(file["after_path"])
    return _name(file["after_path"] or file["before_path"])


def render_git_text(review, *, color=False, width=90, summary_only=False):
    stats = review["summary"]
    lines = [
        f"Inkdiff  {review['before_commit'][:12]} → {review['after_commit'][:12]}",
        f"{counts(stats['files'], 'Markdown file')}  ·  {stats['editorial_files']} with editorial changes"
        f"  ·  {counts(stats['sections'], 'section')}  ·  {counts(stats['blocks'], 'block')}",
    ]
    for file in review["files"]:
        report = file["report"]
        tags = [f"{n} {key}" for key, n in report["summary"]["tags"].items() if n]
        if not report["changed"]:
            tags.append("no editorial changes")
        line = f"{file['status']:<9} {_label(file)}"
        if tags:
            line += "  ·  " + ", ".join(tags)
        if summary_only:
            lines.append(line)
        else:
            lines.extend(["", line])
            if report["changed"]:
                # The path and status already replace the two-file heading.
                restricted = dict(report, before_label="", after_label="")
                lines.extend(render_text(restricted, color=color, width=width).split("\n")[1:])
    return "\n".join(lines)


_STYLE = """
.tree.layout{grid-template-columns:285px minmax(0,1fr);gap:30px}
.tree nav a{display:block;line-height:1.45;white-space:normal}
.tree nav small{display:block;margin-top:4px;font:12px var(--mono);color:var(--muted)}
.tree nav b{display:inline-block;height:8px;width:8px;border-radius:50%;margin-right:6px}
.added{--accent:#227055}.deleted{--accent:#a04431}.modified{--accent:#997020}.renamed{--accent:#486488}
.tree nav b{background:var(--accent)}
.tree nav a[aria-current=true]{border-left-color:var(--forest)}
.tree .tools{gap:10px;align-items:center;justify-content:space-between}
.tree .filters button{padding:7px 10px}
.tree .filters button span{margin-left:2px}
.tree .selection{display:flex;flex-wrap:wrap;align-items:baseline;gap:10px;justify-content:space-between;
padding:16px 0 12px;border-top:1px solid #d1d5c8}
.tree .selection strong{font:600 16px/1.45 var(--mono);overflow-wrap:anywhere;flex:1 1 250px;color:var(--forest)}
.tree .selection .status{font-size:12px;font-weight:600;color:var(--accent);border:1px solid currentColor;
padding:3px 8px;border-radius:5px}
.tree .hint{font-size:13px;margin-bottom:16px;color:var(--muted);overflow-wrap:anywhere}
.tree .check{display:flex;font-size:13px;gap:8px;align-items:center;cursor:pointer}
.tree .check input{width:15px;height:15px;accent-color:var(--forest);flex:none}
.tree .file{margin-bottom:34px}
.tree article{margin-bottom:13px}
.tree .sectionhead,.tree .block{padding:18px 23px}
.tree .file:target .selection{border-top-color:var(--forest)}
.tree #none{margin-top:15px}
.tree #none button{padding:5px 0;color:var(--forest);text-decoration:underline}
@media(max-width:960px){.tree.layout{grid-template-columns:220px minmax(0,1fr);gap:20px}}
@media(max-width:720px){
  .tree nav a{min-width:190px;max-width:210px;padding:8px}
  .tree .sectionhead,.tree .block{padding:15px}
  .tree .selection strong{font-size:14px;flex-basis:150px}
  .tree .tools{margin-bottom:16px}
  .tree .filters button{padding:6px 8px}
}
@media print{.tree .selection{break-after:avoid}.tree .hint{break-after:avoid}}
"""


_SCRIPT = """
(() => {
  const all = q => Array.from(document.querySelectorAll(q));
  const get = id => document.getElementById(id);
  get('print').onclick = () => window.print();
  const files = all('.file');
  if (!files.length) return;
  const links = all('nav a');
  const tags = all('[data-filter]');
  const views = all('[data-view]');
  const field = get('search');
  const box = get('editorial');
  const current = () => files.filter(f => !f.hidden);
  const sections = files.map(f => Array.from(f.querySelectorAll('article')));
  const paths = files.map(f => f.querySelector('.selection').textContent.toLowerCase());
  let tag = 'all', requested = null;
  function mark() {
    const shown = current();
    const bottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
    if (!bottom) requested = null;
    const active = requested || shown.filter(f => f.getBoundingClientRect().top <= 100).pop() || shown[0];
    links.forEach(a => a.setAttribute('aria-current', String(a.hash === '#' + active?.id)));
    return active;
  }
  function filter() {
    const term = field.value.trim().toLowerCase();
    requested = null;
    tags.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.filter === tag)));
    files.forEach((file,i) => {
      const path = paths[i].includes(term);
      const articles = sections[i];
      const any = tag === 'all';
      articles.forEach(el => {
        const matches = any || el.dataset.tags.split(' ').includes(tag);
        el.hidden = !matches || !(path || el.textContent.toLowerCase().includes(term));
      });
      const visible = articles.filter(el => !el.hidden).length;
      const pathOnly = articles.length === 0 && any && path && !box.checked;
      file.hidden = links[i].hidden = !visible && !pathOnly;
      if (articles.length) file.querySelector('.shown').textContent = visible + ' of ' + articles.length;
    });
    get('shown').textContent = current().length + ' of ' + files.length;
    get('none').hidden = current().length > 0;
    mark();
  }
  const start = () => document.querySelector('.tree').scrollIntoView();
  function reset() {tag = 'all'; field.value = ''; box.checked = false; filter();}
  get('clear').onclick = () => {reset(); start(); field.focus();};
  field.oninput = () => {filter(); if (window.scrollY > document.querySelector('.tree').offsetTop) start();};
  box.onchange = () => {filter(); start();};
  tags.forEach(b => {b.onclick = () => {tag = b.dataset.filter; filter(); start();};});
  views.forEach(b => {b.onclick = () => {
    document.body.dataset.mode = b.dataset.view;
    views.forEach(v => v.setAttribute('aria-pressed', String(v === b)));
  };});
  links.forEach((a,i) => {a.onclick = () => {
    requested = files[i]; requestAnimationFrame(mark);
  };});
  window.addEventListener('hashchange', () => {
    const file = files.find(f => '#' + f.id === location.hash);
    if (file?.hidden) {reset(); file.scrollIntoView();}
  });
  window.addEventListener('scroll', mark, {passive:true});
  document.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.target === field) return;
    if (e.key === '/') {e.preventDefault(); field.focus(); return;}
    if (!['j','k'].includes(e.key)) return;
    const visible = current();
    const target = visible[visible.indexOf(mark()) + (e.key === 'j' ? 1 : -1)];
    if (target) {requested = target; target.scrollIntoView(); mark();}
  });
  document.documentElement.classList.add('js');
  filter();
})();
"""


def _tree(reports, stats):
    links, files = [], []
    serial = 0
    for number, file in enumerate(reports, 1):
        report = file["report"]
        status = file["status"]
        name = _safe(_name(file["after_path"] or file["before_path"]))
        label = _safe(_label(file))
        total = len(report["sections"])
        links.append(
            f'<a href="#file-{number}" title="{label}">{name}'
            f'<small><b class="{status}"></b>{status.title()} · {counts(total, "section")}</small></a>'
        )
        heading = (
            f'<div class="selection"><strong>{label}</strong>'
            f'<span class="status {status}">{status.title()}</span></div>'
        )
        detail = (
            f'<span class="shown">{total} of {total}</span> section{"s" if total != 1 else ""} · '
            f'{counts(report["summary"]["blocks"], "block")} across the file'
            if total else "No editorial changes. The normalized sections and blocks match."
        )
        cards = []
        for event in report["sections"]:
            serial += 1
            cards.append(_article(serial, event))
        files.append(
            f'<section class="file" id="file-{number}">{heading}<p class="hint">{detail}</p>'
            f'{"".join(cards)}</section>'
        )
    filters = "".join(
        f'<button data-filter="{key}" aria-pressed="{str(key == "all").lower()}">'
        f'{key.title()} <span>{count}</span></button>'
        for key, count in {"all": stats["sections"], **stats["tags"]}.items()
        if count or key == "all"
    )
    return f"""
    <div class="layout tree">
      <aside>
        <div class="subline"><div class="kicker">Files</div><span id="shown" role="status">{len(files)}</span></div>
        <input class="js-only" id="search" type="search" aria-label="Search paths and changes" placeholder="Find a file or phrase…">
        <nav aria-label="Markdown files">{''.join(links)}</nav>
        <p>Filter counts refer to sections. Search matches file paths and text inside changed sections.</p>
      </aside>
      <main>
        <div class="tools js-only">
          <div class="filters" role="group" aria-label="Filter sections">{filters}</div>
          <div class="switch" role="group" aria-label="Comparison style">
            <button data-view="inline" aria-pressed="true">Inline</button>
            <button data-view="split" aria-pressed="false">Split</button>
          </div>
          <label class="check"><input type="checkbox" id="editorial">Only files with editorial changes</label>
        </div>
        <div id="none" class="empty" hidden><h2>No matching changes</h2>
          <button id="clear">Clear all filters</button></div>
        {''.join(files)}
      </main>
    </div>"""


def render_git_html(review: dict) -> str:
    stats = review["summary"]
    labels = [_safe(review[key][:12]) for key in ("before_commit", "after_commit")]
    metrics = "".join(
        f'<div class="stat"><b>{stats["statuses"][key]}</b>{key.title()}</div>'
        for key in ("modified", "added", "deleted", "renamed")
    )
    content = f"""
    <div class="hero">
      <div><div class="eyebrow">Git review &nbsp; / &nbsp; {counts(stats['files'], 'file')} &nbsp; · &nbsp;
        {stats['editorial_files']} with editorial changes</div>
        <h1>Documentation changes</h1>
        <div class="files">{labels[0]}<span>→</span>{labels[1]}</div>
      </div>
      <div class="metrics" aria-label="Git file changes">{metrics}</div>
    </div>"""
    if review["files"]:
        content += _tree(review["files"], stats)
    else:
        content += '<main class="empty"><h2>No Markdown files changed</h2></main>'
    return _page("Git review", content, CSS + _STYLE, _SCRIPT, "Files")
