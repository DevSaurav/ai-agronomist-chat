import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";

function Item({ item, onApprove, onReject, busy }) {
  const [reply, setReply] = useState(item.body);
  const [showTrace, setShowTrace] = useState(false);
  const escalated = item.via === "escalated";
  const pct = Math.round((item.confidence || 0) * 100);

  return (
    <article className="card review">
      <div className="meta">
        <strong>{item.farmer_name}</strong> · {item.crop}
        {item.risk && <span className="pill risk">Chemical advice: check the label</span>}
        {item.via === "web" && <span className="pill web">From web search: verify</span>}
        {item.via === "kb" && <span className="pill kb">From knowledge base</span>}
        {escalated && <span className="pill risk">No reliable source: write the reply</span>}
        {!escalated && <span className="pill">Confidence {pct}%</span>}
      </div>
      <p className="question"><b>Question:</b> {item.question}</p>
      <label>
        Reply to the farmer (edit before approving)
        <textarea rows={6} value={reply} onChange={(e) => setReply(e.target.value)} />
      </label>
      {item.sources.length > 0 && (
        <ol className="sources">
          {item.sources.map((s) => (
            <li key={s.n}>
              {s.kind === "web" ? (
                <a href={s.ref} target="_blank" rel="noreferrer noopener">{s.title}</a>
              ) : (
                <span>{s.title} <em>({s.ref})</em></span>
              )}
            </li>
          ))}
        </ol>
      )}
      <button className="link" onClick={() => setShowTrace(!showTrace)}>
        {showTrace ? "Hide" : "Show"} agent steps
      </button>
      {showTrace && <p className="trace">{item.trace.join(" → ")}</p>}
      <div className="actions">
        <button className="primary" disabled={busy || !reply.trim()} onClick={() => onApprove(item.id, reply)}>
          Approve and send
        </button>
        <button disabled={busy} onClick={() => onReject(item.id)}>Reject</button>
      </div>
    </article>
  );
}

export default function ReviewConsole() {
  const [keyInput, setKeyInput] = useState("");
  const [key, setKey] = useState(() => sessionStorage.getItem("rkey") || ""); // key in use (set on submit)
  const [agronomist, setAgronomist] = useState(() => sessionStorage.getItem("rname") || "");
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!key) return;
    try {
      setItems(await api.reviews(key));
      setError("");
    } catch (e) {
      setItems(null);
      setError(e.message);
    }
  }, [key]);

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  function signIn(e) {
    e.preventDefault();
    sessionStorage.setItem("rkey", keyInput);
    sessionStorage.setItem("rname", agronomist);
    setKey(keyInput); // triggers the first load
  }

  async function act(fn) {
    setBusy(true);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (items === null) {
    return (
      <form className="card start" onSubmit={signIn}>
        <h2>Agronomist sign-in</h2>
        <p className="hint">Prototype key only. Production uses single sign-on with MFA.</p>
        <label>
          Your name
          <input value={agronomist} onChange={(e) => setAgronomist(e.target.value)} required />
        </label>
        <label>
          Reviewer key
          <input type="password" value={keyInput} onChange={(e) => setKeyInput(e.target.value)} required />
        </label>
        <button className="primary" type="submit">Open queue</button>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    );
  }

  return (
    <section>
      <h2>Review queue ({items.length})</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {items.length === 0 && <p className="hint">Nothing waiting for review.</p>}
      {items.map((it) => (
        <Item
          key={`${it.id}-${it.status}`}
          item={it}
          busy={busy}
          onApprove={(id, reply) => act(() => api.approve(key, id, reply, agronomist))}
          onReject={(id) => act(() => api.reject(key, id, agronomist))}
        />
      ))}
    </section>
  );
}
