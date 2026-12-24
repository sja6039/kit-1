/**
 * This session's questions and answers as chat bubbles (M4-08): Sam's on the right, Kit's on
 * the left, and a safety note in its own red bubble before the answer it belongs to. While
 * Kit listens or thinks, a pending bubble shows where the next message will land.
 */
import { useEffect, useRef } from "react";
import type { Source } from "../api/client";
import type { ChatMessage, Phase } from "../bench/conversation";

export function ChatLog({
  messages,
  phase,
  listeningSeconds,
  voiceDelay,
  onOpenSource,
}: {
  messages: readonly ChatMessage[];
  phase: Phase;
  listeningSeconds: number;
  /** Seconds until Kit's voice started on the latest answer, when known. */
  voiceDelay: number | null;
  onOpenSource: (source: Source) => void;
}) {
  const end = useRef<HTMLDivElement>(null);
  const latestKit = [...messages].reverse().find((message) => message.from === "kit");

  // Keep the newest bubble in view as the chat grows (jsdom has no scrollIntoView).
  useEffect(() => {
    const element = end.current;
    if (element && typeof element.scrollIntoView === "function") {
      element.scrollIntoView({ block: "end" });
    }
  }, [messages.length, phase]);

  return (
    <section className="chat" aria-live="polite" aria-label="Chat with Kit">
      {messages.length === 0 && phase === "ready" && (
        <p className="mono muted chat-empty">ASK KIT ANYTHING ABOUT YOUR BENCH.</p>
      )}
      {messages.map((message) => {
        switch (message.from) {
          case "sam":
            return (
              <div key={message.id} className="bubble sam">
                <p>{message.text}</p>
              </div>
            );
          case "safety":
            return (
              <div key={message.id} className="bubble safety" role="alert">
                <span className="mono bubble-label">⚠ SAFETY</span>
                <p>{message.text}</p>
              </div>
            );
          case "kit":
            return (
              <div key={message.id} className="bubble kit">
                <p className="kit-said">{message.text}</p>
                {message.why && <p className="kit-why">{message.why}</p>}
                {message.sources.length > 0 && (
                  <ul className="chips" aria-label="Sources">
                    {message.sources.map((source) => (
                      <li key={source.url}>
                        <button
                          type="button"
                          className="chip mono"
                          title={source.url}
                          onClick={() => {
                            onOpenSource(source);
                          }}
                        >
                          {source.title || new URL(source.url).hostname} ↗
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <span className="mono bubble-meta">
                  ${message.costUsd.toFixed(3)}
                  {message === latestKit &&
                    voiceDelay !== null &&
                    ` · VOICE IN ${voiceDelay.toFixed(2)}s`}
                </span>
              </div>
            );
          case "notice":
            return (
              <div
                key={message.id}
                className={`bubble notice ${message.tone}`}
                role={message.tone === "error" ? "alert" : undefined}
              >
                <p>{message.text}</p>
              </div>
            );
        }
      })}
      {phase === "listening" && (
        <div className="bubble sam pending">
          <p className="mono">● LISTENING {listeningSeconds}s</p>
        </div>
      )}
      {phase === "thinking" && (
        <>
          <div className="bubble sam pending">
            <p className="mono">SENDING…</p>
          </div>
          <div className="bubble kit thinking" aria-label="Kit is thinking">
            <span className="dot" />
            <span className="dot" />
            <span className="dot" />
          </div>
        </>
      )}
      <div ref={end} />
    </section>
  );
}
