import type { ReactNode } from "react";

export const metadata = {
  title: "Juroku",
  description: "Auth demo — Supabase login + backend /me",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body
        style={{
          fontFamily: "system-ui, -apple-system, sans-serif",
          maxWidth: 560,
          margin: "48px auto",
          padding: "0 20px",
          color: "#111827",
          lineHeight: 1.5,
        }}
      >
        {children}
      </body>
    </html>
  );
}
