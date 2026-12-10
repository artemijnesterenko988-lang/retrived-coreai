import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import SignOutButton from "./SignOutButton";

export default async function ProfilePage() {
  const supabase = createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  const { data: profile } = await supabase
    .from("profiles")
    .select("display_name, plan, created_at")
    .eq("id", user.id)
    .single();

  return (
    <div className="container" style={{ padding: "48px 0", maxWidth: 560 }}>
      <h1 style={{ marginTop: 0 }}>Профиль</h1>
      <div className="card" style={{ display: "grid", gap: 12 }}>
        <p className="note">Имя: <span style={{ color: "var(--text)" }}>{profile?.display_name || "—"}</span></p>
        <p className="note">Email: <span style={{ color: "var(--text)" }}>{user.email}</span></p>
        <p className="note">Тариф: <span style={{ color: "var(--text)" }}>{profile?.plan ?? "free"}</span></p>
        <p className="note">ID: <span style={{ color: "var(--text)" }}>{user.id}</span></p>
      </div>
      <div style={{ display: "flex", gap: 12, marginTop: 20, flexWrap: "wrap" }}>
        <a className="btn btn-primary" href="/chat">Открыть чат</a>
        <SignOutButton />
      </div>
    </div>
  );
}
