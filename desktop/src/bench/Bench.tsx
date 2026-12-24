/**
 * Kit's main screen: status line, video well (M2-02), the last question and answer, and the
 * push-to-talk state. Holding the hotkey records; releasing sends the question.
 */
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import {
  useEffect,
  useEffectEvent,
  useMemo,
  useReducer,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { createClient, KitError } from "../api/client";
import { ChatLog } from "../chat/ChatLog";
import { coreState } from "../core/core";
import { KitCore } from "../core/KitCore";
import { StartupCheck } from "../startup/StartupCheck";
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
import { SpeechQueue, webAudioPlayer, type SayOptions } from "../speech/queue";
import { sentences, withoutWhy } from "../speech/sentences";
import { TabPanel } from "../tabs/TabPanel";
import { tauriTabHost } from "../tabs/host";
import { initialTabs, tabsReducer } from "../tabs/tabs";
import { TimerList } from "../timers/TimerList";
import type { TimerStore } from "../timers/store";
import {
  isCovered,
  loadLayout,
  place,
  presetLayout,
  raise,
  saveLayout,
  setShown,
  snapZone,
  toggleMaximized,
  toggleShown,
  zoneRect,
  type Layout,
  type LayoutName,
  type Rect,
  type Size,
  type WindowId,
} from "../workspace/layout";
import { Window } from "../workspace/Window";
import { safetyNote, tabsToOpen } from "./actions";
import { conversationReducer, initialConversation } from "./conversation";

/** Window titles, as on the title bars and the taskbar. */
const TITLES: Record<WindowId, string> = {
  video: "DESK",
  chat: "CHAT",
  docs: "DOCS",
  notes: "NOTES",
  history: "HISTORY",
  timers: "TIMERS",
};
const TASKBAR: readonly { id: WindowId; label: string }[] = [
  { id: "video", label: "DESK" },
  { id: "chat", label: "CHAT" },
  { id: "docs", label: "DOCS" },
  { id: "notes", label: "NOTES (N)" },
  { id: "history", label: "HISTORY (H)" },
  { id: "timers", label: "TIMERS" },
];
const LAYOUT_BUTTONS: readonly { name: LayoutName; label: string; key: string }[] = [
  { name: "solder", label: "SOLDER", key: "1" },
  { name: "research", label: "RESEARCH", key: "2" },
  { name: "review", label: "REVIEW", key: "3" },
];

/** One ID per app run: groups follow-up questions (F-6). Restarting the app starts fresh. */
const SESSION_ID = crypto.randomUUID();
const HEALTH_EVERY_MS = 15_000;
/** Long enough to read three short lines, short enough not to be in the way. */
const STARTUP_SHOWN_MS = 2600;
/** "Kit online" shows once per app run, not each time the bench opens again after settings. */
let greeted = false;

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
  /** Where every window sits (M4-07), saved so it survives a restart. */
  const [layout, setLayout] = useState<Layout>(() => loadLayout());
  /** True while a window is being dragged or resized: native pages hide until it ends. */
  const [gesture, setGesture] = useState(false);
  const desk = useRef<HTMLDivElement>(null);
  const [deskSize, setDeskSize] = useState<Size>({ width: 0, height: 0 });
  const { reminders } = useSyncExternalStore(timers.subscribe, timers.getSnapshot);
  /** Bumped after each answer, so the notes panel picks up a note Kit just added. */
  const [answers, setAnswers] = useState(0);
  const [listeningSeconds, setListeningSeconds] = useState(0);
  /** Kit's boxes from the last answer, until the next question or CLEAR BOXES (PRD F-4). */
  const [pinned, setPinned] = useState<PinnedBoxes | null>(null);
  const [muted, setMuted] = useState(() => loadMuted());
  /** Seconds from the answer appearing to Kit's voice starting (PRD F-5: under 1.5). */
  const [voiceDelay, setVoiceDelay] = useState<number | null>(null);
  /** True while Kit's voice is playing, for the core (M4-09). */
  const [speaking, setSpeaking] = useState(false);
  const speakingRun = useRef(0);
  /** The startup check's lines while it shows, else null. */
  const [startup, setStartup] = useState<string[] | null>(null);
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

  // Windows are placed in fractions of the desk, but dragged in pixels: follow its size.
  useEffect(() => {
    const element = desk.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      setDeskSize({ width: element.clientWidth, height: element.clientHeight });
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, []);

  // Save the layout once a drag or resize ends (not on every pointer move).
  useEffect(() => {
    if (!gesture) saveLayout(layout);
  }, [layout, gesture]);

  function openTab(tab: { url: string; title: string }) {
    dispatchTabs({ type: "open", ...tab });
    setLayout((current) => setShown(current, "docs", true));
  }

  function applyLayout(name: LayoutName) {
    setLayout(presetLayout(name));
  }

  // Leaving the bench stops following boxes.
  useEffect(() => {
    const sessions = tracking;
    return () => {
      sessions.current?.stop();
    };
  }, []);

  /** Speaks through the queue and keeps `speaking` true from the first sound to the end. */
  function talk(lines: readonly string[], options: SayOptions = {}): Promise<void> {
    const run = ++speakingRun.current;
    return speech
      .say(lines, {
        ...options,
        onStart: () => {
          if (run === speakingRun.current) setSpeaking(true);
          options.onStart?.();
        },
      })
      .finally(() => {
        if (run === speakingRun.current) setSpeaking(false);
      });
  }

  // The first time the server answers in this app run: "Kit online", said unless muted.
  const greet = useEffectEvent(() => {
    const running = timers.getSnapshot().running.length;
    setStartup([
      "SERVER CONNECTED",
      running === 0
        ? "NO TIMERS RUNNING"
        : `${String(running)} TIMER${running === 1 ? "" : "S"} RUNNING`,
      muted ? "VOICE MUTED" : "VOICE ON",
    ]);
    setTimeout(() => {
      setStartup(null);
    }, STARTUP_SHOWN_MS);
    if (!muted) void talk(["Kit online."]);
  });

  useEffect(() => {
    let current = true;
    const check = () => {
      client
        .health()
        .then(() => {
          if (!current) return;
          setServer("connected");
          if (!greeted) {
            greeted = true;
            greet();
          }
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
  // It also brings the timers window forward, so a reminder can't go unseen behind others.
  const speakReminder = useEffectEvent((label: string) => {
    setLayout((current) => setShown(current, "timers", true));
    if (!muted) void talk([`Reminder: ${label}`]);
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
    void talk(lines, {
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
        for (const tab of tabsToOpen(reply.actions)) openTab(tab);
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
  const layoutFromKey = useEffectEvent(applyLayout);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // Typing in a search box or editing a note isn't a shortcut.
      const target = event.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement
      ) {
        return;
      }
      const layoutKey = LAYOUT_BUTTONS.find((button) => button.key === event.key);
      if (event.ctrlKey && layoutKey) {
        event.preventDefault();
        layoutFromKey(layoutKey.name);
        return;
      }
      if (event.ctrlKey || event.altKey || event.metaKey) return;
      if (event.key === "F11") {
        event.preventDefault();
        void toggleFullscreen();
      } else if (event.key === "m" || event.key === "M") {
        toggleMuteFromKey();
      } else if (event.key === "h" || event.key === "H") {
        setLayout((current) => toggleShown(current, "history"));
      } else if (event.key === "n" || event.key === "N") {
        setLayout((current) => toggleShown(current, "notes"));
      } else if (event.key === "Escape") {
        clearBoxesFromKey();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  const front = layout.order[layout.order.length - 1];

  /** Everything a window needs from the desk, so each window below only says what it holds. */
  function frame(id: WindowId) {
    const window = layout.windows[id];
    return {
      title: TITLES[id],
      rect: window.rect,
      z: layout.order.indexOf(id) + 1,
      focused: front === id,
      desk: deskSize,
      maximized: window.restore !== null,
      onFocus: () => {
        setLayout((current) => raise(current, id));
      },
      onPlace: (rect: Rect) => {
        setLayout((current) => place(current, id, rect));
      },
      onDrop: (point: { x: number; y: number }) => {
        const zone = snapZone(point, deskSize);
        if (zone) setLayout((current) => place(current, id, zoneRect(zone)));
      },
      onHide:
        id === "video"
          ? undefined
          : () => {
              setLayout((current) => setShown(current, id, false));
            },
      onToggleMaximized: () => {
        setLayout((current) => toggleMaximized(current, id));
      },
      onGesture: setGesture,
    };
  }

  const shown = (id: WindowId) => layout.windows[id].shown;

  return (
    <div className="app">
      <header className="status-line">
        <KitCore state={coreState(state.phase, speaking)} />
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
        <button className="button mono" type="button" onClick={onOpenSettings}>
          SETTINGS
        </button>
      </header>

      <div ref={desk} className="desk">
        <Window {...frame("video")}>
          <VideoWell ref={videoWell} pinned={pinned} onClearBoxes={clearBoxes} />
        </Window>

        {shown("chat") && (
          <Window {...frame("chat")}>
            <ChatLog
              messages={state.messages}
              phase={state.phase}
              listeningSeconds={listeningSeconds}
              voiceDelay={voiceDelay}
              onOpenSource={(source) => {
                openTab({ url: source.url, title: source.title });
              }}
            />
          </Window>
        )}

        {/* Always mounted, so open pages survive hiding the window; covered pages hide. */}
        <div hidden={!shown("docs")}>
          <Window {...frame("docs")}>
            <TabPanel
              state={tabs}
              dispatch={dispatchTabs}
              host={tabHost}
              covered={gesture || isCovered(layout, "docs")}
              placement={layout.windows.docs.rect}
            />
            {tabs.tabs.length === 0 && (
              <p className="mono muted window-empty">PAGES KIT OPENS SHOW UP HERE.</p>
            )}
          </Window>
        </div>

        {shown("notes") && (
          <Window {...frame("notes")}>
            <NotesPanel
              client={client}
              version={answers}
              onClose={() => {
                setLayout((current) => setShown(current, "notes", false));
              }}
            />
          </Window>
        )}

        {shown("history") && (
          <Window {...frame("history")}>
            <HistoryPanel
              client={client}
              onClose={() => {
                setLayout((current) => setShown(current, "history", false));
              }}
            />
          </Window>
        )}

        {shown("timers") && (
          <Window {...frame("timers")}>
            <TimerList timers={timers} />
            {reminders.length === 0 && (
              <p className="mono muted window-empty">ASK KIT TO SET A TIMER.</p>
            )}
          </Window>
        )}
      </div>

      {/* The whole screen's edge glows while the key is held, seen from the corner of an eye. */}
      {state.phase === "listening" && <div className="listen-edge" aria-hidden="true" />}
      {startup && <StartupCheck lines={startup} />}

      <footer className="taskbar mono">
        <nav className="taskbar-group" aria-label="Windows">
          {TASKBAR.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              className="task"
              aria-pressed={shown(id)}
              onClick={() => {
                setLayout((current) =>
                  id === "video" ? raise(current, id) : toggleShown(current, id),
                );
              }}
            >
              {label}
            </button>
          ))}
        </nav>
        <span className={`talk phase-${state.phase}`}>
          <KitCore state={coreState(state.phase, speaking)} size={22} />
          {state.phase === "listening"
            ? `● LISTENING ${String(listeningSeconds)}s — RELEASE TO ASK`
            : state.phase === "thinking"
              ? "THINKING…"
              : `HOLD ${hotkey.label} TO TALK · F11 FULL SCREEN`}
        </span>
        <div className="taskbar-group" role="group" aria-label="Layouts">
          {LAYOUT_BUTTONS.map(({ name, label, key }) => (
            <button
              key={name}
              type="button"
              className="task"
              aria-pressed={layout.preset === name}
              title={`Ctrl+${key}`}
              onClick={() => {
                applyLayout(name);
              }}
            >
              {label} ^{key}
            </button>
          ))}
        </div>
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
