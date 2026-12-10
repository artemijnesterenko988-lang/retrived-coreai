"use client";

import { useState } from "react";
import Link from "next/link";
import { createClient } from "@/lib/supabase/client";

export default function SignupPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setError("Пароль должен быть не короче 8 символов");
      return;
    }
    setLoading(true);
    setError(null);
    const supabase = createClient();
    const { error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        data: { display_name: name },
        emailRedirectTo: `${window.location.origin}/auth/callback?next=/profile`,
      },
    });
    setLoading(false);
    if (error) {
      setError(error.message);
      return;
    }
    setDone(true);
  }

  if (done) {
    return (
      <div className="form">
        <h1 style={{ margin: 0, fontSize: 24 }}>Проверьте почту</h1>
        <p className="note">Мы отправили письмо для подтверждения на {email}. После подтверждения вы попадёте в профиль.</p>
        <Link className="btn btn-primary" href="/login">Перейти ко входу</Link>
      </div>
    );
  }

  return (
    <form className="form" onSubmit={onSubmit}>
      <h1 style={{ margin: 0, fontSize: 24 }}>Регистрация</h1>
      <input className="input" placeholder="Имя" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
      <input className="input" type="email" placeholder="Email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <input className="input" type="password" placeholder="Пароль (от 8 символов)" required value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p className="error">{error}</p>}
      <button className="btn btn-primary" disabled={loading} type="submit">{loading ? "Создаём…" : "Создать аккаунт"}</button>
      <p className="note">Уже есть аккаунт? <Link href="/login" style={{ color: "var(--emerald-soft)" }}>Войти</Link></p>
    </form>
  );
}
