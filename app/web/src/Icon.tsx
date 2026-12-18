const PATHS = {
  receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
  envelope: "M3 5.5h18v13H3zM3.5 6.5 12 13l8.5-6.5",
  people: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1M16 3.5a4 4 0 0 1 0 7.2M18.5 14.5A6 6 0 0 1 22 20v1",
  cart: "M3 4h2l2.5 11h10L20 7H6M9 19.5h.01M16 19.5h.01",
  clipboard: "M9 4H6v17h12V4h-3M9 2.5h6v4H9zM9 11h6M9 15h6",
  truck: "M4 17H2V5h12v12H9M14 9h4l4 4v4h-2M9 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM20 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z",
  box: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9",
  grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  chart: "M4 20h16M7 16v-5M12 16V5M17 16v-8",
  userCheck: "M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM3 21v-1a6 6 0 0 1 6-6h3M15.5 18l2 2 4-4",
  user: "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1",
  signOut: "M10 4H5v16h5M15 8l4 4-4 4M19 12H9.5",
  menu: "M4 6h16M4 12h16M4 18h16",
  calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  fold: "M4 4h16v16H4zM9 4v16M16 9l-3 3 3 3",
  unfold: "M4 4h16v16H4zM9 4v16M13 9l3 3-3 3",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
};
export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>;
}
