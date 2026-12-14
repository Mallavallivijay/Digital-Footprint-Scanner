export default function Progress({ state, onStop }) {
  const running = state.status === "running";
  return (
    <section className="card no-print">
      <div className="row between">
        <h2>{running ? "Scanning…" : "Scan finished"}</h2>
        {running && <button className="ghost" onClick={onStop}>Stop</button>}
      </div>
      {state.order.map((name) => {
        const m = state.modules[name] || {};
        const pct = m.state === "done" || m.state === "err" ? 100 : m.total ? (100 * m.done) / m.total : 0;
        return (
          <div key={name} className={`mod ${m.state}`}>
            <b>{name}</b>
            <div className="bar"><div style={{ width: `${pct}%` }} /></div>
            <span className="small muted">{m.state === "done" && !m.label ? "done" : m.label}</span>
          </div>
        );
      })}
      <details className="small">
        <summary>Activity log ({state.logs.length})</summary>
        <ul className="log">{state.logs.map((l, i) => <li key={i}>{l}</li>)}</ul>
      </details>
    </section>
  );
}
