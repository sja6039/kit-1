/** A KitClient whose every call fails; tests spread it and replace what they use. */
import type { KitClient } from "../api/client";

const unused = () => Promise.reject(new Error("not used in this test"));

export const unusedClient: KitClient = {
  health: unused,
  ask: unused,
  history: unused,
  deleteHistory: unused,
  projects: unused,
  notes: unused,
  updateNote: unused,
  deleteNote: unused,
  speak: unused,
};
