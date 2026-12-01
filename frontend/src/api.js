// Thin wrapper over the Python API. All calls go to /api (proxied in development).
async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep statusText */
    }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  startConversation: (farmer_name, crop) =>
    request("/conversations", { method: "POST", body: JSON.stringify({ farmer_name, crop }) }),
  messages: (id) => request(`/conversations/${id}/messages`),
  send: (id, body) =>
    request(`/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ body }) }),
  reviews: (key) => request("/reviews", { headers: { "X-Reviewer-Key": key } }),
  approve: (key, id, reply, agronomist) =>
    request(`/reviews/${id}/approve`, {
      method: "POST",
      headers: { "X-Reviewer-Key": key },
      body: JSON.stringify({ reply, agronomist }),
    }),
  reject: (key, id, agronomist) =>
    request(`/reviews/${id}/reject`, {
      method: "POST",
      headers: { "X-Reviewer-Key": key },
      body: JSON.stringify({ agronomist }),
    }),
};
