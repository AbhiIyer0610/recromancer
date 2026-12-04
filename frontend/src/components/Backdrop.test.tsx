import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Backdrop } from "./Backdrop";

describe("Backdrop", () => {
  it("is one aria-hidden layer group with no role", () => {
    const { container } = render(<Backdrop />);
    const backdrop = container.querySelector(".backdrop");
    expect(container.querySelectorAll(".backdrop")).toHaveLength(1);
    expect(backdrop).toHaveAttribute("aria-hidden", "true");
    expect(backdrop).not.toHaveAttribute("role");
  });

  it("draws the sky, stars, two fog layers, the spotlight and the scenery", () => {
    const { container } = render(<Backdrop />);
    for (const selector of [".sky", ".stars", ".fog", ".fog.two", ".spotlight", ".scenery"]) {
      expect(container.querySelector(selector), selector).not.toBeNull();
    }
    expect(container.querySelectorAll(".stars i")).toHaveLength(60);
    expect(container.querySelectorAll(".fog")).toHaveLength(2);
  });

  it("puts the same stars in the same places on every render", () => {
    const first = render(<Backdrop />).container.querySelector(".stars")?.innerHTML;
    const second = render(<Backdrop />).container.querySelector(".stars")?.innerHTML;
    expect(first).toBe(second);
    expect(first?.length).toBeGreaterThan(500);
  });

  it("shows the scenery of the target: moon, webs, tree, gravestones, pumpkins, candles, cauldron, spiders", () => {
    const { container } = render(<Backdrop />);
    const scenery = container.querySelector(".scenery");
    expect(scenery?.querySelectorAll(".moon")).toHaveLength(1);
    expect(scenery?.querySelectorAll(".web-tl, .web-tr")).toHaveLength(2);
    expect(scenery?.querySelectorAll(".tree")).toHaveLength(1);
    expect(scenery?.querySelectorAll(".stone-a, .stone-b, .stone-c")).toHaveLength(3);
    expect(scenery?.querySelectorAll(".pump-a, .pump-b")).toHaveLength(2);
    expect(scenery?.querySelectorAll(".candle-a, .candle-b")).toHaveLength(2);
    expect(scenery?.querySelectorAll(".cauldron-a")).toHaveLength(1);
    expect(scenery?.querySelectorAll(".spider-wrap")).toHaveLength(2);
  });

  it("marks the side scenery with the class that the stylesheet hides below 1100 px", () => {
    const { container } = render(<Backdrop />);
    const rails = container.querySelectorAll(".rail");
    expect(rails).toHaveLength(9);
    for (const name of ["tree", "stone-a", "stone-b", "stone-c", "pump-a", "pump-b", "candle-a", "candle-b", "cauldron-a"]) {
      expect(container.querySelector(`.rail.${name}`), name).not.toBeNull();
    }
    expect(container.querySelector(".moon")).not.toHaveClass("rail");
    expect(container.querySelector(".web-tl")).not.toHaveClass("rail");
  });

  it("has nothing focusable and every SVG is hidden from assistive technology", () => {
    const { container } = render(<Backdrop />);
    expect(container.querySelector("a, button, input, select, textarea, [tabindex], [href]")).toBeNull();
    const svgs = container.querySelectorAll("svg");
    expect(svgs.length).toBeGreaterThan(10);
    for (const svg of svgs) {
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(svg).toHaveAttribute("focusable", "false");
      expect(svg.closest("[aria-hidden='true']")).not.toBeNull();
    }
  });
});
