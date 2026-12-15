// The login screen. It opens by itself when an action needs the admin token (ADMIN_TOKEN on the server).
import { FormEvent, useEffect, useState } from "react";
import { KeyRound } from "lucide-react";
import { api } from "../api";
import { finishLogin, setToken } from "../auth";
import { Button } from "./ui";

export default function Login() {
  const [open, setOpen] = useState(false);
  const [token, setValue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener("sentinel:login", show);
    return () => window.removeEventListener("sentinel:login", show);
  }, []);

  const close = (ok: boolean) => { setOpen(false); setValue(""); setError(""); finishLogin(ok); };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim() || busy) return;
    setBusy(true); setError("");
    try { await api.checkToken(token.trim()); setToken(token.trim()); close(true); }
    catch (err: any) { setError(err.message); }
    setBusy(false);
  };

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/50 px-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Log in"
         onKeyDown={(e) => e.key === "Escape" && close(false)}>
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-line bg-surface-solid p-6 shadow-2xl">
        <h2 className="flex items-center gap-2 font-semibold"><KeyRound size={16} className="text-accent" /> Log in to Sentinel</h2>
        <p className="mt-2 text-sm text-muted">Looking around is free. Running agents and approving actions needs the admin token.</p>
        <input autoFocus type="password" autoComplete="current-password" aria-label="Admin token" placeholder="Admin token"
               value={token} onChange={(e) => setValue(e.target.value)}
               className="mt-4 w-full rounded-xl border border-line bg-surface-2 px-3 py-2 text-sm outline-none focus:border-accent" />
        {error && <p role="alert" className="mt-2 text-sm text-danger">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={() => close(false)}>Cancel</Button>
          <Button type="submit" loading={busy} disabled={!token.trim()}>Log in</Button>
        </div>
      </form>
    </div>
  );
}
