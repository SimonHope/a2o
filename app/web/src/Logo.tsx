/** A hex nut, for the spare parts, with an A and an O in it. The tab icon in index.html is the same drawing. */
export function Logo() {
  return (
    <>
      <svg className="logo" viewBox="0 0 48 48" aria-hidden="true">
        <path className="nut" d="M24 5 40 14.2v19.6L24 43 8 33.8V14.2z" />
        <path className="a" d="M15 33 24 14l9 19" />
        <circle cx="24" cy="30" r="2.9" />
      </svg>
      <span>A2O<small>ระบบขาย ซื้อ และสต็อก</small></span>
    </>
  );
}
