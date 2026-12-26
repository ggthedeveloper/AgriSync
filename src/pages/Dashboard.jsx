import { useState, useEffect } from "react";
import { I } from "../components/Icons";
import { Card, SL, Bdg } from "../components/UI";
import { getJSON } from "../utils/api";

const WIcon = ({ type, size = 18 }) => {
  const m = { rain: "cloudRain", cloud: "cloud", sun: "sun" };
  const c = { rain: "#60a5fa", cloud: "#94a3b8", sun: "#f59e0b" };
  return <I n={m[type] || "sun"} size={size} color={c[type] || "#f59e0b"} />;
};

export default function Dashboard({ th, L, user, farm, LocBar }) {
  const [liveWT, setLiveWT] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    getJSON(`/api/weather/live?loc=${encodeURIComponent(farm.loc || "")}`, 7000)
      .then((d) => {
        if (!active) return;
        setLiveWT(d);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setLiveWT({ available: false, message: "Verified data currently unavailable." });
        setLoading(false);
      });
    return () => { active = false; };
  }, [farm.loc]);

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <h2 style={{ fontSize: "clamp(20px,5vw,24px)", fontWeight: 800, margin: "0 0 4px", color: th.tx }}>
          {L.morning} {user.name.split(" ")[0]}!
        </h2>
        <p style={{ fontSize: 14, color: th.sub, margin: 0 }}>
          {farm.name} · {farm.loc} · {farm.acres} {L.acres} · {farm.soil} Soil ({farm.season})
        </p>
      </div>

      {LocBar && <LocBar />}

      <Card th={th}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
          <SL th={th}>{L.weather} — {farm.loc}</SL>
          {loading ? (
            <span style={{ fontSize: 12, color: th.mt }}>Fetching live forecast...</span>
          ) : liveWT?.available ? (
            <Bdg color="#16a34a" style={{ fontSize: 11 }}>Open-Meteo Forecast</Bdg>
          ) : (
            <Bdg color="#dc2626" style={{ fontSize: 11 }}>Unavailable</Bdg>
          )}
        </div>

        {liveWT?.available ? (
          <div>
            <div className="as-weather-row">
              <div>
                <div className="as-weather-temp" style={{ color: th.tx }}>{liveWT.t}°C</div>
                <div style={{ fontSize: 15, color: th.sub, marginTop: 6 }}>{liveWT.c}</div>
              </div>
              <div style={{ textAlign: "right", display: "flex", flexDirection: "column", gap: 6 }}>
                {[
                  [L.humidity, `${liveWT.h}%`, "#38bdf8", "droplets"],
                  [L.wind, `${liveWT.w} km/h`, "#94a3b8", "wind"],
                  [L.rainChance, `${liveWT.r}%`, "#60a5fa", "cloudRain"],
                ].map(([k, v, c, n]) => (
                  <div key={k} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 13, color: th.sub, justifyContent: "flex-end" }}>
                    <I n={n} size={13} color={c} />{k}: <strong style={{ color: th.tx }}>{v}</strong>
                  </div>
                ))}
              </div>
            </div>

            {Array.isArray(liveWT.f) && liveWT.f.length > 0 && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 6, marginTop: 14 }}>
                {liveWT.f.map(([day, temp, ic], i) => (
                  <div key={i} style={{ background: th.sa, borderRadius: 10, padding: "8px 4px", textAlign: "center", border: `1px solid ${th.br}` }}>
                    <div style={{ fontSize: 11, color: th.mt, marginBottom: 4 }}>{day}</div>
                    <WIcon type={ic} size={18} />
                    <div style={{ fontSize: 13, fontWeight: 700, color: th.tx, marginTop: 4 }}>{temp}°C</div>
                  </div>
                ))}
              </div>
            )}

            <div style={{ marginTop: 12, padding: 10, borderRadius: 10, background: th.sa, fontSize: 12, color: th.mt, lineHeight: 1.5 }}>
              <div><strong>Source:</strong> {liveWT.source} · Retrieved: {new Date(liveWT.retrieved_at).toLocaleString()}</div>
              <div><strong>Notice:</strong> {liveWT.data_type}. <a href="https://mausam.imd.gov.in/" target="_blank" rel="noopener noreferrer" style={{ color: th.ac }}>Check Official IMD Alerts ↗</a></div>
            </div>
          </div>
        ) : (
          <div style={{ padding: 14, borderRadius: 10, background: th.sa, color: th.sub, fontSize: 14 }}>
            {liveWT?.message || "Verified data currently unavailable."}
          </div>
        )}
      </Card>
    </div>
  );
}
