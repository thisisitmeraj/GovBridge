import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const guides = {
  ksrtc: ["KSRTC · Karnataka", "Search Bengaluru to Ooty. Check the boarding terminal and arrival date."],
  tnstc_setc: ["TNSTC / SETC", "Try Ooty or Udhagamandalam. Check the operating corporation, boarding point and cancellation cutoff."],
  irctc: ["IRCTC · Rail", "Explore a rail leg to Coimbatore or Mettupalayam. Verify onward travel to Ooty separately, including transfer time and separate tickets."],
  tn_epass: ["Nilgiris · Entry rules", "Check current district notices for your date, vehicle and exemptions. Follow official e-pass guidance if applicable."],
};
const destinations = {
  ksrtc: "https://ksrtc.in/",
  tnstc_setc: "https://www.tnstc.in/OTRSOnline/",
  irctc: "https://www.irctc.co.in/",
  tn_epass: "https://nilgiris.nic.in/",
};
type Step = { provider: keyof typeof guides; operation: string; mode: string; url: string | null };
type Plan = { date: string; steps: Step[] };

function Check({ step }: { step: Step }) {
  const [title, hint] = guides[step.provider];
  const url = destinations[step.provider];
  const operation = step.provider === "tn_epass" ? "check_requirement" : "search_routes";
  const assisted = step.mode === "ASSISTED" && step.operation === operation && step.url === url;
  return <li>
    <span className="tag">{assisted ? "Assisted" : "Unavailable"}</span>
    <h3>{title}</h3>
    <p>{hint}</p>
    {assisted && <>
      {step.provider === "irctc" && <p>The last portal check timed out. Access may vary.</p>}
      <a href={url} target="_blank" rel="noopener noreferrer">Open {title} site ↗</a>
      <label>Your report · unverified
        <select defaultValue="">
          <option value="">Not checked</option>
          {step.provider === "tn_epass"
            ? <><option>Permit appears required</option><option>Exemption appears applicable</option></>
            : <><option>Found a possible service</option><option>No suitable service found</option></>}
          <option>Still unclear</option>
        </select>
      </label>
    </>}
  </li>;
}

function App() {
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(new Date());
  const [status, setStatus] = useState("Checking the local API…");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    async function check() {
      try {
        const response = await fetch("/health", { signal: AbortSignal.timeout(5000) });
        if (!response.ok || (await response.json())?.status !== "ok") throw new Error();
        setStatus("Local API connected");
      } catch {
        setStatus("Local API unavailable. Check the backend and reload.");
      }
    }
    void check();
  }, []);

  function reset() {
    setPlan(null);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    reset();
    setBusy(true);
    try {
      const response = await fetch("/api/journeys", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ origin: "Bengaluru", destination: "Ooty",
          date: fields.get("date"), travel: fields.get("travel") }),
        signal: AbortSignal.timeout(5000),
      });
      if (response.status === 422) {
        setError("Choose a valid travel date, today or later in India.");
        return;
      }
      if (!response.ok) throw new Error();
      const result: Plan = await response.json();
      if (result.date !== fields.get("date") || !Array.isArray(result.steps) ||
          !result.steps.length || result.steps.some(s => !Object.hasOwn(guides, s.provider))) throw new Error();
      setPlan(result);
    } catch {
      setError("Could not prepare your checks. Check the local API and try again.");
    } finally {
      setBusy(false);
    }
  }

  return <>
    <header><strong>GovBridge</strong><span role="status">{status}</span></header>
    <main>
      <small>Interstate journey planner</small>
      <h1>Bengaluru <span>→</span> Ooty</h1>
      <p>Plan your own checks across Karnataka and Tamil Nadu. Nothing is booked or sent to a provider.</p>
      <form onSubmit={submit} onChange={reset}>
        <label>Departure date · India
          <input name="date" type="date" min={today} required disabled={busy} />
        </label>
        <label>Explore
          <select name="travel" disabled={busy}>
            <option value="both">Bus and rail</option>
            <option value="bus">Bus only</option>
            <option value="rail">Rail with onward travel</option>
          </select>
        </label>
        <button disabled={busy}>{busy ? "Preparing…" : "Show official checks"}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      <section aria-live="polite">
        {plan && <>
          <h2>Checks for {plan.date}</h2>
          <p><b>Official links only.</b> Service, times, fares, seats and permit requirements are unknown. No simulated results are shown.</p>
          <p>Enter your details on the official sites. Your reports stay on this page and clear when you change or rerun the search.</p>
          <ul>{plan.steps.map(step => <Check key={step.provider} step={step} />)}</ul>
        </>}
      </section>
    </main>
  </>;
}

createRoot(document.getElementById("root")!).render(<App />);
