/**
 * Sam's project notebook (PRD F-10): list notes by project, search them, and fix or delete a
 * wrong one by hand. Kit adds notes by voice; this panel is for checking and correcting them.
 */
import { useEffect, useState } from "react";
import { KitError, type KitClient, type Note } from "../api/client";

const SEARCH_DELAY_MS = 250;
/** The project filter's "every project" choice. */
const ALL = "";

function message(problem: unknown): string {
  return problem instanceof KitError ? problem.message : String(problem);
}

export function NotesPanel({
  client,
  version = 0,
  onClose,
}: {
  client: KitClient;
  /** Bumped after each answer, so a note Kit just added shows up. */
  version?: number;
  onClose: () => void;
}) {
  const [projects, setProjects] = useState<string[]>([]);
  /** null until the current project is known; then a name, or ALL. */
  const [project, setProject] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [notes, setNotes] = useState<Note[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState<number | null>(null);

  // Projects, and the current one as the starting filter.
  useEffect(() => {
    let current = true;
    client
      .projects()
      .then((found) => {
        if (!current) return;
        setProjects(found.names);
        setProject((chosen) => chosen ?? found.current ?? ALL);
      })
      .catch((problem: unknown) => {
        if (!current) return;
        setError(message(problem));
        setProject((chosen) => chosen ?? ALL);
      });
    return () => {
      current = false;
    };
  }, [client, version]);

  useEffect(() => {
    if (project === null) return;
    let current = true;
    const timer = setTimeout(() => {
      client
        .notes({ project: project || null, q: query })
        .then((found) => {
          if (!current) return;
          setNotes(found);
          setLoaded(true);
          setError(null);
        })
        .catch((problem: unknown) => {
          if (current) setError(message(problem));
        });
    }, SEARCH_DELAY_MS);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [client, project, query, version]);

  async function save() {
    if (!editing) return;
    try {
      const saved = await client.updateNote(editing.id, editing.text);
      setNotes((shown) => shown.map((note) => (note.id === saved.id ? saved : note)));
      setEditing(null);
      setError(null);
    } catch (problem) {
      setError(message(problem));
    }
  }

  async function remove(id: number) {
    try {
      await client.deleteNote(id);
      setNotes((shown) => shown.filter((note) => note.id !== id));
      setConfirmingDelete(null);
      setError(null);
    } catch (problem) {
      setError(message(problem));
    }
  }

  return (
    <aside className="history notes" aria-label="Notes">
      <div className="row">
        <h2 className="mono label">NOTES</h2>
        <button className="button mono push-right" type="button" onClick={onClose}>
          CLOSE
        </button>
      </div>
      <div className="row">
        <select
          className="button mono"
          aria-label="Project"
          value={project ?? ALL}
          onChange={(event) => {
            setProject(event.target.value);
          }}
        >
          <option value={ALL}>ALL PROJECTS</option>
          {projects.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <input
        className="field mono"
        placeholder="SEARCH"
        aria-label="Search notes"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
        }}
      />
      {error && <p className="notice error">{error}</p>}
      <ol className="history-list">
        {notes.map((note) => (
          <li key={note.id} className="history-item">
            <p className="mono muted">
              <time dateTime={note.noted_at}>{new Date(note.noted_at).toLocaleString()}</time>
              {!project && ` · ${note.project}`}
            </p>
            {editing?.id === note.id ? (
              <>
                <textarea
                  className="field note-edit"
                  aria-label="Note text"
                  value={editing.text}
                  maxLength={2000}
                  onChange={(event) => {
                    setEditing({ id: note.id, text: event.target.value });
                  }}
                  autoFocus
                />
                <div className="row">
                  <button
                    className="button mono"
                    type="button"
                    disabled={!editing.text.trim()}
                    onClick={() => void save()}
                  >
                    SAVE
                  </button>
                  <button
                    className="button mono"
                    type="button"
                    onClick={() => {
                      setEditing(null);
                    }}
                  >
                    CANCEL
                  </button>
                </div>
              </>
            ) : (
              <>
                <p className="answer-text">{note.text}</p>
                <div className="row">
                  <button
                    className="button mono"
                    type="button"
                    aria-label={`Edit note: ${note.text}`}
                    onClick={() => {
                      setConfirmingDelete(null);
                      setEditing({ id: note.id, text: note.text });
                    }}
                  >
                    EDIT
                  </button>
                  {confirmingDelete === note.id ? (
                    <>
                      <button
                        className="button mono danger"
                        type="button"
                        onClick={() => void remove(note.id)}
                      >
                        YES, DELETE
                      </button>
                      <button
                        className="button mono"
                        type="button"
                        onClick={() => {
                          setConfirmingDelete(null);
                        }}
                      >
                        KEEP
                      </button>
                    </>
                  ) : (
                    <button
                      className="button mono"
                      type="button"
                      aria-label={`Delete note: ${note.text}`}
                      onClick={() => {
                        setEditing(null);
                        setConfirmingDelete(note.id);
                      }}
                    >
                      DELETE
                    </button>
                  )}
                </div>
              </>
            )}
          </li>
        ))}
      </ol>
      {loaded && notes.length === 0 && !error && (
        <p className="mono muted">
          {query
            ? "NOTHING MATCHES"
            : projects.length === 0
              ? "NO NOTES YET. SAY “KIT, START A PROJECT CALLED …”, THEN “NOTE THAT …”."
              : "NO NOTES HERE YET"}
        </p>
      )}
    </aside>
  );
}
