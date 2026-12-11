const development = process.env.NODE_ENV === "development";

// Local API calls can include several round trips to a hosted PostgreSQL database.
export const platformAuthTimeout = development ? 45_000 : 5_000;
export const platformLoginTimeout = development ? 120_000 : platformAuthTimeout;

// Keep the browser deadline longer than either sign-in step.
export const browserAuthTimeout = development
  ? platformLoginTimeout + platformAuthTimeout + 15_000
  : 20_000;
export const browserSessionTimeout = development
  ? platformAuthTimeout * 2 + 5_000
  : 15_000;
