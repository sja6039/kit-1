/**
 * "Kit online" (M4-10): a short check shown once per app run, the first time the server
 * answers, so Sam knows at a glance that everything came up. It fades on its own.
 */
import { KitCore } from "../core/KitCore";

export function StartupCheck({ lines }: { lines: readonly string[] }) {
  return (
    <div className="startup" role="status">
      <KitCore state="idle" size={84} />
      <p className="startup-title">KIT ONLINE</p>
      <ul className="startup-lines mono">
        {lines.map((line) => (
          <li key={line}>
            <span className="ok">✓</span> {line}
          </li>
        ))}
      </ul>
    </div>
  );
}
