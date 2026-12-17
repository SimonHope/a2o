/** An A whose crossbar is an O. The tab icon in index.html is the same drawing. */
export function Logo() {
  return (
    <>
      <svg className="logo" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="8" />
        <path d="M7.5 25 16 7l8.5 18" />
        <circle cx="16" cy="20.5" r="3" />
      </svg>
      A2O
    </>
  );
}
