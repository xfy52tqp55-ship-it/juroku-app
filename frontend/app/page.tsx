"use client";

import { useCallback, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabaseClient";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const USERNAME_RE = /^[a-z0-9_]{3,20}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Mode = "register" | "login";

type Profile = {
  id: string;
  email: string;
  username: string | null;
  display_name: string | null;
  status: string;
};

async function callMe(token: string): Promise<Profile> {
  const res = await fetch(`${API}/api/v1/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`/me returned ${res.status}`);
  return res.json();
}

async function claimUsername(token: string, username: string): Promise<void> {
  const res = await fetch(`${API}/api/v1/me`, {
    method: "PATCH",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ username }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const code = body?.error?.code;
    if (code === "username_taken") throw new Error("That username is taken — pick another.");
    if (res.status === 422) throw new Error("Username must be 3–20 chars: a–z, 0–9, _");
    throw new Error(`Couldn't set username (${res.status}).`);
  }
}

export default function Home() {
  const [mode, setMode] = useState<Mode>("register");
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const refreshProfile = useCallback(async (s: Session | null): Promise<Profile | null> => {
    if (!s) {
      setProfile(null);
      return null;
    }
    try {
      const p = await callMe(s.access_token);
      setProfile(p);
      return p;
    } catch {
      setProfile(null);
      return null;
    }
  }, []);

  useEffect(() => {
    // Load any existing session once, then fetch the profile a single time.
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      void refreshProfile(data.session);
    });
    // The listener only tracks the session; profile fetches are triggered
    // explicitly by each action so /me is never called concurrently.
    const { data } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, [refreshProfile]);

  function validate(): string | null {
    if (mode === "register" && !USERNAME_RE.test(username)) {
      return "Username must be 3–20 chars: a–z, 0–9, _";
    }
    if (!EMAIL_RE.test(email)) return "Enter a valid email address.";
    if (password.length < 6) return "Password must be at least 6 characters.";
    if (mode === "register" && password !== confirm) return "Passwords don't match.";
    return null;
  }

  async function submit() {
    setError("");
    setNotice("");
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    try {
      if (mode === "register") {
        const { data, error: err } = await supabase.auth.signUp({
          email,
          password,
          options: { data: { username } },
        });
        if (err) throw new Error(err.message);
        const s = data.session;
        if (s) {
          // Serial calls (no concurrent /me). If the username is taken the
          // account still exists — load the profile so the "choose a
          // username" field appears and they can retry.
          try {
            await claimUsername(s.access_token, username);
          } catch (e) {
            setError(e instanceof Error ? e.message : "Couldn't set username.");
          }
          await refreshProfile(s);
        } else {
          setNotice("Check your email to confirm your account, then log in.");
        }
      } else {
        const { data, error: err } = await supabase.auth.signInWithPassword({
          email,
          password,
        });
        if (err) throw new Error(err.message);
        await refreshProfile(data.session);
      }
      setPassword("");
      setConfirm("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  async function saveUsername() {
    setError("");
    setNotice("");
    if (!USERNAME_RE.test(username)) {
      setError("Username must be 3–20 chars: a–z, 0–9, _");
      return;
    }
    if (!session) return;
    setBusy(true);
    try {
      await claimUsername(session.access_token, username);
      await refreshProfile(session);
      setUsername("");
      setNotice("Username set.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  async function continueWithGoogle() {
    setError("");
    setNotice("");
    const { error: err } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: window.location.origin },
    });
    // On success the browser redirects to Google; only errors return here.
    if (err) setError(err.message);
  }

  async function logOut() {
    await supabase.auth.signOut();
    setProfile(null);
    setNotice("");
    setError("");
  }

  // --- Signed-in view ---
  if (session) {
    return (
      <main className="card">
        <h1 className="brand">Juroku</h1>
        <p className="subtitle">You&apos;re signed in.</p>

        {error && <div className="banner error">{error}</div>}
        {notice && <div className="banner ok">{notice}</div>}

        <div className="profile">
          <div className="row">
            <span className="k">Username</span>
            <span className="v">{profile?.username ?? "— not set —"}</span>
          </div>
          <div className="row">
            <span className="k">Email</span>
            <span className="v">{profile?.email ?? session.user.email}</span>
          </div>
          <div className="row">
            <span className="k">Status</span>
            <span className="v">{profile?.status ?? "…"}</span>
          </div>
        </div>

        {profile && profile.username === null && (
          <div className="field">
            <label htmlFor="set-username">Choose a username</label>
            <input
              id="set-username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <div className="hint">3–20 chars · lowercase letters, numbers, underscore</div>
            <button className="btn" style={{ marginTop: 10 }} onClick={saveUsername} disabled={busy}>
              {busy ? "Saving…" : "Save username"}
            </button>
          </div>
        )}

        <button className="btn secondary" onClick={logOut} style={{ marginTop: 10 }}>
          Log out
        </button>
      </main>
    );
  }

  // --- Auth form ---
  return (
    <main className="card">
      <h1 className="brand">Juroku</h1>
      <p className="subtitle">Create an account or sign in.</p>

      <div className="tabs">
        <button
          className={`tab ${mode === "register" ? "active" : ""}`}
          onClick={() => setMode("register")}
        >
          Register
        </button>
        <button
          className={`tab ${mode === "login" ? "active" : ""}`}
          onClick={() => setMode("login")}
        >
          Log in
        </button>
      </div>

      {error && <div className="banner error">{error}</div>}
      {notice && <div className="banner ok">{notice}</div>}

      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        {mode === "register" && (
          <div className="field">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <div className="hint">3–20 chars · lowercase letters, numbers, underscore</div>
          </div>
        )}

        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>

        {mode === "register" && (
          <div className="field">
            <label htmlFor="confirm">Confirm password</label>
            <input
              id="confirm"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </div>
        )}

        <button className="btn" type="submit" disabled={busy}>
          {busy ? "Please wait…" : mode === "register" ? "Create account" : "Log in"}
        </button>
      </form>

      <div className="divider">
        <span>or</span>
      </div>

      <button className="btn google" onClick={() => void continueWithGoogle()} disabled={busy}>
        <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
          <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.6 30.1 0 24 0 14.6 0 6.4 5.4 2.5 13.3l7.8 6C12.2 13.2 17.6 9.5 24 9.5z" />
          <path fill="#4285F4" d="M46.1 24.6c0-1.6-.1-2.8-.4-4.1H24v7.8h12.4c-.3 2-1.6 5-4.6 7l7.1 5.5c4.2-3.9 6.7-9.6 6.7-16.2z" />
          <path fill="#FBBC05" d="M10.3 28.7c-.5-1.5-.8-3-.8-4.7s.3-3.2.8-4.7l-7.8-6C.9 16.5 0 20.1 0 24s.9 7.5 2.5 10.7l7.8-6z" />
          <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.1-5.5c-2 1.4-4.6 2.3-8.8 2.3-6.4 0-11.8-3.7-13.7-9.8l-7.8 6C6.4 42.6 14.6 48 24 48z" />
        </svg>
        Continue with Google
      </button>
    </main>
  );
}
