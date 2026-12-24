/**
 * Kit's main screen: status line, video well (M2-02), the last question and answer, and the
 * push-to-talk state. Holding the hotkey records; releasing sends the question.
 */
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useEffectEvent, useMemo, useReducer, useRef, useState } from "react";
import { createClient, KitError } from "../api/client";
import { startRecording, type Recording } from "../audio/recorder";
import { rescaleJpeg } from "../camera/camera";
import { VideoWell, type VideoWellHandle } from "../camera/VideoWell";
import { highlightBoxes, type PinnedBoxes } from "../overlay/boxes";
import { TrackSession, applyTracked, toTrackBoxes, trackSize, trackUrl } from "../overlay/track";
import { MAX_RECORDING_SECONDS } from "../audio/wav";
import { HistoryPanel } from "../history/HistoryPanel";
import { NotesPanel } from "../notes/NotesPanel";
import { DEFAULT_HOTKEY, hotkeyById, usePushToTalk } from "../ptt/hotkey";
import { DEFAULT_PREFERENCES, type Preferences } from "../settings/preferences";
import type { Settings } from "../settings/settings";
import { loadMuted, saveMuted } from "../speech/mute";
import { SpeechQueue, webAudioPlayer } from "../speech/queue";
import { sentences, withoutWhy } from "../speech/sentences";
import { TabPanel } from "../tabs/TabPanel";
import { tauriTabHost } from "../tabs/host";
import { initialTabs, tabsReducer } from "../tabs/tabs";
import { TimerList } from "../timers/TimerList";
import type { TimerStore } from "../timers/store";
import { safetyNote, tabsToOpen } from "./actions";
import { conversationReducer, initialConversation } from "./conversation";

/** One ID per app run: groups follow-up questions (F-6). Restarting the app starts fresh. */
const SESSION_ID = crypto.randomUUID();
const HEALTH_EVERY_MS = 15_000;

type ServerState = "checking" | "connected" | "unreachable";

export function Bench({
  settings,
  preferences = DEFAULT_PREFERENCES,
  timers,
  onOpenSettings,
}: {
  settings: Settings;
  preferences?: Preferences;
  timers: TimerStore;
  onOpenSettings: () => void;
}) {
  const hotkey = hotkeyById(preferences.hotkeyId) ?? DEFAULT_HOTKEY;
  const client = useMemo(() => createClient(settings), [settings]);
  const [state, dispatch] = useReducer(conversationReducer, initialConversation);
  const [tabs, dispatchTabs] = useReducer(tabsReducer, initialTabs);
  // Native child webviews in the app; iframes in a plain browser (npm run dev).
  const tabHost = useMemo(() => (isTauri() ? tauriTabHost() : null), []);
  const [server, setServer] = useState<ServerState>("checking");
  /** The side panel, if one is open: one at a time beside the answer. */
  const [panel, setPanel] = useState<"history" | "notes" | null>(null);
  /** Bumped after each answer, so the notes panel picks up a note Kit just added. */
  const [answers, setAnswers] = useState(0);
  const [listeningSeconds, setListeningSeconds] = useState(0);
  /** Kit's boxes from the last answer, until the next question or CLEAR BOXES (PRD F-4). */
  const [pinned, setPinned] = useState<PinnedBoxes | null>(null);
  const [muted, setMuted] = useState(() => loadMuted());
  /** Seconds from the answer appearing to Kit's voice starting (PRD F-5: under 1.5). */
  const [voiceDelay, setVoiceDelay] = useState<number | null>(null);
  const speech = useMemo(
    () => new SpeechQueue((text, signal) => client.speak(text, signal), webAudioPlayer()),
    [client],
  );
  const recording = useRef<Promise<Recording> | null>(null);
  const videoWell = useRef<VideoWellHandle>(null);
  /** The /track connection moving the pinned boxes with their parts (M4-02). */
  const tracking = useRef<TrackSession | null>(null);

  function clearBoxes() {
    tracking.current?.stop();
    tracking.current = null;
    setPinned(null);
  }

  /** Follow `start`'s boxes on the live video, starting from the frame they were drawn on. */
  function followBoxes(start: PinnedBoxes, jpeg: Uint8Array) {
    tracking.current?.stop();
    const size = trackSize(start.frame);
    const session = new TrackSession({
      url: trackUrl(settings.serverUrl),
      token: settings.token,
      boxes: toTrackBoxes(start.boxes, size),
      size,
      firstFrame: () => rescaleJpeg(jpeg, size),
      nextFrame: () => videoWell.current?.grabFrame(size) ?? Promise.resolve(null),
      onBoxes: (tracked) => {
        // A late reply from a session that's been replaced or stopped changes nothing.
        if (tracking.current !== session) return;
        setPinned((current) => current && applyTracked(current, tracked, size));
      },
    });
    tracking.current = session;
  }

  // Leaving the bench stops following boxes.
  useEffect(() => {
    const sessions = tracking;
    return () => {
      sessions.current?.stop();
    };
  }, []);

  useEffect(() => {
    let current = true;
    const check = () => {
      client
        .health()
        .then(() => {
          if (current) setServer("connected");
        })
        .catch(() => {
          if (current) setServer("unreachable");
        });
    };
    check();
    const timer = setInterval(check, HEALTH_EVERY_MS);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [client]);

  // Leaving the bench (setup screen, new server) stops Kit mid-sentence.
  useEffect(
    () => () => {
      speech.stop();
    },
    [speech],
  );

  // A reminder is spoken when it fires (PRD F-9). Muted, Kit only shows it (F-5).
  const speakReminder = useEffectEvent((label: string) => {
    if (!muted) void speech.say([`Reminder: ${label}`]);
  });
  useEffect(
    () =>
      timers.onFire((reminder) => {
        speakReminder(reminder.label);
      }),
    [timers],
  );

  function toggleMute() {
    const next = !muted;
    setMuted(next);
    saveMuted(next);
    if (next) speech.stop();
  }

  function speakAnswer(lines: string[]) {
    setVoiceDelay(null);
    if (muted || lines.length === 0) return;
    const shownAt = performance.now();
    void speech.say(lines, {
      onStart: () => {
        setVoiceDelay((performance.now() - shownAt) / 1000);
      },
      onError: () => {
        // The answer is on screen; a failed voice isn't worth interrupting for.
      },
    });
  }

  function press() {
    if (state.phase !== "ready") return;
    speech.stop(); // a new question cuts Kit off
    clearBoxes(); // and clears its boxes
    setListeningSeconds(0);
    dispatch({ type: "pressed" });
    const started = startRecording();
    recording.current = started;
    started.catch(() => {
      recording.current = null;
      dispatch({
        type: "failed",
        message: "Can't use the microphone. Check the headset is plugged in and Kit may use it.",
      });
    });
  }

  async function release() {
    if (state.phase !== "listening" || !recording.current) return;
    dispatch({ type: "released" });
    const pending = recording.current;
    recording.current = null;
    // The frame at the moment of release goes with the question (F-2); grab it first.
    const frame = videoWell.current?.captureFrame().catch(() => null) ?? Promise.resolve(null);
    try {
      const wav = await (await pending).stop();
      const captured = await frame;
      const reply = await client.ask(wav, SESSION_ID, {
        image: captured?.jpeg ?? null,
        timers: timers.askField(),
        ...(preferences.effort === "server" ? {} : { effort: preferences.effort }),
      });
      dispatch({ type: "replied", reply });
      setAnswers((count) => count + 1);
      if (reply.answered) {
        timers.apply(reply.actions);
        const boxes = highlightBoxes(reply.actions);
        // Pinned to the frame they were drawn on, whose size we kept at capture.
        if (captured && boxes.length > 0) {
          const start = { boxes, frame: { width: captured.width, height: captured.height } };
          setPinned(start);
          followBoxes(start, captured.jpeg);
        }
        // The safety note is heard first (PRD F-8), then the answer.
        const note = safetyNote(reply.actions);
        const spoken = preferences.speakWhy ? reply.text : withoutWhy(reply.text);
        speakAnswer([...(note ? [note] : []), ...sentences(spoken)]);
        for (const tab of tabsToOpen(reply.actions)) dispatchTabs({ type: "open", ...tab });
      }
    } catch (problem) {
      dispatch({
        type: "failed",
        message: problem instanceof KitError ? problem.message : "Recording failed. Ask again.",
      });
    }
  }

  usePushToTalk(hotkey, press, () => void release());
  const stopAtLimit = useEffectEvent(() => void release());

  // Count the seconds while listening, and stop just before the server's 60-second limit.
  useEffect(() => {
    if (state.phase !== "listening") return;
    const started = Date.now();
    const timer = setInterval(() => {
      const seconds = Math.floor((Date.now() - started) / 1000);
      setListeningSeconds(seconds);
      if (seconds >= MAX_RECORDING_SECONDS) stopAtLimit();
    }, 250);
    return () => {
      clearInterval(timer);
    };
  }, [state.phase]);

  const toggleMuteFromKey = useEffectEvent(toggleMute);
  const clearBoxesFromKey = useEffectEvent(clearBoxes);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // Typing in a search box or editing a note isn't a shortcut.
      const target = event.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement
      ) {
        if (event.key === "Escape") setPanel(null);
        return;
      }
      if (event.key === "F11") {
        event.preventDefault();
        void toggleFullscreen();
      } else if (event.key === "m" || event.key === "M") {
        toggleMuteFromKey();
      } else if (event.key === "h" || event.key === "H") {
        setPanel((open) => (open === "history" ? null : "history"));
      } else if (event.key === "n" || event.key === "N") {
        setPanel((open) => (open === "notes" ? null : "notes"));
      } else if (event.key === "Escape") {
        setPanel(null);
        clearBoxesFromKey();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  return (
    <div className="app">
      <header className="status-line">
        <h1 className="wordmark">KIT-1</h1>
        <span className="mono muted">BENCH ASSISTANT</span>
        <span className={`mono status ${server === "connected" ? "ok" : "muted"}`}>
          {server === "connected"
            ? "● SERVER CONNECTED"
            : server === "checking"
              ? "CONNECTING…"
              : "○ SERVER NOT REACHABLE"}
        </span>
        <button
          className={`button mono ${muted ? "muted-on" : ""}`}
          type="button"
          aria-pressed={muted}
          onClick={toggleMute}
        >
          {muted ? "MUTED (M)" : "VOICE ON (M)"}
        </button>
        <button
          className="button mono"
          type="button"
          aria-pressed={panel === "history"}
          onClick={() => {
            setPanel((open) => (open === "history" ? null : "history"));
          }}
        >
          HISTORY (H)
        </button>
        <button
          className="button mono"
          type="button"
          aria-pressed={panel === "notes"}
          onClick={() => {
            setPanel((open) => (open === "notes" ? null : "notes"));
          }}
        >
          NOTES (N)
        </button>
        <button className="button mono" type="button" onClick={onOpenSettings}>
          SETTINGS
        </button>
      </header>

      <div className={`bench ${tabs.tabs.length > 0 ? "with-tabs" : ""}`}>
        <VideoWell ref={videoWell} pinned={pinned} onClearBoxes={clearBoxes} />

        {tabs.tabs.length > 0 && (
          <TabPanel state={tabs} dispatch={dispatchTabs} host={tabHost} covered={panel !== null} />
        )}

        <section className="answer-column" aria-live="polite">
          <TimerList timers={timers} />
          {state.transcript && (
            <>
              <h2 className="mono label">YOU ASKED</h2>
              <p className="transcript">{state.transcript}</p>
            </>
          )}
          {state.answer && (
            <>
              {state.answer.safety && (
                <div className="safety-callout" role="alert">
                  <h2 className="mono label">⚠ SAFETY</h2>
                  <p>{state.answer.safety}</p>
                </div>
              )}
              <h2 className="mono label">KIT</h2>
              <p className="answer-text">{state.answer.text}</p>
              {state.answer.sources.length > 0 && (
                <>
                  <h2 className="mono label">SOURCES</h2>
                  <ul className="sources">
                    {state.answer.sources.map((source) => (
                      <li key={source.url}>
                        <button
                          type="button"
                          className="source mono"
                          title={source.url}
                          onClick={() => {
                            dispatchTabs({ type: "open", url: source.url, title: source.title });
                          }}
                        >
                          {source.title || new URL(source.url).hostname}
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <p className="mono muted cost">
                ${state.answer.costUsd.toFixed(3)}
                {voiceDelay !== null && ` · VOICE IN ${voiceDelay.toFixed(2)}s`}
              </p>
            </>
          )}
          {state.notice && (
            <p
              className={`notice ${state.notice.tone}`}
              role={state.notice.tone === "error" ? "alert" : undefined}
            >
              {state.notice.message}
            </p>
          )}
          {!state.transcript && !state.answer && !state.notice && (
            <p className="mono muted">ASK KIT ANYTHING ABOUT YOUR BENCH.</p>
          )}
        </section>

        {panel === "history" && (
          <HistoryPanel
            client={client}
            onClose={() => {
              setPanel(null);
            }}
          />
        )}
        {panel === "notes" && (
          <NotesPanel
            client={client}
            version={answers}
            onClose={() => {
              setPanel(null);
            }}
          />
        )}
      </div>

      <footer className={`mono footer phase-${state.phase}`}>
        {state.phase === "listening"
          ? `● LISTENING ${String(listeningSeconds)}s — RELEASE TO ASK`
          : state.phase === "thinking"
            ? "THINKING…"
            : `HOLD ${hotkey.label} TO TALK · F11 FULL SCREEN`}
      </footer>
    </div>
  );
}

async function toggleFullscreen(): Promise<void> {
  if (isTauri()) {
    const window = getCurrentWindow();
    await window.setFullscreen(!(await window.isFullscreen()));
  } else if (document.fullscreenElement) {
    await document.exitFullscreen();
  } else {
    await document.documentElement.requestFullscreen();
  }
}
