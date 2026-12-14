export const SEVERITIES = ["high", "medium", "low", "info"];
export const SEV_ORDER = { high: 0, medium: 1, low: 2, info: 3 };
export const WEIGHTS = { info: 0, low: 2, medium: 5, high: 10 };

export const MODULES = [
  { id: "username", label: "Username on ~650 sites" },
  { id: "email", label: "Email: breaches, Gravatar, GitHub, registered services (holehe + Blackbird + socialscan)" },
  { id: "stealer", label: "Infostealer logs: logins stolen by malware (Hudson Rock)" },
  { id: "search", label: "Web search" },
  { id: "phone", label: "Phone: carrier/region + registered apps (ignorant)" },
  { id: "domain", label: "Domain: WHOIS, certificates, web archive" },
];

export const CATEGORIES = {
  breaches: {
    name: "Data breaches",
    note: "Includes infostealer logs (Hudson Rock): logins stolen by malware from an infected computer's browser.",
  },
  inbox: {
    name: "Accounts found in your inbox",
    note:
      "Websites that sent you welcome, verification, password-reset or login-alert emails. This works for any website, " +
      "but only finds accounts whose emails are still in your mailbox. Only sender, subject and date were read.",
  },
  personal: { name: "Personal info exposed" },
  domain: { name: "Domain / website" },
  search: { name: "Web search results" },
  accounts: {
    name: "Accounts",
    note:
      '"Registered to this email" means an account exists for that address. A registration does not identify a ' +
      'profile or who owns the address. "Profile found" means a public page uses your username, but it may belong ' +
      "to someone else with the same handle.",
  },
  phone: {
    name: "Phone",
    note: '"Registered to this phone number" means an account exists for that number. It does not identify a profile or its owner.',
  },
};
export const CATEGORY_ORDER = Object.keys(CATEGORIES);

export function localSummary(findings) {
  const bySev = {};
  let pts = 0;
  for (const f of findings) {
    pts += WEIGHTS[f.severity] ?? 0;
    bySev[f.severity] = (bySev[f.severity] || 0) + 1;
  }
  const score = Math.min(100, pts);
  return {
    score,
    level: score < 20 ? "Low" : score < 50 ? "Medium" : "High",
    total: findings.length,
    by_severity: bySev,
    actions: [],
  };
}
