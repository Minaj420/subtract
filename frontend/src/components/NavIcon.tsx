const PATHS = {
  download: ["M9.5 2h5v10.5L19 8l3 3-10 11L2 11l3-3 4.5 4.5z"],
  queue: ["M12 2l10 5-10 5L2 7z", "M4 11l8 4 8-4 2 1-10 5-10-5z", "M4 16l8 4 8-4 2 1-10 5-10-5z"],
  library: ["M3 3h4v18H3z", "M10 8h4v13h-4z", "M17 13h4v8h-4z"],
  settings: [
    "M10 2h4l.6 2.8 1.7.7 2.4-1.6 2.8 2.8-1.6 2.4.7 1.7 2.8.6v4l-2.8.6-.7 1.7 1.6 2.4-2.8 2.8-2.4-1.6-1.7.7L14 22h-4l-.6-2.8-1.7-.7-2.4 1.6-2.8-2.8 1.6-2.4-.7-1.7L.6 14v-4l2.8-.6.7-1.7-1.6-2.4 2.8-2.8 2.4 1.6 1.7-.7zM12 8a4 4 0 100 8 4 4 0 000-8z",
  ],
} as const;

/** Decorative navigation glyph; the link text carries the name. */
export function NavIcon({ name }: { name: keyof typeof PATHS }) {
  return (
    <svg
      className="nav-icon"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="currentColor"
      fillRule="evenodd"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
