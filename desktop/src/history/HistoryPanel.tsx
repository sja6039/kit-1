/** Past questions and answers, newest first, with search (PRD F-11). */
import { useEffect, useState } from "react";
import { KitError, type HistoryItem, type KitClient } from "../api/client";

const SEARCH_DELAY_MS = 250;

export function HistoryPanel({ client, onClose }: { client: KitClient; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [nextBefore, setNextBefore] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      client
        .history({ q: query })
        .then((page) => {
          if (!current) return;
          setItems(page.items);
          setNextBefore(page.next_before);
          setError(null);
        })
        .catch((problem: unknown) => {
          if (current) setError(problem instanceof KitError ? problem.message : String(problem));
        });
    }, SEARCH_DELAY_MS);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [client, query]);

  async function loadMore() {
    if (nextBefore === null) return;
    try {
      const page = await client.history({ q: query, before: nextBefore });
      setItems((shown) => [...shown, ...page.items]);
      setNextBefore(page.next_before);
    } catch (problem) {
      setError(problem instanceof KitError ? problem.message : String(problem));
    }
  }

  return (
    <aside className="history" aria-label="History">
      <div className="row">
        <h2 className="mono label">HISTORY</h2>
        <button className="button mono push-right" type="button" onClick={onClose}>
          CLOSE
        </button>
      </div>
      <input
        className="field mono"
        placeholder="SEARCH"
        aria-label="Search history"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
        }}
        autoFocus
      />
      {error && <p className="notice error">{error}</p>}
      <ol className="history-list">
        {items.map((item) => (
          <li key={item.id} className="history-item">
            <time className="mono muted" dateTime={item.asked_at}>
              {new Date(item.asked_at).toLocaleString()}
            </time>
            <p className="transcript">{item.transcript}</p>
            <p className="answer-text">{item.text}</p>
          </li>
        ))}
      </ol>
      {items.length === 0 && !error && (
        <p className="mono muted">{query ? "NOTHING MATCHES" : "NO QUESTIONS YET"}</p>
      )}
      {nextBefore !== null && (
        <button className="button mono" type="button" onClick={() => void loadMore()}>
          MORE
        </button>
      )}
    </aside>
  );
}
