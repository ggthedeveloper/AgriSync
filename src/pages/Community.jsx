import { useState, useEffect } from "react";
import { getJSON, postJSON } from "../utils/api";
import { I } from "../components/Icons";
import { Card, Modal, Btn, Bdg, Inp } from "../components/UI";

export default function Community({ th, L, user, farm, notify }) {
  const [posts, setPosts] = useState([]);
  const [newPost, setNewPost] = useState("");
  const [cropTag, setCropTag] = useState("General");
  const [cmtM, setCmtM] = useState(null);
  const [cmtTxt, setCmtTxt] = useState("");
  const [loading, setLoading] = useState(true);

  const loadPosts = () => {
    setLoading(true);
    getJSON("/api/community/posts")
      .then((d) => { if (d?.posts) setPosts(d.posts); })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { loadPosts(); }, []);

  const handlePublish = async () => {
    if (!newPost.trim()) return;
    try {
      const res = await postJSON("/api/community/posts", {
        author: user.name,
        location: farm.loc || "",
        crop: cropTag,
        text: newPost.trim(),
      });
      if (res?.post) {
        setPosts((p) => [res.post, ...p]);
        setNewPost("");
        notify("Post published to SQLite database");
      }
    } catch {
      notify("Could not save post — backend unavailable", true);
    }
  };

  const addComment = async () => {
    if (!cmtTxt.trim() || !cmtM) return;
    try {
      await postJSON(`/api/community/posts/${cmtM.id}/comments`, {
        author: user.name,
        text: cmtTxt.trim(),
      });
      const nc = { a: user.name, t: cmtTxt.trim() };
      const up = { ...cmtM, comments: [...(cmtM.comments || []), nc] };
      setPosts((ps) => ps.map((p) => (p.id === cmtM.id ? up : p)));
      setCmtM(up);
      setCmtTxt("");
    } catch {
      notify("Could not save comment", true);
    }
  };

  const handleLike = async (pid) => {
    try {
      const res = await postJSON(`/api/community/posts/${pid}/like`, {});
      if (typeof res?.likes === "number") {
        setPosts((ps) => ps.map((p) => (p.id === pid ? { ...p, likes: res.likes } : p)));
      }
    } catch {}
  };

  return (
    <div>
      <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 16px", color: th.tx }}>{L.community}</h2>

      <Card th={th}>
        <textarea value={newPost} onChange={(e) => setNewPost(e.target.value)} placeholder={L.sharePost}
          style={{ width: "100%", background: th.sa, border: `1px solid ${th.br}`, borderRadius: 10, padding: "12px 13px", color: th.tx, fontSize: 15, fontFamily: "inherit", outline: "none", minHeight: 86, resize: "vertical", boxSizing: "border-box", marginBottom: 10 }} />
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <input value={cropTag} onChange={(e) => setCropTag(e.target.value)} placeholder="Crop tag" style={{ padding: "8px 10px", borderRadius: 8, border: `1px solid ${th.br}`, background: th.sa, color: th.tx, fontSize: 13 }} />
          <Btn onClick={handlePublish}><I n="send" size={15} color="#fff" />Post</Btn>
        </div>
      </Card>

      {loading && <Card th={th}><div style={{ fontSize: 13, color: th.mt }}>Loading farmer discussions...</div></Card>}
      {!loading && posts.length === 0 && (
        <Card th={th}><div style={{ fontSize: 14, color: th.sub }}>No community posts yet. Share an authentic field update above.</div></Card>
      )}

      {posts.map((p) => (
        <Card th={th} key={p.id}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
            <div>
              <strong style={{ color: th.tx }}>{p.author}</strong>
              {p.location && <span style={{ fontSize: 12, color: th.mt, marginLeft: 8 }}>{p.location}</span>}
            </div>
            <Bdg color={th.ac}>{p.crop}</Bdg>
          </div>
          <p style={{ fontSize: 14, lineHeight: 1.6, margin: "6px 0 10px", color: th.tx }}>{p.text}</p>
          <div style={{ display: "flex", gap: 14, fontSize: 13 }}>
            <button onClick={() => handleLike(p.id)} style={{ background: "none", border: "none", color: th.ac, fontWeight: 700, cursor: "pointer", padding: 0 }}>Helpful ({p.likes})</button>
            <button onClick={() => { setCmtM(p); setCmtTxt(""); }} style={{ background: "none", border: "none", color: th.sub, fontWeight: 700, cursor: "pointer", padding: 0 }}>Comments ({(p.comments || []).length})</button>
          </div>
        </Card>
      ))}

      {cmtM && (
        <Modal title={`Comments — ${cmtM.author}`} onClose={() => setCmtM(null)} th={th}>
          <div style={{ maxHeight: 240, overflowY: "auto", marginBottom: 12 }}>
            {(cmtM.comments || []).map((c, idx) => (
              <div key={idx} style={{ padding: "8px 0", borderBottom: `1px solid ${th.br}`, fontSize: 13 }}>
                <strong style={{ color: th.tx }}>{c.a}:</strong> <span style={{ color: th.sub }}>{c.t}</span>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <Inp th={th} value={cmtTxt} onChange={(e) => setCmtTxt(e.target.value)} placeholder="Write comment..." />
            <Btn onClick={addComment}>Post</Btn>
          </div>
        </Modal>
      )}
    </div>
  );
}
