import { useState } from "react";
import { AP_REG, OT_REG } from "../data/constants";
import { TR, LANGS } from "../data/translations";
import { S } from "../utils/storage";
import { postJSON } from "../utils/api";
import { I } from "../components/Icons";

export default function Auth({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [lang, setLang] = useState(() => S.get("lang", "en"));
  const L = TR[lang] || TR.en;
  const [fm, setFm] = useState({ name:"", ph:"", pw:"", cpw:"", acres:"5", loc:"Guntur", state:"", soil:"Black", wsrc:"Canal", farm:"" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPw, setShowPw] = useState(false);
  const set = (k, v) => { setFm(f => ({ ...f, [k]: v })); setErr(""); };

  const doLogin = async () => {
    if (!fm.ph || !fm.pw) return setErr("Please enter mobile number and password");
    setBusy(true); setErr("");
    try {
      const res = await postJSON("/api/auth/login", { phone: fm.ph.trim(), password: fm.pw }, 8000);
      if (res?.status === "success" && res.token && res.user) {
        S.set("auth_token", res.token);
        const primary = res.user.farms?.[0] || {};
        onLogin({
          id: res.user.id,
          name: res.user.name,
          ph: res.user.phone,
          acres: String(primary.acres || "5"),
          loc: primary.district || "Guntur",
          state: primary.state || "",
          soil: primary.soil_type || "Black",
          wsrc: primary.water_source || "Canal",
          farm: primary.name || `${res.user.name}'s Farm`,
          farms: res.user.farms || [],
        }, lang);
        return;
      }
      setErr(res?.message || "Invalid mobile number or password");
    } catch (e) {
      setErr(e?.message || "Authentication service unavailable. Please ensure the backend server is running.");
    } finally {
      setBusy(false);
    }
  };

  const doSignup = async () => {
    if (!fm.name || !fm.ph || !fm.pw || !fm.cpw) return setErr("Fill all required fields");
    if (!/^\d{10}$/.test(fm.ph.trim())) return setErr("Enter valid 10-digit mobile number");
    if (fm.pw.length < 6) return setErr("Password must be at least 6 characters");
    if (fm.pw !== fm.cpw) return setErr("Passwords do not match");
    setBusy(true); setErr("");
    try {
      const res = await postJSON("/api/auth/register", {
        name: fm.name.trim(),
        phone: fm.ph.trim(),
        password: fm.pw,
        language: lang,
        farm: {
          name: fm.farm || `${fm.name.trim()}'s Farm`,
          district: fm.loc,
          state: fm.state,
          acres: parseFloat(fm.acres) || 5,
          soil_type: fm.soil,
          water_source: fm.wsrc,
          season: "Kharif",
        },
      }, 8000);
      if (res?.status === "success" && res.token && res.user) {
        S.set("auth_token", res.token);
        const primary = res.user.farms?.[0] || {};
        onLogin({
          id: res.user.id,
          name: res.user.name,
          ph: res.user.phone,
          acres: String(primary.acres || fm.acres || "5"),
          loc: primary.district || fm.loc,
          state: primary.state || fm.state,
          soil: primary.soil_type || fm.soil,
          wsrc: primary.water_source || fm.wsrc,
          farm: primary.name || `${res.user.name}'s Farm`,
          farms: res.user.farms || [],
        }, lang);
        return;
      }
      setErr(res?.message || "Registration failed");
    } catch (e) {
      setErr(e?.message || "Registration service unavailable.");
    } finally {
      setBusy(false);
    }
  };

  const iSt = { width:"100%", background:"rgba(0,0,0,0.3)", border:"1px solid rgba(255,255,255,0.14)", borderRadius:11, padding:"12px 14px", color:"#fff", fontSize:15, fontFamily:"inherit", outline:"none", boxSizing:"border-box" };
  const lbl = { fontSize:13, fontWeight:600, color:"rgba(255,255,255,0.55)", display:"block", marginBottom:6 };

  return (
    <div style={{ minHeight:"100vh", background:"linear-gradient(155deg,#030d04 0%,#071808 40%,#0a2e0e 70%,#030d04 100%)", display:"flex", flexDirection:"column", alignItems:"center", justifyContent:"center", fontFamily:"'DM Sans',system-ui,sans-serif", padding:20, overflow:"hidden" }}>
      <div style={{ position:"fixed", top:16, right:16, display:"flex", gap:4, background:"rgba(0,0,0,0.35)", borderRadius:20, padding:4, zIndex:10 }}>
        {LANGS.map(lk => (
          <button key={lk.code} onClick={() => { setLang(lk.code); S.set("lang", lk.code); }}
            style={{ background:lang===lk.code?"rgba(22,163,74,0.85)":"transparent", border:"none", color:"#fff", borderRadius:14, padding:"4px 10px", fontSize:12, fontWeight:700, cursor:"pointer", fontFamily:"inherit" }}>
            {lk.label}
          </button>
        ))}
      </div>

      <div style={{ textAlign:"center", marginBottom:24 }}>
        <div style={{ width:68, height:68, borderRadius:20, background:"linear-gradient(135deg,#16a34a,#0a4a1f)", display:"flex", alignItems:"center", justifyContent:"center", margin:"0 auto 12px" }}>
          <I n="leaf" size={34} color="#fff" />
        </div>
        <h1 style={{ fontSize:"clamp(24px,7vw,32px)", fontWeight:900, color:"#fff", margin:"0 0 6px" }}>{L.app}</h1>
        <p style={{ fontSize:14, color:"rgba(255,255,255,0.55)", margin:0 }}>{L.tag}</p>
      </div>

      <div style={{ width:"100%", maxWidth:420, background:"rgba(255,255,255,0.06)", border:"1px solid rgba(255,255,255,0.12)", borderRadius:20, padding:24, backdropFilter:"blur(14px)" }}>
        <div style={{ display:"flex", gap:8, marginBottom:18 }}>
          {[["login","Sign In"],["signup","Register Farmer"]].map(([k,t]) => (
            <button key={k} onClick={() => { setMode(k); setErr(""); }} style={{ flex:1, padding:"10px", borderRadius:10, border:"none", background:mode===k?"#16a34a":"rgba(255,255,255,0.08)", color:"#fff", fontWeight:700, cursor:"pointer" }}>{t}</button>
          ))}
        </div>

        {mode === "login" ? (
          <div>
            <div style={{ marginBottom:12 }}>
              <label style={lbl}>Mobile Number (10 digits)</label>
              <input style={iSt} value={fm.ph} onChange={e => set("ph", e.target.value)} placeholder="10-digit mobile number" maxLength={10} />
            </div>
            <div style={{ marginBottom:12 }}>
              <label style={lbl}>Password</label>
              <div style={{ position:"relative" }}>
                <input style={iSt} type={showPw?"text":"password"} value={fm.pw} onChange={e => set("pw", e.target.value)} placeholder="Enter password" onKeyDown={e => e.key==="Enter" && doLogin()} />
                <button type="button" onClick={() => setShowPw(s => !s)} style={{ position:"absolute", right:10, top:"50%", transform:"translateY(-50%)", background:"none", border:"none", color:"rgba(255,255,255,0.6)", cursor:"pointer" }}>{showPw?"Hide":"Show"}</button>
              </div>
            </div>
            {err && <div style={{ color:"#fca5a5", fontSize:13, marginBottom:12 }}>{err}</div>}
            <button disabled={busy} onClick={doLogin} style={{ width:"100%", padding:"13px", borderRadius:12, border:"none", background:"#16a34a", color:"#fff", fontWeight:800, fontSize:15, cursor:"pointer" }}>{busy?"Signing in...":"Sign In"}</button>
          </div>
        ) : (
          <div>
            <div style={{ marginBottom:10 }}>
              <label style={lbl}>Farmer Full Name</label>
              <input style={iSt} value={fm.name} onChange={e => set("name", e.target.value)} placeholder="Full name" />
            </div>
            <div style={{ marginBottom:10 }}>
              <label style={lbl}>Mobile Number (10 digits)</label>
              <input style={iSt} value={fm.ph} onChange={e => set("ph", e.target.value)} placeholder="10-digit mobile" maxLength={10} />
            </div>
            <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:10, marginBottom:10 }}>
              <div>
                <label style={lbl}>District / Location</label>
                <select style={iSt} value={fm.loc} onChange={e => set("loc", e.target.value)}>
                  {[...AP_REG, ...OT_REG].map(r => <option key={r} value={r} style={{ color:"#111" }}>{r}</option>)}
                </select>
              </div>
              <div>
                <label style={lbl}>Soil Type</label>
                <select style={iSt} value={fm.soil} onChange={e => set("soil", e.target.value)}>
                  {["Black","Alluvial","Red","Sandy","Laterite","Mountain"].map(s => <option key={s} value={s} style={{ color:"#111" }}>{s}</option>)}
                </select>
              </div>
            </div>
            <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:10, marginBottom:10 }}>
              <div>
                <label style={lbl}>Password (6+ chars)</label>
                <input style={iSt} type="password" value={fm.pw} onChange={e => set("pw", e.target.value)} placeholder="Min 6 chars" />
              </div>
              <div>
                <label style={lbl}>Confirm Password</label>
                <input style={iSt} type="password" value={fm.cpw} onChange={e => set("cpw", e.target.value)} placeholder="Confirm" />
              </div>
            </div>
            {err && <div style={{ color:"#fca5a5", fontSize:13, marginBottom:12 }}>{err}</div>}
            <button disabled={busy} onClick={doSignup} style={{ width:"100%", padding:"13px", borderRadius:12, border:"none", background:"#16a34a", color:"#fff", fontWeight:800, fontSize:15, cursor:"pointer" }}>{busy?"Creating account...":"Create Account"}</button>
          </div>
        )}
      </div>
    </div>
  );
}
