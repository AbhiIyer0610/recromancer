/** Decorative inline SVG ghost. No external image, font or host. */
export function GhostHeader() {
  return (
    <svg
      className="ghost"
      viewBox="0 0 64 72"
      width="64"
      height="72"
      aria-hidden="true"
      focusable="false"
    >
      <path
        className="ghost-body"
        d="M8 64V30C8 14 18 4 32 4s24 10 24 26v34l-8-6-8 6-8-6-8 6-8-6z"
      />
      <circle className="ghost-eye" cx="24" cy="30" r="4" />
      <circle className="ghost-eye" cx="40" cy="30" r="4" />
      <ellipse className="ghost-eye" cx="32" cy="44" rx="4" ry="5" />
    </svg>
  );
}
