import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

const CROPS = ["tomato", "pumpkin", "capsicum", "lettuce", "wheat", "other"];

export default function FarmerChat() {
  const [conv, setConv] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem("conv") || "null");
    } catch {
      return null;
    }
  });
  const [name, setName] = useState("");
  const [crop, setCrop] = useState("tomato");
  const [view, setView] = useState({ messages: [], pending: 0 });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    if (!conv) return;
    const load = () => api.messages(conv.id).then(setView).catch((e) => setError(e.message));
    load();
    const timer = setInterval(load, 5000); // pick up approved replies
    return () => clearInterval(timer);
  }, [conv]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [view]);

  async function start(e) {
    e.preventDefault();
    setError("");
    try {
      const { id } = await api.startConversation(name.trim(), crop);
      const c = { id, name: name.trim(), crop };
      sessionStorage.setItem("conv", JSON.stringify(c));
      setConv(c);
    } catch (err) {
      setError(err.message);
    }
  }

  async function send(e) {
    e.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      setView(await api.send(conv.id, text.trim()));
      setText("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    sessionStorage.removeItem("conv");
    setConv(null);
    setView({ messages: [], pending: 0 });
  }

  if (!conv) {
    return (
      <form className="card start" onSubmit={start}>
        <h2>Ask an agronomist</h2>
        <label>
          Your name
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
        </label>
        <label>
          Main crop
          <select value={crop} onChange={(e) => setCrop(e.target.value)}>
            {CROPS.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <button className="primary" type="submit">Start chat</button>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    );
  }

  return (
    <section className="card chat" aria-label="Chat">
      <div className="chat-head">
        <span>{conv.name} · {conv.crop}</span>
        <button className="link" onClick={reset}>New chat</button>
      </div>
      <ul className="messages">
        {view.messages.length === 0 && <li className="hint">Ask a question about your crop.</li>}
        {view.messages.map((m) => (
          <li key={m.id} className={m.sender === "farmer" ? "bubble me" : "bubble agro"}>
            {m.sender !== "farmer" && (
              <span className="badge">
                {m.edited ? "Agronomist reply" : "Agronomist-approved AI draft"}
              </span>
            )}
            <p>{m.body}</p>
          </li>
        ))}
        {view.pending > 0 && (
          <li className="hint" role="status">An agronomist is checking your answer. It will appear here.</li>
        )}
        <div ref={endRef} />
      </ul>
      {error && <p className="error" role="alert">{error}</p>}
      <form className="composer" onSubmit={send}>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Describe the problem…"
          maxLength={2000}
          aria-label="Your message"
        />
        <button className="primary" type="submit" disabled={busy}>{busy ? "Sending…" : "Send"}</button>
      </form>
    </section>
  );
}
