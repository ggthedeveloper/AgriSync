import { Card } from "../components/UI";

const OFFICIAL_FINANCE_PORTALS = [
  { name: "PMFBY — Pradhan Mantri Fasal Bima Yojana", desc: "Official crop insurance portal for season-wise premium calculator, notified crops, and claim status.", url: "https://pmfby.gov.in/" },
  { name: "NABARD — Kisan Credit Card & Rural Finance", desc: "Official NABARD agricultural credit & KCC scheme information.", url: "https://www.nabard.org/" },
  { name: "JanSamarth — National Portal for Credit-Linked Govt Schemes", desc: "Official GoI portal to check eligibility and apply for Kisan Credit Card (KCC) & agri-infrastructure loans.", url: "https://www.jansamarth.in/" },
];

export default function Insurance({ th, L }) {
  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 6px", color: th.tx }}>{L.insTitle}</h2>
      <p style={{ fontSize: 14, color: th.sub, margin: "0 0 16px" }}>
        Premium amounts and eligibility vary by district, crop, and bank terms. Verify directly on official portals below:
      </p>
      {OFFICIAL_FINANCE_PORTALS.map((p) => (
        <Card th={th} key={p.name} style={{ marginBottom: 10 }}>
          <strong style={{ color: th.tx, fontSize: 15 }}>{p.name}</strong>
          <p style={{ fontSize: 13, color: th.sub, margin: "6px 0 8px" }}>{p.desc}</p>
          <a href={p.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13, fontWeight: 700, color: th.ac }}>Open Official Portal ↗</a>
        </Card>
      ))}
    </div>
  );
}
