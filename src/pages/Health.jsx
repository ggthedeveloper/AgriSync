import { useState, useEffect } from "react";
import { Card, Btn } from "../components/UI";
import { S } from "../utils/storage";

const API_BASE = (import.meta?.env?.VITE_API_BASE_URL || "").replace(/\/+$/, "");

export default function Health({ th, L, notify }) {
  const [logs, setLogs] = useState([]);
  const [bp, setBp] = useState("");
  const [sugar, setSugar] = useState("");
  const [date, setDate] = useState("");
  const [notes, setNotes] = useState("");

  useEffect(() => {
    const tok = S.get("auth_token", "");
    if (!tok) return;
    fetch(`${API_BASE}/api/health/logs`, { headers: { Authorization: `Bearer ${tok}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (d?.logs) setLogs(d.logs); })
      .catch(() => {});
  }, []);

  const addLog = async () => {
    if (!bp.trim() && !sugar.trim()) return;
    const tok = S.get("auth_token", "");
    if (!tok) { notify("Sign in required to save health logs", true); return; }
    try {
      const resp = await fetch(`${API_BASE}/api/health/logs`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${tok}` },
        body: JSON.stringify({ bp, sugar, checkup_date: date || new Date().toISOString().slice(0, 10), notes }),
      });
      const data = await resp.json();
      if (data?.log) {
        setLogs((prev) => [data.log, ...prev]);
        setBp(""); setSugar(""); setDate(""); setNotes("");
        notify("Health checkup saved");
      }
    } catch {
      notify("Could not save health log", true);
    }
  };

  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 6px", color: th.tx }}>{L.fHealth}</h2>
      <p style={{ fontSize: 14, color: th.sub, margin: "0 0 16px" }}>Record your own clinic checkup values and access official farmer health portals.</p>

      <Card th={th}>
        <strong style={{ color: th.tx, display: "block", marginBottom: 10 }}>Log Verified Clinic Reading</strong>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
          <input value={bp} onChange={(e) => setBp(e.target.value)} placeholder="BP (e.g. 120/80)" style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
          <input value={sugar} onChange={(e) => setSugar(e.target.value)} placeholder="Blood Sugar (mg/dL)" style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 10 }}>
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
          <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Doctor / PHC note" style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
        </div>
        <Btn full onClick={addLog}>Save Reading</Btn>
      </Card>

      {logs.length === 0 ? (
        <Card th={th}><div style={{ fontSize: 13, color: th.mt }}>No personal health readings recorded yet.</div></Card>
      ) : (
        <Card th={th}>
          <strong style={{ color: th.tx, display: "block", marginBottom: 8 }}>Your Saved Readings</strong>
          {logs.map((l) => (
            <div key={l.id} style={{ padding: "8px 0", borderBottom: `1px solid ${th.br}`, fontSize: 13, color: th.tx }}>
              <strong>{l.checkup_date}</strong> · BP: {l.bp || "—"} · Sugar: {l.sugar || "—"} {l.notes ? `· ${l.notes}` : ""}
            </div>
          ))}
        </Card>
      )}

      <Card th={th}>
        <strong style={{ color: th.tx, display: "block", marginBottom: 8 }}>Official Health &amp; Helpline Portals</strong>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 13 }}>
          <a href="https://pmjay.gov.in/" target="_blank" rel="noopener noreferrer" style={{ color: th.ac, fontWeight: 700 }}>Ayushman Bharat (PM-JAY) ↗</a>
          <a href="https://kisansuvidha.gov.in/" target="_blank" rel="noopener noreferrer" style={{ color: th.ac, fontWeight: 700 }}>Kisan Suvidha Portal ↗</a>
        </div>
      </Card>
    </div>
  );
}
