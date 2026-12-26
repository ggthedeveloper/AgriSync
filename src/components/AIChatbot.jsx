import { useState, useEffect, useRef } from "react";
import { TR } from "../data/translations";
import { S } from "../utils/storage";
import { postJSON } from "../utils/api";
import { I } from "./Icons";

const LANG_CODES = { en: "en-IN", te: "te-IN", hi: "hi-IN", mr: "mr-IN", ta: "ta-IN" };
const UNAVAILABLE_MSG = "Verified data currently unavailable. The AI assistant backend could not be reached.";

export function AIChatbot({ lang = "en", th = {}, farm = null }) {
  const L = TR[lang] || TR.en;
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState(() => {
    const saved = S.get("chatbot_messages");
    return saved ? JSON.parse(saved) : [];
  });
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceSpeak, setVoiceSpeak] = useState(true);
  const [speechSupported, setSpeechSupported] = useState(false);

  const msgEndRef = useRef(null);
  const recRef = useRef(null);
  const sendQueryRef = useRef(null);

  useEffect(() => {
    msgEndRef.current?.scrollIntoView({ behavior: "smooth" });
    S.set("chatbot_messages", JSON.stringify(messages));
  }, [messages]);

  const sendQuery = async (rawText) => {
    const userPrompt = String(rawText || "").trim();
    if (!userPrompt || loading) return;

    setMessages((prev) => [...prev, { role: "user", text: userPrompt, timestamp: Date.now() }]);
    setInput("");
    setLoading(true);

    let replyText = UNAVAILABLE_MSG;
    try {
      const activeFarm = farm || S.get("farm", {});
      const data = await postJSON("/api/chat", { question: userPrompt, farm: activeFarm, language: lang }, 14000);
      if (data?.status === "success" && data.answer) {
        replyText = data.answer;
      }
      var citationsList = Array.isArray(data?.citations) ? data.citations : [];
    } catch {
      replyText = UNAVAILABLE_MSG;
    }

    setMessages((prev) => [...prev, { role: "bot", text: replyText, citations: typeof citationsList !== "undefined" ? citationsList : [], timestamp: Date.now() }]);
    setLoading(false);

    if (voiceSpeak && typeof window !== "undefined" && window.speechSynthesis) {
      try {
        window.speechSynthesis.cancel();
        const utt = new SpeechSynthesisUtterance(replyText.slice(0, 400));
        utt.lang = LANG_CODES[lang] || "en-IN";
        utt.rate = 0.95;
        window.speechSynthesis.speak(utt);
      } catch {}
    }
  };

  sendQueryRef.current = sendQuery;

  useEffect(() => {
    if (typeof window === "undefined") return;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { setSpeechSupported(false); return; }
    setSpeechSupported(true);
    const r = new SR();
    r.continuous = false;
    r.interimResults = true;
    r.lang = LANG_CODES[lang] || "en-IN";
    r.onresult = (e) => {
      const t = Array.from(e.results).map((x) => x[0].transcript).join("");
      setInput(t);
      if (e.results[e.results.length - 1].isFinal && t.trim()) {
        sendQueryRef.current?.(t.trim());
      }
    };
    r.onend = () => setListening(false);
    r.onerror = () => setListening(false);
    recRef.current = r;
  }, [lang]);

  const toggleMic = () => {
    if (!recRef.current) return;
    if (listening) {
      try { recRef.current.stop(); } catch {}
      setListening(false);
    } else {
      setListening(true);
      try { recRef.current.start(); } catch { setListening(false); }
    }
  };

  const clearChat = () => {
    setMessages([]);
    S.set("chatbot_messages", "[]");
    if (typeof window !== "undefined") window.speechSynthesis?.cancel();
  };

  return (
    <div style={{ position: "fixed", bottom: open ? "0" : "24px", right: open ? "0" : "20px", zIndex: open ? 1100 : 1000, width: open ? "min(390px, 100vw)" : "auto", fontFamily: "inherit" }}>
      <div style={{ width: open ? "100%" : "0", height: open ? "560px" : "0", background: th.card || th.bg || "#fff", borderRadius: "16px 16px 0 0", boxShadow: open ? "0 -4px 24px rgba(0,0,0,0.22)" : "none", display: "flex", flexDirection: "column", overflow: "hidden", transition: "all 0.25s", border: open ? `1px solid ${th.br || "#e2e8f0"}` : "none" }}>
        <div style={{ background: "linear-gradient(135deg, #16a34a, #0d9488)", color: "#fff", padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <I n="agriAi" size={20} color="#fff" />
            <div>
              <div style={{ fontWeight: 700, fontSize: 15 }}>AgriSync AI &amp; Voice</div>
              <div style={{ fontSize: 11, opacity: 0.85 }}>Verified PDF RAG · {lang.toUpperCase()}</div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
            <button onClick={() => { setVoiceSpeak((s) => !s); window.speechSynthesis?.cancel(); }} title={voiceSpeak ? "Mute voice reply" : "Enable voice reply"} style={{ background: voiceSpeak ? "rgba(255,255,255,0.28)" : "rgba(0,0,0,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 11, fontWeight: 700, cursor: "pointer" }}>
              {voiceSpeak ? "Voice On" : "Muted"}
            </button>
            <button onClick={clearChat} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 12, cursor: "pointer" }}>Clear</button>
            <button onClick={() => { setOpen(false); window.speechSynthesis?.cancel(); }} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 14, cursor: "pointer" }}>✕</button>
          </div>
        </div>

        <div style={{ flex: 1, overflowY: "auto", padding: "14px", display: "flex", flexDirection: "column", gap: 10 }}>
          {messages.length === 0 && (
            <div style={{ textAlign: "center", color: th.mt || "#666", marginTop: 22, fontSize: 13 }}>
              <div style={{ marginBottom: 10 }}>Ask or speak about verified Indian IPM practices (Rice, Cotton, Wheat).</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, justifyContent: "center" }}>
                {["rice leaf blast management", "wheat stripe rust", "धान पत्ती ब्लास्ट प्रबंधन"].map((q) => (
                  <button key={q} onClick={() => sendQuery(q)} style={{ padding: "5px 10px", borderRadius: 16, border: `1px solid ${th.br || "#cbd5e1"}`, background: th.al || "#f0fdf4", color: th.ac || "#16a34a", fontSize: 12, fontWeight: 600, cursor: "pointer" }}>
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((msg, i) => (
            <div key={i} style={{ display: "flex", justifyContent: msg.role === "user" ? "flex-end" : "flex-start" }}>
              <div style={{ maxWidth: "85%", padding: "10px 14px", borderRadius: 12, background: msg.role === "user" ? "#16a34a" : (th.sa || "#f1f5f9"), color: msg.role === "user" ? "#fff" : (th.tx || "#111"), fontSize: 13, lineHeight: 1.5, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                {msg.text}
                {Array.isArray(msg.citations) && msg.citations.length > 0 && (
                  <div style={{ marginTop: 8, paddingTop: 6, borderTop: "1px solid rgba(0,0,0,0.08)", display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {msg.citations.map((c, ci) => (
                      <a key={ci} href={c.source_url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 11, fontWeight: 700, color: "#15803d", textDecoration: "none", background: "rgba(22,163,74,0.1)", padding: "3px 7px", borderRadius: 6 }}>
                        {c.source_name}{c.page_number > 1 ? ` · p.${c.page_number}` : ""} ↗
                      </a>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          {loading && <div style={{ fontSize: 12, color: th.mt || "#666" }}>Searching verified DPPQS PDF passages...</div>}
          <div ref={msgEndRef} />
        </div>

        <div style={{ borderTop: `1px solid ${th.br || "#e2e8f0"}`, padding: "10px 12px", display: "flex", gap: 6, alignItems: "center" }}>
          {speechSupported && (
            <button onClick={toggleMic} title={listening ? "Stop listening" : "Speak question"} style={{ background: listening ? "#dc2626" : (th.al || "#f0fdf4"), color: listening ? "#fff" : (th.ac || "#16a34a"), border: `1px solid ${th.br || "#cbd5e1"}`, borderRadius: 8, padding: "8px 10px", fontWeight: 700, fontSize: 12, cursor: "pointer", flexShrink: 0, display: "inline-flex", alignItems: "center", gap: 4 }}>
              <I n="mic" size={14} color={listening ? "#fff" : (th.ac || "#16a34a")} />
              {listening ? "Stop" : "Mic"}
            </button>
          )}
          <input type="text" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && sendQuery(input)} placeholder={listening ? "Listening..." : "Ask or tap Mic..."} style={{ flex: 1, minWidth: 0, padding: "8px 10px", borderRadius: 8, border: `1px solid ${th.br || "#cbd5e1"}`, fontSize: 13, background: th.sa || "#fff", color: th.tx || "#111" }} />
          <button onClick={() => sendQuery(input)} disabled={loading || !input.trim()} style={{ background: "#16a34a", color: "#fff", border: "none", borderRadius: 8, padding: "8px 14px", fontWeight: 700, fontSize: 13, cursor: "pointer", flexShrink: 0 }}>Send</button>
        </div>
      </div>

      {!open && (
        <button onClick={() => setOpen(true)} style={{ width: 60, height: 60, borderRadius: "50%", background: "linear-gradient(135deg, #16a34a, #0d9488)", border: "none", color: "#fff", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 4px 20px rgba(22,163,74,0.45)" }} title={L.chatbot || "AI & Voice Assistant"}>
          <I n="agriAi" size={26} color="#fff" />
        </button>
      )}
    </div>
  );
}
