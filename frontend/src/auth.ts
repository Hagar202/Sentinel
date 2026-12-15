// The admin token lives in sessionStorage: it is gone when the browser tab closes.
const KEY = "sentinel_token";

export const getToken = () => sessionStorage.getItem(KEY) ?? "";
export const authHeader = (): Record<string, string> => (getToken() ? { Authorization: `Bearer ${getToken()}` } : {});

const changed = () => window.dispatchEvent(new Event("sentinel:auth"));
export function setToken(token: string) { sessionStorage.setItem(KEY, token); changed(); }
export function logout() { sessionStorage.removeItem(KEY); changed(); }

// When the API says "log in first", the request waits here until the login screen is finished or closed.
let waiting: ((ok: boolean) => void)[] = [];
export function askLogin(): Promise<boolean> {
  window.dispatchEvent(new Event("sentinel:login"));
  return new Promise((resolve) => waiting.push(resolve));
}
export function finishLogin(ok: boolean) {
  waiting.forEach((resolve) => resolve(ok));
  waiting = [];
}
