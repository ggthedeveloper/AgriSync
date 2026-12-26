import { Card } from "../components/UI";

const OFFICIAL_HUB_LINKS = [
  { name: "WDRA Registered Warehouses Directory", desc: "Check accredited warehouses & e-NWR receipt facilities across Indian districts.", url: "https://wdra.gov.in/" },
  { name: "Central Warehousing Corporation (CWC)", desc: "Official public warehousing capacity & cold-storage directory.", url: "https://cewacor.nic.in/" },
  { name: "SMAM / Custom Hiring Centre (CHC) Machinery Portal", desc: "Government of India portal for agricultural machinery subsidy & CHC centers.", url: "https://agrimachinery.nic.in/" },
  { name: "e-NAM Integrated Mandis & Logistics", desc: "Official APMC electronic auction and interstate trade directory.", url: "https://www.enam.gov.in/" },
];

export default function Hub({ th }) {
  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 6px", color: th.tx }}>Official Storage &amp; Machinery Directory</h2>
      <p style={{ fontSize: 14, color: th.sub, margin: "0 0 16px" }}>
        Private rental &amp; cold-storage marketplace listings are disabled because verified partner inventory feeds are not connected. Use official Government of India directories below:
      </p>
      {OFFICIAL_HUB_LINKS.map((item) => (
        <Card th={th} key={item.name} style={{ marginBottom: 10 }}>
          <strong style={{ color: th.tx, fontSize: 15 }}>{item.name}</strong>
          <p style={{ fontSize: 13, color: th.sub, margin: "6px 0 8px" }}>{item.desc}</p>
          <a href={item.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 13, fontWeight: 700, color: th.ac }}>Open Official Portal ↗</a>
        </Card>
      ))}
    </div>
  );
}
