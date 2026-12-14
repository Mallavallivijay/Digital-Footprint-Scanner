import { useMemo, useState } from "react";
import { safeUrl } from "../lib/api";
import { CATEGORIES, CATEGORY_ORDER, SEVERITIES, SEV_ORDER, localSummary } from "../lib/constants";
import Sev from "./Sev";

function Link({ url, children }) {
  const u = safeUrl(url);
  return u ? <a href={u} target="_blank" rel="noopener noreferrer">{children}</a> : <>{children}</>;
}

export default function Report({ state }) {
  const summary = state.summary || localSummary(state.findings);
  return (
    <section>
      <Summary summary={summary} started={state.started} />
      {summary.actions?.length > 0 && <Actions actions={summary.actions} />}
      <Findings findings={state.findings} />
      {state.links.length > 0 && <ManualLinks groups={state.links} />}
    </section>
  );
}

function Summary({ summary: s, started }) {
  const color = s.level === "High" ? "var(--high)" : s.level === "Medium" ? "var(--medium)" : "var(--ok)";
  const b = s.by_severity || {};
  return (
    <div className="card summary">
      <div className="gauge" style={{ "--pct": s.score, "--col": color }}>
        <span>{s.score}</span><small>/100</small>
      </div>
      <div>
        <h2>Exposure: <span className={`level ${s.level}`}>{s.level}</span></h2>
        <p className="muted">
          {s.total} findings: {b.high || 0} high, {b.medium || 0} medium, {b.low || 0} low, {b.info || 0} info
        </p>
        {started && <p className="small muted">Generated {started.toLocaleString()}</p>}
      </div>
    </div>
  );
}

function Actions({ actions }) {
  return (
    <div className="card">
      <h2>What to do first</h2>
      <ol className="actions">
        {actions.map((a, i) => (
          <li key={i}>
            <Sev s={a.severity} />
            {a.action}
            <span className="t">{a.title}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Findings({ findings }) {
  const [show, setShow] = useState(() => new Set(SEVERITIES));
  const [query, setQuery] = useState("");

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const g = {};
    for (const f of findings) {
      if (!show.has(f.severity)) continue;
      if (q && !`${f.title} ${f.detail} ${f.source}`.toLowerCase().includes(q)) continue;
      (g[f.category] ||= []).push(f);
    }
    for (const k in g) g[k].sort((a, b) => SEV_ORDER[a.severity] - SEV_ORDER[b.severity]);
    return g;
  }, [findings, show, query]);

  const cats = [...CATEGORY_ORDER, ...Object.keys(groups).filter((c) => !CATEGORY_ORDER.includes(c))].filter(
    (c) => groups[c],
  );
  const toggle = (s) => {
    const n = new Set(show);
    n.has(s) ? n.delete(s) : n.add(s);
    setShow(n);
  };

  return (
    <div className="card">
      <div className="row between wrap">
        <h2>Findings</h2>
        <div className="filters no-print">
          <input className="search" placeholder="Filter…" value={query} onChange={(e) => setQuery(e.target.value)} />
          {SEVERITIES.map((s) => (
            <label key={s} className="chk">
              <input type="checkbox" checked={show.has(s)} onChange={() => toggle(s)} /> {s}
            </label>
          ))}
        </div>
      </div>
      {cats.length === 0 && <p className="muted">No findings yet.</p>}
      {cats.map((c) => (
        <Category key={c} id={c} items={groups[c]} />
      ))}
    </div>
  );
}

function Category({ id, items }) {
  const [open, setOpen] = useState(true);
  const meta = CATEGORIES[id] || { name: id };
  return (
    <div className="cat">
      <h3 onClick={() => setOpen(!open)} className="clickable">
        {open ? "▾" : "▸"} {meta.name} ({items.length})
      </h3>
      {open && (
        <>
          {meta.note && <p className="note small muted">{meta.note}</p>}
          {items.map((f, i) => (
            <div key={i} className="f">
              <div className="title">
                <Sev s={f.severity} />
                {f.url ? <Link url={f.url}>{f.title}</Link> : f.title}
              </div>
              {f.detail && <div className="detail">{f.detail}</div>}
              {f.recommendation && <div className="rec">{f.recommendation}</div>}
              <div className="src">source: {f.source}</div>
            </div>
          ))}
        </>
      )}
    </div>
  );
}

function ManualLinks({ groups }) {
  return (
    <div className="card">
      <h2>Manual checks</h2>
      <p className="muted small">Sources with no free API. Open these to review yourself.</p>
      <div className="links">
        {groups.map((g, i) => (
          <div key={i}>
            <h4>{g.group}</h4>
            <ul>
              {g.items.map((it, j) => (
                <li key={j}><Link url={it.url}>{it.label}</Link></li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
