/**
 * Kit's screen. For now a placeholder in the final layout's frame: the status line, the video
 * well and the footer. Each area fills in with its ticket (see docs/build-plan.md).
 */
export default function App() {
  return (
    <div className="app">
      <header className="status-line">
        <h1 className="wordmark">KIT-1</h1>
        <span className="mono muted">BENCH ASSISTANT</span>
        <span className="mono muted status">SERVER NOT CONNECTED</span>
      </header>

      <main className="video-well">
        <p className="mono muted">Live video arrives with ticket M2-02.</p>
      </main>

      <footer className="mono muted footer">HOLD CTRL+SHIFT+SPACE TO TALK (M1-05)</footer>
    </div>
  );
}
