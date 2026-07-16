import { createClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL as string;
const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY as string;

// Supabase owns the session client-side (signup/login/refresh). The backend
// only ever verifies the JWT this client mints.
export const supabase = createClient(url, anonKey);
