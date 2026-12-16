import { ArrowRight, Eye, EyeOff, Lock } from "lucide-react";
import { useState } from "react";
import { ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";

function friendly(message: string): string {
  if (message.startsWith("401") && message.includes("PIN")) return "That phone number and PIN don't match. Ask the owner to check your login.";
  if (message.startsWith("401")) return "That email and password don't match.";
  if (message.startsWith("409")) return "There's already an account with that email. Try signing in.";
  if (message.startsWith("429")) return "Too many attempts. Wait a few minutes and try again.";
  if (message.startsWith("422")) return "Check your details: a valid email and a password of at least 10 characters.";
  if (!import.meta.env.DEV) {
    if (message.startsWith("5")) return "Wexlo hit a problem on our side. Try again in a minute.";
    return "Couldn't reach Wexlo. Check your internet connection and try again.";
  }
  if (message.startsWith("500") && message.includes("SECRET_KEY")) return "Server setup: add a SECRET_KEY (32+ characters) to backend/.env and restart the API.";
  if (message.startsWith("5")) return `The API hit an error (${message.slice(0, 3)}). Check the backend terminal for the details.`;
  return "Couldn't reach Wexlo. The backend isn't running: start it in Terminal 1 with uvicorn, then try again.";
}

export default function AuthScreen() {
  const { login, signup, staffLogin } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup" | "staff">("signin");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "signin") await login(email.trim(), password);
      else if (mode === "staff") await staffLogin(phone.trim(), pin.trim());
      else await signup(name.trim(), email.trim(), password);
    } catch (err) {
      setError(friendly(err instanceof ApiError ? `${err.status} ${err.message}` : String((err as Error).message)));
    } finally {
      setBusy(false);
    }
  }

  const input = "w-full rounded-xl border border-white/10 bg-midnight/60 px-4 py-3 text-[15px] text-ink placeholder:text-muted/60 focus:outline-none focus:ring-1 focus:ring-lime";

  return (
    <div className="min-h-screen bg-midnight font-body text-ink">
      <div aria-hidden className="aurora">
        <div className="aurora-blob aurora-a" />
        <div className="aurora-blob aurora-b" />
        <div className="aurora-blob aurora-c" />
        <div className="grid-fade" />
        <div className="grain" />
      </div>
      <main className="safe-top relative mx-auto flex min-h-screen max-w-md flex-col justify-center px-6 pb-10">
        <div className="page-enter">
          <div className="flex items-center gap-3">
            <div className="logo-mark flex h-11 w-11 items-center justify-center rounded-2xl font-display text-xl font-bold text-midnight">W</div>
            <span className="font-display text-2xl font-bold tracking-tight">Wexlo <span className="text-lime">Business</span></span>
          </div>
          <h1 className="mt-10 font-display text-4xl font-bold leading-tight tracking-tight">
            {mode === "staff" ? <>Karibu kazini.<br /><span className="text-lime">Sign in to the till.</span></> : mode === "signin" ? <>Karibu tena.<br /><span className="text-lime">Let's see how the shop did.</span></> : <>Stop flying blind.<br /><span className="text-lime">Know what your business makes.</span></>}
          </h1>
          <p className="mt-3 text-muted">{mode === "staff" ? "Use the phone number and PIN the owner gave you." : mode === "signin" ? "Sign in to your business books." : "Upload one M-Pesa statement and see your real profit, leaks and tax position in minutes."}</p>

          <form onSubmit={submit} className="glass mt-8 space-y-4" noValidate>
            {mode === "signup" && (
              <label className="block text-sm text-muted">Name
                <input className={`${input} mt-1.5`} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required placeholder="Omar" />
              </label>
            )}
            {mode === "staff" ? (
              <>
                <label className="block text-sm text-muted">Phone number
                  <input className={`${input} mt-1.5`} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)}
                    autoComplete="tel" required placeholder="0712 345 678" autoFocus />
                </label>
                <label className="block text-sm text-muted">PIN
                  <input className={`${input} mt-1.5 tracking-[0.4em]`} type="password" inputMode="numeric" pattern="[0-9]*" maxLength={8}
                    value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} autoComplete="current-password" required />
                </label>
              </>
            ) : <>
            <label className="block text-sm text-muted">Email
              <input className={`${input} mt-1.5`} type="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)}
                autoComplete="email" required placeholder="you@example.com" autoFocus />
            </label>
            <label className="block text-sm text-muted">Password
              <span className="relative mt-1.5 block">
                <input className={`${input} pr-12`} type={show ? "text" : "password"} value={password} onChange={(e) => setPassword(e.target.value)}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"} required minLength={mode === "signup" ? 10 : undefined}
                  placeholder={mode === "signup" ? "At least 10 characters" : ""} />
                <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg p-1 text-muted hover:text-ink">
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </span>
            </label>
            </>}
            {error && <p role="alert" className="rounded-xl bg-coral/10 px-3 py-2 text-sm text-coral">{error}</p>}
            <button type="submit" disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-lime py-3 font-semibold text-midnight shadow-[0_0_30px_rgb(198_241_53/0.3)] transition-transform hover:scale-[1.01] disabled:opacity-60">
              {busy ? "One moment…" : mode === "signup" ? "Create account" : "Sign in"} {!busy && <ArrowRight className="h-4 w-4" />}
            </button>
          </form>

          {mode !== "staff" && (
            <p className="mt-6 text-center text-sm text-muted">
              {mode === "signin" ? "New to Wexlo?" : "Already have an account?"}{" "}
              <button onClick={() => { setMode(mode === "signin" ? "signup" : "signin"); setError(null); }} className="font-medium text-ink underline-offset-4 hover:underline">
                {mode === "signin" ? "Create an account" : "Sign in"}
              </button>
            </p>
          )}
          <p className="mt-3 text-center text-sm text-muted">
            <button onClick={() => { setMode(mode === "staff" ? "signin" : "staff"); setError(null); }} className="font-medium text-lime underline-offset-4 hover:underline">
              {mode === "staff" ? "I'm the owner" : "I work at a shop: staff sign in"}
            </button>
          </p>
          <p className="mt-8 flex items-center justify-center gap-1.5 text-xs text-muted/70">
            <Lock className="h-3 w-3" /> Passwords are hashed with bcrypt. Wexlo never moves money.
          </p>
        </div>
      </main>
    </div>
  );
}
