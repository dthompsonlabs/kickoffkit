export const LINKS = [
  { to: "/", label: "Projects", end: true },
  { to: "/new", label: "New project", end: false },
];

export const Mark = () => (
  <svg viewBox="0 0 32 32" aria-hidden="true">
    <rect className="brand-mark" width="32" height="32" rx="7" />
    <path className="brand-line" d="M7 9h18M7 23h11" />
    <path className="brand-pen" d="M6 16h20" />
  </svg>
);

export const Sample = () => (
  <>
    <mark className="sample-mark">Words from the brief</mark> <span className="status good">Done</span>{" "}
    <span className="status warn">Not in the brief</span> <span className="status bad">Blocked</span>
  </>
);
