import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { copy } from "../copy";
import { NavBar, type Page } from "./NavBar";

function setup(page: Page = "home") {
  const onHome = vi.fn();
  const onOpen = vi.fn();
  const view = render(
    <NavBar page={page} onHome={onHome} onOpen={onOpen}>
      <button type="button">Extra</button>
    </NavBar>,
  );
  return { onHome, onOpen, ...view };
}

describe("NavBar", () => {
  it("is a labelled navigation landmark with the brand, three views and the slot, in that order", () => {
    setup();
    expect(screen.getByRole("navigation", { name: copy.navLabel })).toBeInTheDocument();
    const names = screen.getAllByRole("button").map((button) => button.textContent);
    expect(names).toEqual(["Recromancer", "Home", "How it works", "Case file", "Extra"]);
  });

  it("marks only the current page with aria-current=page", () => {
    for (const [page, current] of [
      ["home", "Home"],
      ["how", "How it works"],
      ["case", "Case file"],
    ] as const) {
      const { unmount } = setup(page);
      const marked = screen.getAllByRole("button").filter((button) => button.getAttribute("aria-current") === "page");
      expect(marked.map((button) => button.textContent)).toEqual([current]);
      expect(screen.getByRole("button", { name: "Recromancer" })).not.toHaveAttribute("aria-current");
      unmount();
    }
  });

  it("sends the brand button and the Home button to Home", async () => {
    const user = userEvent.setup();
    const { onHome, onOpen } = setup("how");
    await user.click(screen.getByRole("button", { name: "Recromancer" }));
    expect(onHome).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Home" }));
    expect(onHome).toHaveBeenCalledTimes(2);
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("opens the panels and passes the clicked button so focus can come back to it", async () => {
    const user = userEvent.setup();
    const { onOpen } = setup();
    const how = screen.getByRole("button", { name: "How it works" });
    await user.click(how);
    expect(onOpen).toHaveBeenLastCalledWith("how", how);
    const caseFile = screen.getByRole("button", { name: "Case file" });
    await user.click(caseFile);
    expect(onOpen).toHaveBeenLastCalledWith("case", caseFile);
  });

  it("is operable with the keyboard alone: Tab order, Enter and Space", async () => {
    const user = userEvent.setup();
    const { onHome, onOpen } = setup();
    await user.tab();
    expect(screen.getByRole("button", { name: "Recromancer" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onHome).toHaveBeenCalledTimes(1);
    await user.tab();
    expect(screen.getByRole("button", { name: "Home" })).toHaveFocus();
    await user.keyboard(" ");
    expect(onHome).toHaveBeenCalledTimes(2);
    await user.tab();
    expect(screen.getByRole("button", { name: "How it works" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onOpen).toHaveBeenCalledWith("how", expect.any(HTMLButtonElement));
    await user.tab();
    expect(screen.getByRole("button", { name: "Case file" })).toHaveFocus();
    await user.keyboard(" ");
    expect(onOpen).toHaveBeenCalledWith("case", expect.any(HTMLButtonElement));
    await user.tab();
    expect(screen.getByRole("button", { name: "Extra" })).toHaveFocus();
  });

  it("gives the brand button a text name, and hides its ghost from assistive technology", () => {
    const { container } = setup();
    const brand = screen.getByRole("button", { name: "Recromancer" });
    expect(brand.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelectorAll("[tabindex]")).toHaveLength(0);
  });
});
