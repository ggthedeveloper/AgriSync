import { useState, useEffect } from "react";
import { I } from "../components/Icons";
import { Card, Btn, Bdg } from "../components/UI";
import { S } from "../utils/storage";
import { getJSON } from "../utils/api";

export default function Diagnose({ th, L, dImg, setDImg, dBusy, dRes, setDRes, fRef, upload }) {
  const [cropFilter, setCropFilter] = useState("");
  const [symQuery, setSymQuery] = useState("");
  const [refItems, setRefItems] = useState([]);

  useEffect(() => {
    getJSON(`/api/diseases?crop=${encodeURIComponent(cropFilter)}&q=${encodeURIComponent(symQuery)}`)
      .then((d) => { if (d?.items) setRefItems(d.items); })
      .catch(() => {});
  }, [cropFilter, symQuery]);

  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 5px", color: th.tx }}>{L.diagTitle}</h2>
      <p style={{ fontSize: 14, color: th.sub, margin: "0 0 14px" }}>
        Image Quality Verification &amp; ICAR Symptom-Information Assistant (Automated image diagnosis is disabled for safety).
      </p>

      <input ref={fRef} type="file" accept="image/*" style={{ display: "none" }} onChange={upload} />
      <Card th={th}>
        {!dImg ? (
          <div onClick={() => fRef.current.click()} style={{ padding: "28px 20px", border: `2px dashed ${th.br}`, borderRadius: 12, cursor: "pointer", textAlign: "center" }}>
            <div style={{ fontWeight: 700, fontSize: 16, color: th.tx, marginBottom: 6 }}>Upload Leaf Photo for Quality Check</div>
            <div style={{ fontSize: 13, color: th.mt, marginBottom: 14 }}>{L.fileFormat}</div>
            <Btn>{L.btnChooseFile}</Btn>
          </div>
        ) : (
          <div>
            <img src={dImg} alt="crop" style={{ width: "100%", maxHeight: 220, borderRadius: 12, objectFit: "cover", display: "block" }} />
            <div style={{ display: "flex", gap: 10, marginTop: 12 }}>
              <Btn full onClick={() => fRef.current.click()}><I n="refresh" size={15} color="#fff" />{L.btnNew}</Btn>
              <Btn full outline color={th.dg} onClick={() => { setDImg(null); setDRes(null); S.del("diag"); }}>
                <I n="trash" size={15} color={th.dg} />{L.btnClear}
              </Btn>
            </div>
          </div>
        )}
      </Card>

      {dBusy && <Card th={th}><div style={{ fontSize: 14, color: th.sub }}>Checking image quality...</div></Card>}

      {dRes && (
        <Card th={th} style={{ borderLeft: "4px solid #d97706" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong style={{ color: th.tx }}>Image Quality &amp; Verification Notice</strong>
            <Bdg color={dRes.quality_ok ? "#16a34a" : "#d97706"}>{dRes.quality_ok ? "Image Clear" : "Quality Check"}</Bdg>
          </div>
          {dRes.image_metrics && (
            <div style={{ fontSize: 12, color: th.mt, marginBottom: 8 }}>
              Resolution: {dRes.image_metrics.width}×{dRes.image_metrics.height}px · Brightness: {dRes.image_metrics.brightness} · Sharpness: {dRes.image_metrics.sharpness_score}
            </div>
          )}
          {Array.isArray(dRes.quality_issues) && dRes.quality_issues.length > 0 && (
            <ul style={{ margin: "6px 0", paddingLeft: 18, color: "#dc2626", fontSize: 13 }}>
              {dRes.quality_issues.map((q, i) => <li key={i}>{q}</li>)}
            </ul>
          )}
          <p style={{ fontSize: 13, lineHeight: 1.6, color: th.tx, margin: "8px 0 0" }}>
            {dRes.limitation_notice || dRes.message}
          </p>
        </Card>
      )}

      <Card th={th}>
        <div style={{ fontWeight: 700, fontSize: 16, color: th.tx, marginBottom: 10 }}>Verified ICAR Symptom-Information Reference</div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 12 }}>
          <input value={cropFilter} onChange={e => setCropFilter(e.target.value)} placeholder="Filter crop (e.g. Paddy, Cotton, Wheat)" style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
          <input value={symQuery} onChange={e => setSymQuery(e.target.value)} placeholder="Search symptoms (e.g. spots, yellow)" style={{ padding: 10, borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx }} />
        </div>
        {refItems.length === 0 ? (
          <div style={{ fontSize: 13, color: th.mt }}>No matching pathology reference found. Contact Kisan Call Centre (1800-180-1551).</div>
        ) : (
          refItems.map(item => (
            <div key={item.id} style={{ padding: 12, borderRadius: 10, background: th.sa, border: `1px solid ${th.br}`, marginBottom: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <strong style={{ color: th.tx }}>{item.disease}</strong>
                <Bdg color={item.severity === "High" ? "#dc2626" : "#d97706"}>{item.crop}</Bdg>
              </div>
              <div style={{ fontSize: 13, color: th.sub, marginBottom: 4 }}><strong>Symptoms:</strong> {item.symptoms}</div>
              <div style={{ fontSize: 13, color: th.tx, marginBottom: 4 }}><strong>Guidance:</strong> {item.management_guidance}</div>
              <div style={{ fontSize: 12, color: th.mt }}><strong>Source:</strong> <a href={item.source_url} target="_blank" rel="noopener noreferrer" style={{ color: th.ac }}>{item.source_name} ↗</a></div>
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
