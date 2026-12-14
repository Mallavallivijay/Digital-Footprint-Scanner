import { useState } from "react";
import { useScan } from "./hooks/useScan";
import ScanForm from "./components/ScanForm";
import InboxForm from "./components/InboxForm";
import { PasswordCheck, ScoreHelp } from "./components/Sidebar";
import Progress from "./components/Progress";
import Report from "./components/Report";
import { localSummary } from "./lib/constants";

const TABS = [
  { id: "scan", label: "Scan my identifiers" },
  { id: "inbox", label: "Find accounts from my inbox" },
];

export default function App() {
  const [tab, setTab] = useState("scan");
  const { state, run, stop } = useScan();
  const running = state.status === "running";
  const hasReport = state.status !== "idle" || state.findings.length > 0;

  const startScan = (body) => run("/api/scan", body, { ...body });
  const startInbox = (body) => run("/api/inbox", body, { inbox: body.address });

  const exportJson = () => {
    const { consent, app_password, ...input } = state.input || {};
    const data = {
      generated: state.started?.toISOString(),
      input,
      summary: state.summary || localSummary(state.findings),
      findings: state.findings,
      manual_checks: state.links,
      log: state.logs,
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    a.download = `footprint-report-${(state.started || new Date()).toISOString().slice(0, 10)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };

  return (
    <>
      <header className="top">
        <div>
          <h1>Digital Footprint Scanner</h1>
          <p className="muted">See what the internet knows about you. Free sources only, running on your own computer.</p>
        </div>
        {state.status === "done" && (
          <div className="no-print actions-bar">
            <button className="ghost" onClick={exportJson}>Export JSON</button>
            <button className="ghost" onClick={() => window.print()}>Print / Save PDF</button>
          </div>
        )}
      </header>

      <main>
        <section className="grid no-print">
          <div className="card">
            <div className="tabs" role="tablist">
              {TABS.map((t) => (
                <button key={t.id} role="tab" aria-selected={tab === t.id}
                  className={tab === t.id ? "tab active" : "tab"} onClick={() => setTab(t.id)}>
                  {t.label}
                </button>
              ))}
            </div>
            {tab === "scan" ? (
              <ScanForm onSubmit={startScan} running={running} error={state.error} />
            ) : (
              <InboxForm onSubmit={startInbox} running={running} error={state.error} />
            )}
          </div>
          <div className="card">
            <PasswordCheck />
            <ScoreHelp />
          </div>
        </section>

        {state.order.length > 0 && <Progress state={state} onStop={stop} />}
        {hasReport && state.order.length > 0 && <Report state={state} />}
      </main>

      <footer className="muted small">
        For personal privacy review only. Results can include false positives: always open a link to confirm it is really you.
      </footer>
    </>
  );
}
