"use client";

import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabaseClient";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const inputStyle: React.CSSProperties = {
  display: "block",
  width: "100%",
  padding: "8px 10px",
  margin: "6px 0",
  border: "1px solid #d1d5db",
  borderRadius: 8,
  fontSize: 15,
};

const buttonStyle: React.CSSProperties = {
  padding: "8px 14px",
  marginRight: 8,
  border: "1px solid #4f46e5",
  background: "#4f46e5",
  color: "#fff",
  borderRadius: 8,
  cursor: "pointer",
  fontSize: 14,
};

export default function Home() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<unknown>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  async function register() {
    setMessage("");
    const { error } = await supabase.auth.signUp({ email, password });
    setMessage(error ? `Register error: ${error.message}` : "Registered and signed in.");
  }

  async function logIn() {
    setMessage("");
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    setMessage(error ? `Login error: ${error.message}` : "Logged in.");
  }

  async function logOut() {
    await supabase.auth.signOut();
    setProfile(null);
    setMessage("");
  }

  async function loadProfile() {
    setMessage("");
    setProfile(null);
    const token = session?.access_token;
    if (!token) {
      setMessage("No session — register or log in first.");
      return;
    }
    const res = await fetch(`${API}/api/v1/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const body = await res.json();
    if (!res.ok) {
      setMessage(`API ${res.status}: ${JSON.stringify(body)}`);
      return;
    }
    setProfile(body);
  }

  return (
    <main>
      <h1 style={{ letterSpacing: "-0.02em" }}>Juroku</h1>
      <p style={{ color: "#6b7280" }}>
        Register with Supabase, then call the backend&apos;s <code>/api/v1/me</code>.
      </p>

      {!session ? (
        <section style={{ marginTop: 24 }}>
          <input
            style={inputStyle}
            placeholder="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <input
            style={inputStyle}
            placeholder="password (min 6 chars)"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <div style={{ marginTop: 10 }}>
            <button style={buttonStyle} onClick={register}>
              Register
            </button>
            <button style={buttonStyle} onClick={logIn}>
              Log in
            </button>
          </div>
        </section>
      ) : (
        <section style={{ marginTop: 24 }}>
          <p>
            Signed in as <strong>{session.user.email}</strong>
          </p>
          <button style={buttonStyle} onClick={loadProfile}>
            Load my profile (/me)
          </button>
          <button
            style={{ ...buttonStyle, background: "#fff", color: "#4f46e5" }}
            onClick={logOut}
          >
            Log out
          </button>
        </section>
      )}

      {message && <p style={{ marginTop: 16, color: "#b45309" }}>{message}</p>}
      {profile ? (
        <pre
          style={{
            marginTop: 16,
            background: "#0b1120",
            color: "#dbe4f3",
            padding: 16,
            borderRadius: 10,
            overflowX: "auto",
          }}
        >
          {JSON.stringify(profile, null, 2)}
        </pre>
      ) : null}
    </main>
  );
}
