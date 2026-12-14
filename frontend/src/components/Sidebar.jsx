import { useState } from "react";
import { pwnedCount } from "../lib/api";
import Sev from "./Sev";

export function PasswordCheck() {
  const [pw, setPw] = useState("");
  const [result, setResult] = useState(null); // {kind, text}

  const check = async (e) => {
    e.preventDefault();
    if (!pw) return;
    setResult({ kind: "muted", text: "Checking…" });
    try {
      const n = await pwnedCount(pw);
      setPw("");
      setResult(
        n > 0
          ? { kind: "error", text: `⚠ This password has appeared ${n.toLocaleString()} times in data breaches. Stop using it everywhere.` }
          : { kind: "ok", text: "✓ Not found in known breaches. Make sure it is also long and unique." },
      );
    } catch (ex) {
      setResult({ kind: "error", text: "Check failed: " + ex.message });
    }
  };

  return (
    <>
      <h2>Is my password leaked?</h2>
      <p className="muted small">
        Checked in your browser using the <i>Pwned Passwords</i> k-anonymity API: only the first 5 characters of the
        password's SHA-1 hash leave this page. The password itself is never sent anywhere, not even to this app's server.
      </p>
      <form className="row" onSubmit={check}>
        <input className="grow" type="password" value={pw} onChange={(e) => setPw(e.target.value)}
          placeholder="Type a password" autoComplete="off" />
        <button type="submit">Check</button>
      </form>
      {result && <p className={result.kind}>{result.text}</p>}
    </>
  );
}

export function ScoreHelp() {
  return (
    <>
      <h2 className="mt">How the score works</h2>
      <ul className="small muted plain">
        <li><Sev s="high" /> a direct risk: leaked passwords, malware logs, home address/phone in WHOIS</li>
        <li><Sev s="medium" /> data that enables phishing or profiling: breaches, public email/phone</li>
        <li><Sev s="low" /> extra footprint: accounts, avatars, archived files</li>
        <li><Sev s="info" /> context only, not scored</li>
      </ul>
    </>
  );
}
