// WCAG 2.x contrast maths. Pure functions, no imports.

export interface Rgb {
  r: number;
  g: number;
  b: number;
}

const HEX_PATTERN = /^#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$/;

/** Parse a six-digit hex colour (a hash and six hex digits, as in tokens.css). Throws for any other form. */
export function hexToRgb(hex: string): Rgb {
  const match = HEX_PATTERN.exec(hex);
  if (match === null) {
    throw new Error(`Not a six-digit hex colour: ${hex}`);
  }
  return {
    r: parseInt(match[1] ?? "", 16),
    g: parseInt(match[2] ?? "", 16),
    b: parseInt(match[3] ?? "", 16),
  };
}

function linear(channel: number): number {
  const s = channel / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(hex: string): number {
  const { r, g, b } = hexToRgb(hex);
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

/** Contrast ratio between two colours, from 1 (equal) to 21 (black on white). Symmetric. */
export function contrastRatio(a: string, b: string): number {
  const la = relativeLuminance(a);
  const lb = relativeLuminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}
