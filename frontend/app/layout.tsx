import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "Juroku",
  description: "Sign up or log in with Supabase, backed by the FastAPI API.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
