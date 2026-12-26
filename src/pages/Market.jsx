import { useState, useEffect } from "react";
import { getJSON } from "../utils/api";
import { I } from "../components/Icons";
import { Card, Bdg } from "../components/UI";

export default function Market({ th, L, farm }) {
  const [mktTab, setMktTab] = useState("prices");
  const [mandiResp, setMandiResp] = useState(null);
  const [mspResp, setMspResp] = useState(null);
  const [schemesResp, setSchemesResp] = useState(null);

  useEffect(() => {
    getJSON(`/api/market/mandis?loc=${encodeURIComponent(farm?.loc || "")}`)
      .then(setMandiResp)
      .catch(() => setMandiResp({ available: false, message: "Verified data currently unavailable." }));
    getJSON("/api/market/msp")
      .then(setMspResp)
      .catch(() => setMspResp({ available: false, message: "Verified data currently unavailable." }));
    getJSON("/api/market/schemes")
      .then(setSchemesResp)
      .catch(() => setSchemesResp({ schemes: [] }));
  }, [farm?.loc]);

  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 14px", color: th.tx }}>{L.marketTitle}</h2>
      <div style={{ display: "flex", gap: 7, marginBottom: 16 }}>
        {[["prices", "Live Mandis", "barChart"], ["msp", "GoI MSP Reference", "file"], ["schemes", "Govt Schemes", "globe"]].map(([k, v, ic]) => (
          <button key={k} onClick={() => setMktTab(k)} style={{ flex: 1, padding: "10px 8px", borderRadius: 10, border: `1.5px solid ${mktTab === k ? th.ac : th.br}`, background: mktTab === k ? th.al : "transparent", color: mktTab === k ? th.ac : th.sub, fontWeight: 700, fontSize: 13, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", gap: 5 }}>
            <I n={ic} size={14} color={mktTab === k ? th.ac : th.sub} />{v}
          </button>
        ))}
      </div>

      {mktTab === "prices" && (
        <Card th={th}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10, flexWrap: "wrap", gap: 6 }}>
            <strong style={{ color: th.tx }}>Official AGMARKNET Mandi Rates ({farm?.loc})</strong>
            <span style={{ fontSize: 11, color: th.mt }}>{mandiResp?.source || "Checking..."}</span>
          </div>
          {mandiResp?.available && mandiResp.mandis?.length > 0 ? (
            <div>
              {mandiResp.mandis.map((m, i) => (
                <div key={i} style={{ padding: "8px 0", borderBottom: `1px solid ${th.br}`, fontSize: 13 }}>
                  <strong>{m.mandi}</strong> ({m.district}, {m.state}) — {m.crop}: Modal ₹{m.modal_price}/q (Min ₹{m.min_price} / Max ₹{m.max_price}) · Arrival: {m.arrival_date}
                </div>
              ))}
            </div>
          ) : (
            <div style={{ padding: 12, borderRadius: 10, background: th.sa, fontSize: 13, color: th.tx }}>
              <div style={{ fontWeight: 700, marginBottom: 6 }}>{mandiResp?.message || "Verified data currently unavailable."}</div>
              <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                <a href="https://agmarknet.gov.in/" target="_blank" rel="noopener noreferrer" style={{ color: th.ac, fontWeight: 700 }}>AGMARKNET Official Portal ↗</a>
                <a href="https://www.enam.gov.in/web/dashboard/trade-data" target="_blank" rel="noopener noreferrer" style={{ color: th.ac, fontWeight: 700 }}>e-NAM Live Trade Data ↗</a>
              </div>
            </div>
          )}
        </Card>
      )}

      {mktTab === "msp" && (
        <div>
          {!mspResp?.available ? (
            <Card th={th}>
              <strong style={{ color: th.tx }}>Official MSP Reference</strong>
              <p style={{ fontSize: 13, color: th.sub, margin: "6px 0" }}>{mspResp?.message || "Verified data currently unavailable."}</p>
              <a href={mspResp?.source_url || "https://desagri.gov.in/"} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13, fontWeight: 700, color: th.ac }}>
                Check Directorate of Economics &amp; Statistics (GoI) ↗
              </a>
            </Card>
          ) : (
            <div style={{ fontSize: 12, color: th.mt, marginBottom: 10 }}>
              <strong>Source:</strong> {mspResp.source_name} ({mspResp.marketing_season}, {mspResp.effective_year})
            </div>
          )}
          {(mspResp?.items || []).map(m => (
            <Card th={th} key={m.crop} style={{ marginBottom: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <strong style={{ color: th.tx }}>{m.crop}</strong>
                  <div style={{ fontSize: 12, color: th.mt }}>{m.season}</div>
                </div>
                <Bdg color={th.ac}>₹{m.msp_inr_q}/quintal</Bdg>
              </div>
            </Card>
          ))}
        </div>
      )}

      {mktTab === "schemes" && (
        <div>
          <div style={{ fontSize: 12, color: th.mt, marginBottom: 10 }}>
            Verify eligibility and apply strictly through official Government of India portals below.
          </div>
          {(schemesResp?.schemes || []).map(sc => (
            <Card th={th} key={sc.id} style={{ marginBottom: 10 }}>
              <strong style={{ color: th.tx, fontSize: 15 }}>{sc.name}</strong>
              <div style={{ fontSize: 13, color: th.ac, fontWeight: 700, margin: "4px 0" }}>{sc.benefit}</div>
              <div style={{ fontSize: 13, color: th.sub, marginBottom: 8 }}>{sc.eligibility}</div>
              <a href={sc.portal} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13, fontWeight: 700, color: th.ac }}>Official Portal ↗</a>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
