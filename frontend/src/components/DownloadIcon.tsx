/**
 * Stepped download glyph (arrow into a tray). Decorative: the button text
 * carries the name. Inline so it takes the button's `currentColor`.
 */
export function DownloadIcon() {
  return (
    <svg
      className="button-icon"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M9 3h6v6h4l-7 7-7-7h4z" />
      <path d="M3 15h2v3l1 1h12l1-1v-3h2v4l-2 2H5l-2-2z" />
    </svg>
  );
}
