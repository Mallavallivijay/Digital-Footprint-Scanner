import { useState } from "react";
import { MODULES } from "../lib/constants";

const EMPTY = { full_name: "", usernames: "", emails: "", phone: "", phone_region: "", domain: "" };

export default function ScanForm({ onSubmit, running, error }) {
  const [v, setV] = useState(EMPTY);
  const [mods, setMods] = useState(() => new Set(MODULES.map((m) => m.id)));
  const [nsfw, setNsfw] = useState(false);
  const [consent, setConsent] = useState(false);

  const set = (k) => (e) => setV({ ...v, [k]: e.target.value });
  const toggle = (id) => {
    const n = new Set(mods);
    n.has(id) ? n.delete(id) : n.add(id);
    setMods(n);
  };

  const submit = (e) => {
    e.preventDefault();
    onSubmit({
      ...v,
      phone_region: v.phone_region.toUpperCase(),
      include_nsfw: nsfw,
      consent,
      modules: MODULES.map((m) => m.id).filter((id) => mods.has(id)),
    });
  };

  return (
    <form onSubmit={submit}>
      <p className="muted small">
        Fill in only what you want checked. Nothing is stored. Queries go straight from this app to the public sources.
      </p>
      <Field label="Full name" value={v.full_name} onChange={set("full_name")} placeholder="First Last" />
      <Field label="Usernames / handles" hint="comma separated, max 5" value={v.usernames}
        onChange={set("usernames")} placeholder="myhandle, my.handle99" />
      <Field label="Email addresses" hint="comma separated, max 3" value={v.emails}
        onChange={set("emails")} placeholder="me@example.com" />
      <div className="row">
        <Field className="grow" label="Phone" hint="with country code" value={v.phone}
          onChange={set("phone")} placeholder="+<country code> <number>" />
        <Field className="narrow" label="Region" hint="if no +code" value={v.phone_region}
          onChange={set("phone_region")} placeholder="e.g. IN" maxLength={2} />
      </div>
      <Field label="Personal domain / website" value={v.domain} onChange={set("domain")} placeholder="example.com" />

      <fieldset>
        <legend>Checks</legend>
        {MODULES.map((m) => (
          <label key={m.id} className="chk">
            <input type="checkbox" checked={mods.has(m.id)} onChange={() => toggle(m.id)} /> {m.label}
          </label>
        ))}
        <label className="chk">
          <input type="checkbox" checked={nsfw} onChange={(e) => setNsfw(e.target.checked)} /> Include adult sites in username scan
        </label>
      </fieldset>

      <label className="chk consent">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} required />
        <span>I confirm these identifiers are <b>my own</b> (or I have the owner's permission).</span>
      </label>
      <button type="submit" disabled={running}>{running ? "Scanning…" : "Start scan"}</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

export function Field({ label, hint, className, ...input }) {
  return (
    <label className={className}>
      {label} {hint && <span className="hint">{hint}</span>}
      <input autoComplete="off" {...input} />
    </label>
  );
}
