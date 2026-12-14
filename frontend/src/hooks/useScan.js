import { useCallback, useReducer, useRef } from "react";
import { streamEvents } from "../lib/api";

const initial = {
  status: "idle", // idle | running | done
  error: null,
  input: null,
  started: null,
  modules: {}, // name -> {done,total,label,state}
  order: [],
  findings: [],
  links: [],
  logs: [],
  summary: null,
};

function reducer(s, a) {
  switch (a.type) {
    case "start":
      return { ...initial, status: "running", input: a.input, started: new Date() };
    case "fail":
      return { ...s, status: s.findings.length ? "done" : "idle", error: a.error };
    case "finish":
      return { ...s, status: "done" };
    case "event": {
      const ev = a.ev;
      switch (ev.event) {
        case "start":
          return {
            ...s,
            order: ev.modules,
            modules: Object.fromEntries(ev.modules.map((m) => [m, { done: 0, total: 0, label: "starting…", state: "run" }])),
          };
        case "progress":
          return { ...s, modules: { ...s.modules, [ev.module]: { ...s.modules[ev.module], ...ev, state: s.modules[ev.module]?.state ?? "run" } } };
        case "module_done": {
          const m = s.modules[ev.module] || {};
          return { ...s, modules: { ...s.modules, [ev.module]: { ...m, state: m.state === "err" ? "err" : "done" } } };
        }
        case "error":
          return {
            ...s,
            logs: [...s.logs, `[${ev.module}] ERROR ${ev.message}`],
            modules: { ...s.modules, [ev.module]: { ...s.modules[ev.module], state: "err", label: "error" } },
          };
        case "log":
          return { ...s, logs: [...s.logs, `[${ev.module}] ${ev.message}`] };
        case "finding":
          return { ...s, findings: [...s.findings, ev.finding] };
        case "links":
          return { ...s, links: [...s.links, ev] };
        case "summary":
          return { ...s, summary: ev };
        default:
          return s;
      }
    }
    default:
      return s;
  }
}

export function useScan() {
  const [state, dispatch] = useReducer(reducer, initial);
  const ctrl = useRef(null);

  const run = useCallback(async (url, body, input) => {
    ctrl.current?.abort();
    ctrl.current = new AbortController();
    dispatch({ type: "start", input });
    try {
      await streamEvents(url, body, (ev) => dispatch({ type: "event", ev }), ctrl.current.signal);
      dispatch({ type: "finish" });
    } catch (e) {
      if (e.name === "AbortError") {
        dispatch({ type: "event", ev: { event: "log", module: "scan", message: "Scan stopped by user." } });
        dispatch({ type: "finish" });
      } else {
        dispatch({ type: "fail", error: e.message });
      }
    }
  }, []);

  const stop = useCallback(() => ctrl.current?.abort(), []);
  return { state, run, stop };
}
