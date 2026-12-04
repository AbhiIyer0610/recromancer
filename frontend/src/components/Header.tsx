import { copy } from "../copy";
import { GhostHeader } from "./GhostHeader";

export function Header() {
  return (
    <header className="app-header">
      <GhostHeader />
      <h1>{copy.appName}</h1>
    </header>
  );
}
