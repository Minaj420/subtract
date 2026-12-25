const PATHS = {
  download: ["M9.5 2h5v10.5L19 8l3 3-10 11L2 11l3-3 4.5 4.5z"],
  queue: ["M12 2l10 5-10 5L2 7z", "M4 11l8 4 8-4 2 1-10 5-10-5z", "M4 16l8 4 8-4 2 1-10 5-10-5z"],
  library: ["M3 3h4v18H3z", "M10 8h4v13h-4z", "M17 13h4v8h-4z"],
  settings: [
    `M10 2 H14 L14.5 5 15.2 5.3 17.7 3.5 20.5 6.3 18.7 8.8 19 9.5
     L22 10 V14 L19 14.5 18.7 15.2 20.5 17.7 17.7 20.5 15.2 18.7 14.5 19
     L14 22 H10 L9.5 19 8.8 18.7 6.3 20.5 3.5 17.7 5.3 15.2 5 14.5
     L2 14 V10 L5 9.5 5.3 8.8 3.5 6.3 6.3 3.5 8.8 5.3 9.5 5 Z
     M12 8 A4 4 0 1 0 12 16 A4 4 0 1 0 12 8 Z`,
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
