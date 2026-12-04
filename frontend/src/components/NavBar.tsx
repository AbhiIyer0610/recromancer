import type { ReactNode } from "react";
import { Ghost } from "../art/HalloweenArt";
import { copy } from "../copy";

export type Page = "home" | "how" | "case";

interface NavBarProps {
  page: Page;
  /** The brand button and the Home button. */
  onHome: () => void;
  /** Opens a panel. The clicked button is passed so focus can return to it. */
  onOpen: (page: "how" | "case", opener: HTMLButtonElement) => void;
  /** The Sound_Toggle, rendered last. */
  children?: ReactNode;
}

/** The top bar: brand, three view buttons and the sound toggle. Plain buttons, so all keyboard operable. */
export function NavBar({ page, onHome, onOpen, children }: NavBarProps) {
  return (
    <nav className="nav" aria-label={copy.navLabel}>
      <button type="button" className="brand" onClick={onHome}>
        <Ghost className="glow-ghost brand-ghost" />
        <span>{copy.appName}</span>
      </button>
      <span className="spacer" />
      <button
        type="button"
        className="navbtn"
        aria-current={page === "home" ? "page" : undefined}
        onClick={onHome}
      >
        {copy.navHome}
      </button>
      <button
        type="button"
        className="navbtn"
        aria-current={page === "how" ? "page" : undefined}
        onClick={(event) => {
          onOpen("how", event.currentTarget);
        }}
      >
        {copy.navHow}
      </button>
      <button
        type="button"
        className="navbtn"
        aria-current={page === "case" ? "page" : undefined}
        onClick={(event) => {
          onOpen("case", event.currentTarget);
        }}
      >
        {copy.navCase}
      </button>
      {children}
    </nav>
  );
}
