import { useState, useEffect, useRef } from "react";
import { TR } from "../data/translations";
import { S } from "../utils/storage";
import { postJSON } from "../utils/api";
import { I } from "./Icons";

const UNAVAILABLE_MSG = "Verified data currently unavailable. The AI assistant backend could not be reached.";

export function AIChatbot({ lang = "en", th = {} }) {
  const L = TR[lang] || TR.en;
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState(() => {
    const saved = S.get("chatbot_messages");
    return saved ? JSON.parse(saved) : [];
  });
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const msgEndRef = useRef(null);

  useEffect(() => {
    msgEndRef.current?.scrollIntoView({ behavior: "smooth" });
    S.set("chatbot_messages", JSON.stringify(messages));
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const userPrompt = input.trim();
    setMessages((prev) => [...prev, { role: "user", text: userPrompt, timestamp: Date.now() }]);
    setInput("");
    setLoading(true);

    try {
      const farm = S.get("farm", {});
      const data = await postJSON("/api/chat", { question: userPrompt, farm, language: lang }, 14000);
      if (data?.status === "success" && data.answer) {
        const cites = (data.citations || []).map(c => `${c.source_name} (${c.source_url})`).join(" | ");
        const fullTxt = cites ? `${data.answer}\n\nSources: ${cites}` : data.answer;
        setMessages((prev) => [...prev, { role: "bot", text: fullTxt, timestamp: Date.now() }]);
      } else {
        setMessages((prev) => [...prev, { role: "bot", text: UNAVAILABLE_MSG, timestamp: Date.now() }]);
      }
    } catch {
      setMessages((prev) => [...prev, { role: "bot", text: UNAVAILABLE_MSG, timestamp: Date.now() }]);
    } finally {
      setLoading(false);
    }
  };

  const clearChat = () => {
    setMessages([]);
    S.set("chatbot_messages", "[]");
  };

  return (
    <div style={{ position: "fixed", bottom: open ? "0" : "160px", right: open ? "0" : "20px", zIndex: open ? 1100 : 999, width: open ? "min(380px, 100vw)" : "auto", fontFamily: "inherit" }}>
      <div style={{ width: open ? "100%" : "0", height: open ? "560px" : "0", background: th.bg || "#fff", borderRadius: "16px 16px 0 0", boxShadow: open ? "0 -4px 20px rgba(0,0,0,0.15)" : "none", display: "flex", flexDirection: "column", overflow: "hidden", transition: "all 0.25s" }}>
        <div style={{ background: "linear-gradient(135deg, #2ecc71, #27ae60)", color: "#fff", padding: "14px 16px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <I n="robot" size={20} color="#fff" />
            <span style={{ fontWeight: 700, fontSize: 15 }}>AgriSync AI Assistant</span>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button onClick={clearChat} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 12, cursor: "pointer" }}>Clear</button>
            <button onClick={() => setOpen(false)} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 14, cursor: "pointer" }}>✕</button>
          </div>
        </div>

        <div style={{ flex: 1, overflowY: "auto", padding: "14px", display: "flex", flexDirection: "column", gap: 10 }}>
          {messages.length === 0 && (
            <div style={{ textAlign: "center", color: th.mt || "#666", marginTop: 32, fontSize: 13 }}>
              Ask about verified Indian government schemes or ICAR crop pathology. Unverified queries are refused.
            </div>
          )}
          {messages.map((msg, i) => (
            <div key={i} style={{ display: "flex", justifyContent: msg.role === "user" ? "flex-end" : "flex-start" }}>
              <div style={{ maxWidth: "82%", padding: "10px 14px", borderRadius: 12, background: msg.role === "user" ? "#2ecc71" : (th.sa || "#f1f5f9"), color: msg.role === "user" ? "#fff" : (th.tx || "#111"), fontSize: 13, lineHeight: 1.5, whiteSpace: "pre-wrap" }}>
                {msg.text}
              </div>
            </div>
          ))}
          {loading && <div style={{ fontSize: 12, color: th.mt || "#666" }}>Checking verified documents...</div>}
          <div ref={msgEndRef} />
        </div>

        <div style={{ borderTop: `1px solid ${th.br || "#e2e8f0"}`, padding: "10px 12px", display: "flex", gap: 8 }}>
          <input type="text" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && handleSend()} placeholder="Ask a question..." style={{ flex: 1, padding: "8px 12px", borderRadius: 8, border: `1px solid ${th.br || "#cbd5e1"}`, fontSize: 13, background: th.sa || "#fff", color: th.tx || "#111" }} />
          <button onClick={handleSend} disabled={loading || !input.trim()} style={{ background: "#2ecc71", color: "#fff", border: "none", borderRadius: 8, padding: "8px 14px", fontWeight: 700, fontSize: 13, cursor: "pointer" }}>Send</button>
        </div>
      </div>

      {!open && (
        <button onClick={() => setOpen(true)} style={{ width: 56, height: 56, borderRadius: "50%", background: "linear-gradient(135deg, #2ecc71, #27ae60)", border: "none", color: "#fff", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 4px 14px rgba(46,204,113,0.4)" }} title={L.chatbot || "AI Assistant"}>
          <I n="robot" size={24} color="#fff" />
        </button>
      )}
    </div>
  );
}
