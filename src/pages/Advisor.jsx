import { useState } from "react";
import { S } from "../utils/storage";
import { postJSON } from "../utils/api";
import { I } from "../components/Icons";
import { Card, Btn, Bdg } from "../components/UI";

export default function Advisor({ th, L, farm, fp, setFp, notify }) {
  const [busy, setBusy] = useState(false);
  const [advisory, setAdvisory] = useState(null);

  const loadAdvisory = async () => {
    setBusy(true);
    try {
      const res = await postJSON("/api/advisory", {
        district: farm.loc,
        state: farm.state || "",
        season: farm.season,
        soil: farm.soil,
      });
      setAdvisory(res);
    } catch {
      setAdvisory({ available: false, message: "Verified data currently unavailable." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 5px", color: th.tx }}>{L.advisor}</h2>
      <p style={{ fontSize: 14, color: th.sub, margin: "0 0 14px" }}>
        Evidence-based regional crop advisory strictly matched to your registered Indian district and season.
      </p>

      <Card th={th}>
        <div className="as-advisor-grid">
          {[["District", farm.loc], ["Acres", `${farm.acres} ac`], ["Soil", farm.soil], ["Water", farm.wsrc], ["Season", farm.season]].map(([k, v]) => (
            <div key={k} style={{ background: th.sa, borderRadius: 10, padding: 10, border: `1px solid ${th.br}` }}>
              <div style={{ fontSize: 12, color: th.mt, marginBottom: 3 }}>{k}</div>
              <div style={{ fontWeight: 700, fontSize: 14, color: th.tx }}>{v}</div>
            </div>
          ))}
        </div>
        <Btn full disabled={busy} onClick={loadAdvisory}>
          <I n="cpu" size={15} color="#fff" />{busy ? "Checking Verified Records..." : "Get Verified Regional Advisory"}
        </Btn>
      </Card>

      {advisory && !advisory.available && (
        <Card th={th} style={{ borderLeft: "4px solid #dc2626" }}>
          <strong style={{ color: "#dc2626" }}>Verified Data Unavailable</strong>
          <p style={{ fontSize: 14, color: th.tx, margin: "6px 0 0" }}>{advisory.message}</p>
        </Card>
      )}

      {advisory?.available && (
        <div>
          {advisory.soil_mismatch_note && (
            <Card th={th} style={{ borderLeft: "4px solid #d97706", marginBottom: 10 }}>
              <div style={{ fontSize: 13, color: th.tx }}>{advisory.soil_mismatch_note}</div>
            </Card>
          )}
          {advisory.recommendations.map((c, idx) => (
            <Card th={th} key={idx} style={{ marginBottom: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                <strong style={{ fontSize: 17, color: th.tx }}>{c.crop}</strong>
                <Bdg color={th.ac}>{c.season} · {c.recommended_soil}</Bdg>
              </div>
              <div style={{ fontSize: 13, color: th.sub, marginBottom: 4 }}>
                Benchmark Yield: <strong>{c.benchmark_yield_q_ha} q/ha</strong> · GoI MSP Reference: <strong>₹{c.goi_msp_inr_q}/q</strong> · Ref pH: {c.ph_reference}
              </div>
              <div style={{ fontSize: 12, color: th.mt, marginBottom: 8 }}>
                Source: {c.source_institution} ({c.district}, {c.state})
              </div>
              <Btn outline onClick={() => { if (!fp.includes(c.crop)) setFp(p => [...p, c.crop]); notify(`${c.crop} added to Farm Plan`); }}>
                Add to Farm Plan
              </Btn>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
