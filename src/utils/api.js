const API_BASE = (import.meta?.env?.VITE_API_BASE_URL || "").replace(/\/+$/, "");

function resolveUrl(path) {
  return path.startsWith("http") ? path : `${API_BASE}${path}`;
}

export async function postJSON(url, payload, timeoutMs = 10000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(resolveUrl(url), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!resp.ok) {
      let msg = "";
      try {
        const errJson = await resp.json();
        msg = errJson?.message || "";
      } catch {}
      const err = new Error(msg || `HTTP ${resp.status}`);
      err.status = resp.status;
      err.serverMessage = msg;
      throw err;
    }
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function getJSON(url, timeoutMs = 5000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(resolveUrl(url), { signal: controller.signal });
    if (!resp.ok) {
      let msg = "";
      try {
        const errJson = await resp.json();
        msg = errJson?.message || "";
      } catch {}
      const err = new Error(msg || `HTTP ${resp.status}`);
      err.status = resp.status;
      err.serverMessage = msg;
      throw err;
    }
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

export function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
