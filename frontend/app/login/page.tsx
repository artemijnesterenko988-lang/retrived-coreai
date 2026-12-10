"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { createClient } from "@/lib/supabase/client";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    const supabase = createClient();
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    setLoading(false);
    if (error) {
      setError(error.message);
      return;
    }
    router.push(params.get("next") || "/profile");
    router.refresh();
  }

  return (
    <form className="form" onSubmit={onSubmit}>
      <h1 style={{ margin: 0, fontSize: 24 }}>Вход</h1>
      <input className="input" type="email" placeholder="Email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <input className="input" type="password" placeholder="Пароль" required value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p className="error">{error}</p>}
      <button className="btn btn-primary" disabled={loading} type="submit">{loading ? "Входим…" : "Войти"}</button>
      <p className="note">Нет аккаунта? <Link href="/signup" style={{ color: "var(--emerald-soft)" }}>Регистрация</Link></p>
    </form>
  );
}

import Link from "next/link";

export default function LoginPage() {
  return (
    <Suspense fallback={<p className="note" style={{ textAlign: "center" }}>Загрузка…</p>}>
      <LoginForm />
    </Suspense>
  );
}
