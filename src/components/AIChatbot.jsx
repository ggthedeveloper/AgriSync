import { useState, useEffect, useRef } from "react";
import { TR } from "../data/translations";
import { S } from "../utils/storage";
import { postJSON } from "../utils/api";
import { I } from "./Icons";

const LANG_CODES = { en: "en-IN", te: "te-IN", hi: "hi-IN", mr: "mr-IN", ta: "ta-IN" };
const UNAVAILABLE_MSG = "Verified data currently unavailable. The AI assistant backend could not be reached.";

function toSpokenText(text) {
  return String(text || "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/^\s*[-*•]\s+/gm, "")
    .replace(/[`#*]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 750);
}

function renderFormattedText(text) {
  const lines = String(text || "").split("\n");
  return lines.map((line, li) => {
    const normalized = line.replace(/^\s*\*\s+/, "• ");
    const parts = normalized.split(/(\*\*[^*]+\*\*)/g);
    return (
      <span key={li}>
        {parts.map((part, pi) =>
          part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
            <strong key={pi}>{part.slice(2, -2)}</strong>
          ) : (
            <span key={pi}>{part}</span>
          )
        )}
        {li < lines.length - 1 ? <br /> : null}
      </span>
    );
  });
}

function formatCallTime(sec) {
  const m = String(Math.floor(sec / 60)).padStart(2, "0");
  const s = String(sec % 60).padStart(2, "0");
  return `${m}:${s}`;
}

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

  // Live 1-on-1 conversation state
  const [liveMode, setLiveMode] = useState(false);
  const [liveState, setLiveState] = useState("idle"); // idle | listening | thinking | speaking | paused | error
  const [micMuted, setMicMuted] = useState(false);
  const [interimText, setInterimText] = useState("");
  const [lastHeard, setLastHeard] = useState("");
  const [liveReply, setLiveReply] = useState(null);
  const [liveError, setLiveError] = useState("");
  const [callSeconds, setCallSeconds] = useState(0);

  const msgEndRef = useRef(null);
  const recRef = useRef(null);
  const liveRecRef = useRef(null);
  const sendQueryRef = useRef(null);
  const messagesRef = useRef(messages);
  const liveModeRef = useRef(liveMode);
  const micMutedRef = useRef(micMuted);
  const loadingRef = useRef(loading);
  const speakingRef = useRef(false);
  const turnLockRef = useRef(false);
  const langRef = useRef(lang);
  const ttsTimerRef = useRef(null);
  const rearmTimerRef = useRef(null);

  messagesRef.current = messages;
  liveModeRef.current = liveMode;
  micMutedRef.current = micMuted;
  loadingRef.current = loading;
  langRef.current = lang;

  useEffect(() => {
    msgEndRef.current?.scrollIntoView({ behavior: "smooth" });
    S.set("chatbot_messages", JSON.stringify(messages));
  }, [messages]);

  useEffect(() => {
    if (!liveMode) return;
    const id = setInterval(() => setCallSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [liveMode]);

  const stopSpeech = () => {
    if (ttsTimerRef.current) {
      clearTimeout(ttsTimerRef.current);
      ttsTimerRef.current = null;
    }
    speakingRef.current = false;
    if (typeof window !== "undefined") {
      try { window.speechSynthesis?.cancel(); } catch {}
    }
  };

  const stopLiveRecognition = () => {
    if (rearmTimerRef.current) {
      clearTimeout(rearmTimerRef.current);
      rearmTimerRef.current = null;
    }
    if (liveRecRef.current) {
      try { liveRecRef.current.abort(); } catch {}
      liveRecRef.current = null;
    }
    setListening(false);
  };

  const startLiveListening = () => {
    if (!liveModeRef.current || micMutedRef.current || turnLockRef.current || loadingRef.current || speakingRef.current) {
      return;
    }
    if (typeof window === "undefined") return;
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      setLiveState("paused");
      setLiveError("Live voice mic isn't supported in this browser. Type below and AgriSync will answer aloud.");
      return;
    }
    if (liveRecRef.current) return;

    try {
      const r = new SR();
      r.continuous = false;
      r.interimResults = true;
      r.lang = LANG_CODES[langRef.current] || "en-IN";

      r.onstart = () => {
        if (!liveModeRef.current) {
          try { r.abort(); } catch {}
          return;
        }
        setListening(true);
        setLiveState("listening");
        setLiveError("");
      };

      r.onresult = (e) => {
        const transcript = Array.from(e.results).map((x) => x[0].transcript).join("").trim();
        setInterimText(transcript);
        const lastRes = e.results[e.results.length - 1];
        if (lastRes?.isFinal && transcript) {
          turnLockRef.current = true;
          setInterimText("");
          try { r.stop(); } catch {}
          liveRecRef.current = null;
          setListening(false);
          sendQueryRef.current?.(transcript, { fromLiveVoice: true });
        }
      };

      r.onerror = (ev) => {
        const code = ev?.error || "";
        liveRecRef.current = null;
        setListening(false);
        if (code === "not-allowed" || code === "service-not-allowed") {
          setMicMuted(true);
          micMutedRef.current = true;
          setLiveState("error");
          setLiveError("Microphone access was denied. Allow mic permissions or type below to talk.");
        }
      };

      r.onend = () => {
        liveRecRef.current = null;
        setListening(false);
        setInterimText("");
        if (liveModeRef.current && !micMutedRef.current && !turnLockRef.current && !speakingRef.current && !loadingRef.current) {
          rearmTimerRef.current = setTimeout(() => {
            rearmTimerRef.current = null;
            startLiveListening();
          }, 280);
        }
      };

      liveRecRef.current = r;
      r.start();
    } catch {
      liveRecRef.current = null;
      setListening(false);
      setLiveState("paused");
    }
  };

  const speakText = (text, onComplete) => {
    const clean = toSpokenText(text);
    const shouldSpeak = voiceSpeak || liveModeRef.current;
    if (!shouldSpeak || !clean || typeof window === "undefined" || !window.speechSynthesis) {
      onComplete?.();
      return;
    }

    stopSpeech();
    try {
      const utt = new SpeechSynthesisUtterance(clean);
      const targetLang = LANG_CODES[langRef.current] || "en-IN";
      utt.lang = targetLang;
      utt.rate = 0.96;

      const voices = window.speechSynthesis.getVoices?.() || [];
      const exact = voices.find((v) => v.lang?.toLowerCase() === targetLang.toLowerCase());
      const prefix = voices.find((v) => v.lang?.toLowerCase().startsWith(targetLang.slice(0, 2).toLowerCase()));
      if (exact || prefix) utt.voice = exact || prefix;

      let finished = false;
      const finish = () => {
        if (finished) return;
        finished = true;
        if (ttsTimerRef.current) {
          clearTimeout(ttsTimerRef.current);
          ttsTimerRef.current = null;
        }
        speakingRef.current = false;
        onComplete?.();
      };

      utt.onend = finish;
      utt.onerror = finish;
      speakingRef.current = true;
      if (liveModeRef.current) setLiveState("speaking");
      window.speechSynthesis.speak(utt);

      // Watchdog fallback in case browser speechSynthesis drops onend
      const approxMs = Math.min(24000, Math.max(4500, clean.split(/\s+/).length * 520));
      ttsTimerRef.current = setTimeout(finish, approxMs);
    } catch {
      speakingRef.current = false;
      onComplete?.();
    }
  };

  const sendQuery = async (rawText, opts = {}) => {
    const userPrompt = String(rawText || "").trim();
    if (!userPrompt || loadingRef.current) {
      turnLockRef.current = false;
      return;
    }

    const isLiveTurn = Boolean(opts.fromLiveVoice || liveModeRef.current);
    turnLockRef.current = true;
    stopSpeech();
    if (isLiveTurn) {
      stopLiveRecognition();
      setLastHeard(userPrompt);
      setLiveState("thinking");
      setLiveError("");
    }

    const recentHistory = messagesRef.current.slice(-6).map((m) => ({
      role: m.role,
      text: String(m.text || "").slice(0, 260),
    }));

    setMessages((prev) => [...prev, { role: "user", text: userPrompt, timestamp: Date.now() }]);
    setInput("");
    setLoading(true);
    loadingRef.current = true;

    let replyText = UNAVAILABLE_MSG;
    let citationsList = [];
    try {
      const activeFarm = farm || S.get("farm", {});
      const data = await postJSON(
        "/api/chat",
        {
          question: userPrompt,
          farm: activeFarm,
          language: lang,
          history: recentHistory,
          voice_mode: isLiveTurn,
        },
        14000
      );
      if (data?.status === "success" && data.answer) {
        replyText = data.answer;
      }
      citationsList = Array.isArray(data?.citations) ? data.citations : [];
    } catch {
      replyText = UNAVAILABLE_MSG;
    }

    setMessages((prev) => [...prev, { role: "bot", text: replyText, citations: citationsList, timestamp: Date.now() }]);
    if (isLiveTurn) {
      setLiveReply({ text: replyText, citations: citationsList });
    }
    setLoading(false);
    loadingRef.current = false;
    turnLockRef.current = false;

    speakText(replyText, () => {
      if (liveModeRef.current) {
        if (micMutedRef.current) {
          setLiveState("paused");
        } else {
          startLiveListening();
        }
      }
    });
  };

  sendQueryRef.current = sendQuery;

  // Standard single-turn mic in normal chat mode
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
    r.onend = () => { if (!liveModeRef.current) setListening(false); };
    r.onerror = () => { if (!liveModeRef.current) setListening(false); };
    recRef.current = r;
  }, [lang]);

  useEffect(() => {
    return () => {
      liveModeRef.current = false;
      stopLiveRecognition();
      stopSpeech();
    };
  }, []);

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

  const startLiveCall = () => {
    try { recRef.current?.abort(); } catch {}
    stopLiveRecognition();
    stopSpeech();
    setOpen(true);
    setLiveMode(true);
    liveModeRef.current = true;
    setMicMuted(false);
    micMutedRef.current = false;
    turnLockRef.current = false;
    setCallSeconds(0);
    setInterimText("");
    setLiveError("");

    const latestBot = [...messagesRef.current].reverse().find((m) => m.role === "bot");
    if (latestBot) {
      setLiveReply({ text: latestBot.text, citations: latestBot.citations || [] });
      setTimeout(() => startLiveListening(), 150);
    } else {
      const intro = "Namaste! I am listening. Ask me about weather, crops, schemes, or anything on your mind.";
      setLiveReply({ text: intro, citations: [] });
      speakText(intro, () => {
        if (liveModeRef.current && !micMutedRef.current) startLiveListening();
      });
    }
  };

  const endLiveCall = () => {
    liveModeRef.current = false;
    turnLockRef.current = false;
    stopLiveRecognition();
    stopSpeech();
    setLiveMode(false);
    setLiveState("idle");
    setInterimText("");
    setMicMuted(false);
    micMutedRef.current = false;
  };

  const toggleLiveMute = () => {
    if (micMutedRef.current) {
      setMicMuted(false);
      micMutedRef.current = false;
      setLiveError("");
      if (!speakingRef.current && !loadingRef.current) startLiveListening();
    } else {
      setMicMuted(true);
      micMutedRef.current = true;
      stopLiveRecognition();
      if (!speakingRef.current && !loadingRef.current) setLiveState("paused");
    }
  };

  const interruptAndSpeak = () => {
    stopSpeech();
    setMicMuted(false);
    micMutedRef.current = false;
    setLiveError("");
    turnLockRef.current = false;
    stopLiveRecognition();
    setTimeout(() => startLiveListening(), 80);
  };

  const clearChat = () => {
    setMessages([]);
    setLiveReply(null);
    setLastHeard("");
    setInterimText("");
    S.set("chatbot_messages", "[]");
    stopSpeech();
  };

  const statusMeta = {
    listening: { label: "Listening to you...", dot: "#22c55e", bg: "rgba(34,197,94,0.14)", ring: "#16a34a" },
    thinking:  { label: "Thinking & checking verified sources...", dot: "#f59e0b", bg: "rgba(245,158,11,0.14)", ring: "#d97706" },
    speaking:  { label: "AgriSync AI speaking · Tap Mic to interrupt", dot: "#14b8a6", bg: "rgba(20,184,166,0.14)", ring: "#0d9488" },
    paused:    { label: "Mic paused · Tap Resume or type below", dot: "#94a3b8", bg: "rgba(148,163,184,0.15)", ring: "#64748b" },
    error:     { label: "Voice access needed", dot: "#ef4444", bg: "rgba(239,68,68,0.12)", ring: "#dc2626" },
    idle:      { label: "Ready", dot: "#16a34a", bg: "rgba(22,163,74,0.1)", ring: "#16a34a" },
  }[liveState] || { label: "Ready", dot: "#16a34a", bg: "rgba(22,163,74,0.1)", ring: "#16a34a" };

  return (
    <div style={{ position: "fixed", bottom: open ? "0" : "24px", right: open ? "0" : "20px", zIndex: open ? 1100 : 1000, width: open ? "min(400px, 100vw)" : "auto", fontFamily: "inherit" }}>
      <style>{`
        @keyframes asLivePulse { 0% { transform: scale(1); opacity: 0.7; } 70% { transform: scale(1.36); opacity: 0; } 100% { transform: scale(1.36); opacity: 0; } }
        @keyframes asVoiceWave { 0%, 100% { height: 8px; } 50% { height: 24px; } }
      `}</style>

      <div style={{ width: open ? "100%" : "0", height: open ? "580px" : "0", background: th.card || th.bg || "#fff", borderRadius: "16px 16px 0 0", boxShadow: open ? "0 -4px 28px rgba(0,0,0,0.24)" : "none", display: "flex", flexDirection: "column", overflow: "hidden", transition: "all 0.25s", border: open ? `1px solid ${th.br || "#e2e8f0"}` : "none" }}>
        {/* Header */}
        <div style={{ background: liveMode ? "linear-gradient(135deg, #065f46, #0f766e)" : "linear-gradient(135deg, #16a34a, #0d9488)", color: "#fff", padding: "12px 14px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
            <I n="agriAi" size={20} color="#fff" />
            <div style={{ minWidth: 0 }}>
              <div style={{ fontWeight: 700, fontSize: 14, display: "flex", alignItems: "center", gap: 6 }}>
                <span>AgriSync AI &amp; Voice</span>
                {liveMode && (
                  <span style={{ fontSize: 10, fontWeight: 800, background: "#ef4444", padding: "2px 6px", borderRadius: 999, letterSpacing: 0.4 }}>
                    LIVE · {formatCallTime(callSeconds)}
                  </span>
                )}
              </div>
              <div style={{ fontSize: 11, opacity: 0.86 }}>
                {liveMode ? `1-on-1 Voice Session · ${lang.toUpperCase()}` : `Verified PDF RAG · ${lang.toUpperCase()}`}
              </div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 5, alignItems: "center", flexShrink: 0 }}>
            <button
              onClick={() => (liveMode ? endLiveCall() : startLiveCall())}
              title={liveMode ? "Switch back to text chat" : "Start live 1-on-1 voice conversation"}
              style={{
                background: liveMode ? "#fef2f2" : "rgba(255,255,255,0.24)",
                color: liveMode ? "#b91c1c" : "#fff",
                border: "none",
                borderRadius: 6,
                padding: "4px 8px",
                fontSize: 11,
                fontWeight: 800,
                cursor: "pointer",
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
              }}
            >
              <I n="phone" size={12} color={liveMode ? "#b91c1c" : "#fff"} />
              {liveMode ? "Chat" : "Live 1-on-1"}
            </button>
            {!liveMode && (
              <>
                <button onClick={() => { setVoiceSpeak((s) => !s); stopSpeech(); }} title={voiceSpeak ? "Mute voice reply" : "Enable voice reply"} style={{ background: voiceSpeak ? "rgba(255,255,255,0.24)" : "rgba(0,0,0,0.22)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 7px", fontSize: 11, fontWeight: 700, cursor: "pointer" }}>
                  {voiceSpeak ? "Voice On" : "Muted"}
                </button>
                <button onClick={clearChat} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 7px", fontSize: 11, cursor: "pointer" }}>Clear</button>
              </>
            )}
            <button onClick={() => { if (liveMode) endLiveCall(); else stopSpeech(); setOpen(false); }} style={{ background: "rgba(255,255,255,0.2)", border: "none", color: "#fff", borderRadius: 6, padding: "4px 8px", fontSize: 13, cursor: "pointer" }}>✕</button>
          </div>
        </div>

        {/* Live 1-on-1 Voice Conversation Panel */}
        {liveMode ? (
          <div style={{ flex: 1, display: "flex", flexDirection: "column", justifyContent: "space-between", padding: "14px", background: th.sa || "#f8fafc", overflow: "hidden" }}>
            {/* Status Pill */}
            <div style={{ display: "flex", justifyContent: "center" }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 7, padding: "5px 12px", borderRadius: 999, background: statusMeta.bg, color: th.tx || "#0f172a", fontSize: 12, fontWeight: 700 }}>
                <span style={{ width: 8, height: 8, borderRadius: "50%", background: statusMeta.dot }} />
                <span>{statusMeta.label}</span>
              </div>
            </div>

            {/* Center Animated Voice Orb */}
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", margin: "10px 0" }}>
              <div style={{ position: "relative", width: 108, height: 108, display: "flex", alignItems: "center", justifyContent: "center" }}>
                {(liveState === "listening" || liveState === "speaking") && (
                  <div style={{ position: "absolute", inset: 0, borderRadius: "50%", border: `3px solid ${statusMeta.ring}`, animation: "asLivePulse 1.5s infinite ease-out" }} />
                )}
                <button
                  onClick={interruptAndSpeak}
                  title="Tap to speak or interrupt"
                  style={{
                    width: 88,
                    height: 88,
                    borderRadius: "50%",
                    border: "none",
                    cursor: "pointer",
                    background: `linear-gradient(135deg, ${statusMeta.ring}, #0f766e)`,
                    color: "#fff",
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 4,
                    boxShadow: "0 8px 24px rgba(15,118,110,0.28)",
                  }}
                >
                  {liveState === "speaking" || liveState === "listening" ? (
                    <div style={{ display: "flex", alignItems: "center", gap: 4, height: 26 }}>
                      {[0, 0.18, 0.35, 0.22].map((delay, idx) => (
                        <span key={idx} style={{ width: 4, borderRadius: 4, background: "#fff", height: 12, animation: `asVoiceWave 0.75s ${delay}s infinite ease-in-out` }} />
                      ))}
                    </div>
                  ) : (
                    <I n="mic" size={26} color="#fff" />
                  )}
                  <span style={{ fontSize: 10, fontWeight: 700, opacity: 0.92 }}>
                    {liveState === "speaking" ? "Interrupt" : liveState === "listening" ? "Listening" : "Speak"}
                  </span>
                </button>
              </div>
              {liveError && (
                <div style={{ marginTop: 8, fontSize: 11, color: "#dc2626", textAlign: "center", maxWidth: 320, lineHeight: 1.4 }}>
                  {liveError}
                </div>
              )}
            </div>

            {/* Live Transcript + Assistant Turn Card */}
            <div style={{ flex: 1, minHeight: 0, overflowY: "auto", display: "flex", flexDirection: "column", gap: 8, padding: "4px 2px" }}>
              {(interimText || lastHeard) && (
                <div style={{ alignSelf: "flex-end", maxWidth: "88%", background: "#16a34a", color: "#fff", padding: "8px 12px", borderRadius: 12, fontSize: 12.5, lineHeight: 1.45 }}>
                  <div style={{ fontSize: 10, fontWeight: 700, opacity: 0.85, marginBottom: 2 }}>
                    {interimText ? "You (speaking...)" : "You"}
                  </div>
                  {interimText || lastHeard}
                </div>
              )}

              {liveReply && (
                <div style={{ alignSelf: "flex-start", maxWidth: "92%", background: th.card || "#fff", border: `1px solid ${th.br || "#e2e8f0"}`, color: th.tx || "#0f172a", padding: "10px 12px", borderRadius: 12, fontSize: 13, lineHeight: 1.5 }}>
                  <div style={{ fontSize: 10, fontWeight: 800, color: "#0f766e", marginBottom: 3 }}>AgriSync AI</div>
                  <div>{renderFormattedText(liveReply.text)}</div>
                  {Array.isArray(liveReply.citations) && liveReply.citations.length > 0 && (
                    <div style={{ marginTop: 8, paddingTop: 6, borderTop: "1px solid rgba(0,0,0,0.08)", display: "flex", flexWrap: "wrap", gap: 5 }}>
                      {liveReply.citations.map((c, ci) => (
                        <a key={ci} href={c.source_url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 10.5, fontWeight: 700, color: "#15803d", textDecoration: "none", background: "rgba(22,163,74,0.1)", padding: "2px 6px", borderRadius: 6 }}>
                          {c.source_name}{c.page_number > 1 ? ` · p.${c.page_number}` : ""} ↗
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Live Call Controls + Quick Text Turn Fallback */}
            <div style={{ paddingTop: 10, display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
                <button
                  onClick={toggleLiveMute}
                  style={{
                    flex: 1,
                    padding: "9px 10px",
                    borderRadius: 10,
                    border: `1px solid ${th.br || "#cbd5e1"}`,
                    background: micMuted ? "#fef2f2" : (th.card || "#fff"),
                    color: micMuted ? "#dc2626" : (th.tx || "#0f172a"),
                    fontSize: 12,
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  {micMuted ? "Resume Mic" : "Mute Mic"}
                </button>
                <button
                  onClick={interruptAndSpeak}
                  style={{
                    flex: 1,
                    padding: "9px 10px",
                    borderRadius: 10,
                    border: "none",
                    background: "#0f766e",
                    color: "#fff",
                    fontSize: 12,
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Tap to Speak
                </button>
                <button
                  onClick={endLiveCall}
                  style={{
                    flex: 1,
                    padding: "9px 10px",
                    borderRadius: 10,
                    border: "none",
                    background: "#dc2626",
                    color: "#fff",
                    fontSize: 12,
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  End Call
                </button>
              </div>
              <div style={{ display: "flex", gap: 6 }}>
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendQuery(input, { fromLiveVoice: true })}
                  placeholder="Or type a message in this live call..."
                  style={{ flex: 1, minWidth: 0, padding: "7px 10px", borderRadius: 8, border: `1px solid ${th.br || "#cbd5e1"}`, fontSize: 12.5, background: th.card || "#fff", color: th.tx || "#111" }}
                />
                <button onClick={() => sendQuery(input, { fromLiveVoice: true })} disabled={loading || !input.trim()} style={{ background: "#16a34a", color: "#fff", border: "none", borderRadius: 8, padding: "7px 12px", fontWeight: 700, fontSize: 12, cursor: "pointer" }}>
                  Send
                </button>
              </div>
            </div>
          </div>
        ) : (
          <>
            {/* Standard Text + Voice Chat Messages */}
            <div style={{ flex: 1, overflowY: "auto", padding: "14px", display: "flex", flexDirection: "column", gap: 10 }}>
              {messages.length === 0 && (
                <div style={{ textAlign: "center", color: th.mt || "#666", marginTop: 18, fontSize: 13 }}>
                  <div style={{ marginBottom: 10 }}>Ask, speak, or tap <strong>Live 1-on-1</strong> for a continuous hands-free voice call.</div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6, justifyContent: "center", marginBottom: 12 }}>
                    {["rice leaf blast management", "wheat stripe rust", "PM-KISAN scheme"].map((q) => (
                      <button key={q} onClick={() => sendQuery(q)} style={{ padding: "5px 10px", borderRadius: 16, border: `1px solid ${th.br || "#cbd5e1"}`, background: th.al || "#f0fdf4", color: th.ac || "#16a34a", fontSize: 12, fontWeight: 600, cursor: "pointer" }}>
                        {q}
                      </button>
                    ))}
                  </div>
                  <button onClick={startLiveCall} style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "8px 16px", borderRadius: 999, border: "none", background: "linear-gradient(135deg, #16a34a, #0f766e)", color: "#fff", fontSize: 12.5, fontWeight: 700, cursor: "pointer", boxShadow: "0 3px 12px rgba(22,163,74,0.28)" }}>
                    <I n="phone" size={14} color="#fff" />
                    Start Live 1-on-1 Conversation
                  </button>
                </div>
              )}
              {messages.map((msg, i) => (
                <div key={i} style={{ display: "flex", justifyContent: msg.role === "user" ? "flex-end" : "flex-start" }}>
                  <div style={{ maxWidth: "85%", padding: "10px 14px", borderRadius: 12, background: msg.role === "user" ? "#16a34a" : (th.sa || "#f1f5f9"), color: msg.role === "user" ? "#fff" : (th.tx || "#111"), fontSize: 13, lineHeight: 1.5, wordBreak: "break-word" }}>
                    {renderFormattedText(msg.text)}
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
              {loading && <div style={{ fontSize: 12, color: th.mt || "#666" }}>Checking verified AgriSync sources...</div>}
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
          </>
        )}
      </div>

      {!open && (
        <button onClick={() => setOpen(true)} style={{ width: 60, height: 60, borderRadius: "50%", background: "linear-gradient(135deg, #16a34a, #0d9488)", border: "none", color: "#fff", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 4px 20px rgba(22,163,74,0.45)" }} title={L.chatbot || "AI & Voice Assistant"}>
          <I n="agriAi" size={26} color="#fff" />
        </button>
      )}
    </div>
  );
}
