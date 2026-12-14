import { useState } from "react";
import { Field } from "./ScanForm";

const HELP = [
  ["Gmail", "https://myaccount.google.com/apppasswords"],
  ["Yahoo", "https://help.yahoo.com/kb/SLN15241.html"],
  ["iCloud", "https://support.apple.com/en-us/102654"],
  ["Zoho", "https://www.zoho.com/mail/help/adminconsole/two-factor-authentication.html#alink5"],
];

export default function InboxForm({ onSubmit, running, error }) {
  const [address, setAddress] = useState("");
  const [password, setPassword] = useState("");
  const [host, setHost] = useState("");
  const [limit, setLimit] = useState("3000");
  const [consent, setConsent] = useState(false);

  const submit = (e) => {
    e.preventDefault();
    onSubmit({ address, app_password: password, imap_host: host, limit: parseInt(limit, 10) || 3000, consent });
    setPassword(""); // don't keep the password in the page
  };

  return (
    <form onSubmit={submit}>
      <p className="muted small">
        Almost every site emails you when you sign up ("Welcome", "Verify your email", "Reset your password"). This
        connects to <b>your own</b> mailbox <b>read-only</b> and reads only the <b>sender, subject and date</b> of those
        emails. It never downloads message bodies, never marks anything as read, and never stores your password. It
        works for any website, e.g. W3Schools.
      </p>
      <p className="muted small">
        Use an <b>app password</b>, not your normal password:{" "}
        {HELP.map(([n, u], i) => (
          <span key={n}>
            {i > 0 && " · "}
            <a href={u} target="_blank" rel="noopener noreferrer">{n}</a>
          </span>
        ))}
        . Gmail needs 2-Step Verification. Revoke the app password when you're done.
      </p>
      <div className="row">
        <Field className="grow" label="Email address" value={address} onChange={(e) => setAddress(e.target.value)}
          placeholder="me@gmail.com" required />
        <Field className="grow" label="App password" type="password" value={password}
          onChange={(e) => setPassword(e.target.value)} required />
      </div>
      <div className="row">
        <Field className="grow" label="IMAP server" hint="auto for Gmail/Yahoo/iCloud/Zoho/AOL" value={host}
          onChange={(e) => setHost(e.target.value)} placeholder="imap.yourprovider.com" />
        <Field className="narrow" label="Max emails" value={limit} inputMode="numeric"
          onChange={(e) => setLimit(e.target.value.replace(/\D/g, ""))} />
      </div>
      <label className="chk consent">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} required />
        <span>This is <b>my own</b> mailbox.</span>
      </label>
      <button type="submit" disabled={running}>{running ? "Scanning…" : "Scan my inbox"}</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}
