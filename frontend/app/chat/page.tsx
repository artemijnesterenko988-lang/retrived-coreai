"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Msg = { role: "user" | "assistant"; content: string };

const API = process.env.NEXT_PUBLIC_API_URL || "";

export default function ChatPage() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    if (!API) {
      setError("Адрес API не задан (NEXT_PUBLIC_API_URL).");
      return;
    }

    const history: Msg[] = [...messages, { role: "user", content: text }];
    setMessages([...history, { role: "assistant", content: "" }]);
    setInput("");
    setBusy(true);
    setError(null);

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const { data } = await createClient().auth.getSession();
      const token = data.session?.access_token;
      if (!token) throw new Error("Сессия не найдена, войдите заново");

      const res = await fetch(`${API}/v1/chat/completions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ messages: history }),
        signal: controller.signal,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || `Ошибка ${res.status}`);
      }

      const reader = res.body!.getReader();
      const decoder = new TextDecoder();
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        setMessages((prev) => {
          const copy = [...prev];
          const last = copy[copy.length - 1];
          copy[copy.length - 1] = { ...last, content: last.content + chunk };
          return copy;
        });
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError((err as Error).message);
      }
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        return last && last.role === "assistant" && last.content === "" ? prev.slice(0, -1) : prev;
      });
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  return (
    <div className="chat">
      <h1 style={{ margin: "8px 0 16px", fontSize: 24 }}>Чат COREVA AI</h1>
      <div className="chat-box" style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
        {messages.length === 0 && (
          <p className="note">
            Напишите сообщение. Если модель не подключена, сервер сообщит об этом и ответа не будет.
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} style={{ marginBottom: 16 }}>
            <div className="note" style={{ marginBottom: 4 }}>{m.role === "user" ? "Вы" : "COREVA AI"}</div>
            <div>{m.content}</div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      {error && <p className="error" style={{ marginTop: 12 }}>{error}</p>}
      <form className="chat-form" onSubmit={send}>
        <input
          className="input"
          placeholder="Сообщение"
          value={input}
          maxLength={8000}
          onChange={(e) => setInput(e.target.value)}
        />
        {busy ? (
          <button className="btn" type="button" onClick={() => abortRef.current?.abort()}>Стоп</button>
        ) : (
          <button className="btn btn-primary" type="submit" disabled={!input.trim()}>Отправить</button>
        )}
      </form>
    </div>
  );
}
