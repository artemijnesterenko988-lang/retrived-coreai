"use client";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";

type Message = { role: "user" | "assistant"; content: string };
type Chat = { id: string; title: string; messages: Message[]; updatedAt: number };
type Provider = { id: string; provider: string; label: string; model: string };
const API = process.env.NEXT_PUBLIC_API_URL || "";
const HISTORY = "coreva-history-v1";
const PREFS = "coreva-prefs-v1";
const makeId = () => (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Date.now()) + Math.random());

export default function ChatPage() {
  const [chats, setChats] = useState<Chat[]>([]);
  const [activeId, setActiveId] = useState("");
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [drawer, setDrawer] = useState(false);
  const [settings, setSettings] = useState(false);
  const [compact, setCompact] = useState(false);
  const [accent, setAccent] = useState("mint");
  const [model, setModel] = useState("Модель сервера");
  const [modelReady, setModelReady] = useState(false);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [providerId, setProviderId] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(HISTORY) || "[]");
      if (Array.isArray(saved)) { setChats(saved); if (saved.length) setActiveId(saved[0].id); }
      const prefs = JSON.parse(localStorage.getItem(PREFS) || "{}");
      setCompact(Boolean(prefs.compact));
      if (["mint", "blue", "violet", "amber"].includes(prefs.accent)) setAccent(prefs.accent);
    } catch { /* ignore invalid browser data */ }
  }, []);
  useEffect(() => { try { localStorage.setItem(HISTORY, JSON.stringify(chats)); } catch { /* storage full */ } }, [chats]);
  useEffect(() => {
    try { localStorage.setItem(PREFS, JSON.stringify({ compact, accent })); } catch { /* ignore */ }
    document.documentElement.dataset.corevaAccent = accent;
  }, [compact, accent]);
  useEffect(() => {
    let cancelled = false;
    async function loadModel() {
      if (!API) return;
      try {
        const { data } = await createClient().auth.getSession();
        if (!data.session?.access_token) return;
        const res = await fetch(API + "/v1/models", { headers: { Authorization: "Bearer " + data.session.access_token } });
        if (!res.ok) return;
        const body = await res.json();
        if (!cancelled && Array.isArray(body.data) && body.data.length) {
          setModel(body.data[0].id || "Модель сервера"); setModelReady(true);
        }
      } catch { /* model stays unavailable */ }
    }
    loadModel();
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {
    let cancelled = false;
    async function loadProviders() {
      if (!API) return;
      try {
        const { data } = await createClient().auth.getSession();
        if (!data.session?.access_token) return;
        const res = await fetch(API + "/v1/providers", { headers: { Authorization: "Bearer " + data.session.access_token } });
        if (!res.ok) return;
        const body = await res.json();
        if (!cancelled && Array.isArray(body.data)) {
          setProviders(body.data);
          if (body.data.length) setProviderId((old) => old || body.data[0].id);
        }
      } catch { /* provider list unavailable */ }
    }
    loadProviders();
    return () => { cancelled = true; };
  }, []);
  const active = chats.find((chat) => chat.id === activeId);
  const messages = active?.messages || [];
  const visible = useMemo(() => chats.filter((chat) => chat.title.toLowerCase().includes(search.toLowerCase())).sort((a,b) => b.updatedAt-a.updatedAt), [chats,search]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  function newChat() {
    abortRef.current?.abort();
    const chat = { id: makeId(), title: "Новый чат", messages: [], updatedAt: Date.now() };
    setChats((old) => [chat, ...old]); setActiveId(chat.id); setInput(""); setError(""); setDrawer(false);
    window.setTimeout(() => inputRef.current?.focus(), 40);
  }
  function deleteChat(id: string) {
    const next = chats.filter((chat) => chat.id !== id);
    setChats(next); if (activeId === id) setActiveId(next[0]?.id || "");
  }
  async function send(event?: FormEvent) {
    event?.preventDefault();
    const prompt = input.trim();
    if (!prompt || busy) return;
    if (!API) { setError("Чат пока не подключён: на сайте не задан адрес API. Сообщение не отправлено."); return; }
    const id = activeId || makeId();
    const old = chats.find((chat) => chat.id === id);
    const history: Message[] = [...(old?.messages || []), { role: "user", content: prompt }];
    const base = old || { id, title: prompt.slice(0,40) || "Новый чат", messages: [], updatedAt: Date.now() };
    setActiveId(id);
    setChats((items) => [{ ...base, title: base.title === "Новый чат" ? prompt.slice(0,40) : base.title, messages: [...history,{role:"assistant",content:""}], updatedAt: Date.now() }, ...items.filter((item) => item.id !== id)]);
    setInput(""); setBusy(true); setError("");
    const controller = new AbortController(); abortRef.current = controller;
    try {
      const { data } = await createClient().auth.getSession();
      const token = data.session?.access_token;
      if (!token) throw new Error("Сессия не найдена. Войдите в аккаунт заново.");
      const res = await fetch(API + "/v1/chat/completions", {
        method:"POST", headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
        body:JSON.stringify({messages:history,provider_id:providerId||null,model:providers.find((item)=>item.id===providerId)?.model}), signal:controller.signal
      });
      if (!res.ok) { const body = await res.json().catch(() => null); throw new Error(body?.detail || "Ошибка сервера " + res.status); }
      if (!res.body) throw new Error("Сервер не вернул поток ответа.");
      const reader = res.body.getReader(); const decoder = new TextDecoder();
      while (true) {
        const part = await reader.read(); if (part.done) break;
        const chunk = decoder.decode(part.value, {stream:true});
        setChats((items) => items.map((item) => item.id === id ? {
          ...item, messages:item.messages.map((msg,index) => index === item.messages.length-1 ? {...msg,content:msg.content+chunk} : msg), updatedAt:Date.now()
        } : item));
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError((err as Error).message || "Не удалось получить ответ.");
      setChats((items) => items.map((item) => item.id === id ? {...item,messages:item.messages.filter((msg,index) => !(index === item.messages.length-1 && msg.role === "assistant" && !msg.content))} : item));
    } finally { setBusy(false); abortRef.current = null; }
  }

  return <div className="workspace">
    <aside className={"workspace-sidebar " + (drawer ? "is-open" : "")}>
      <div className="workspace-brand"><div className="coreva-mark">C</div><div><strong>COREVA</strong><span>AI WORKSPACE</span></div><button className="icon-button mobile-close" onClick={() => setDrawer(false)}>×</button></div>
      <button className="new-chat-button" onClick={newChat}><span>＋</span> Новый чат <kbd>⌘ K</kbd></button>
      <label className="chat-search"><span>⌕</span><input value={search} onChange={(e)=>setSearch(e.target.value)} placeholder="Поиск чатов"/></label>
      <div className="sidebar-label">ИСТОРИЯ ЧАТОВ</div>
      <div className="history-list">{visible.length ? visible.map((chat)=><div className={"history-item "+(chat.id===activeId?"selected":"")} key={chat.id}>
        <button className="history-select" onClick={()=>{setActiveId(chat.id);setDrawer(false);}}><span className="history-icon">◌</span><span className="history-title">{chat.title}</span></button>
        <button className="history-delete" onClick={()=>deleteChat(chat.id)} aria-label="Удалить чат">×</button>
      </div>) : <div className="history-empty">{search ? "Ничего не найдено" : "Твои беседы появятся здесь"}</div>}</div>
      <div className="sidebar-bottom"><a className="sidebar-link" href="/models"><span>◇</span> Модели</a><a className="sidebar-link" href="/providers"><span>⌘</span> Провайдеры API</a><button className="sidebar-link" onClick={()=>setSettings(true)}><span>⚙</span> Настройки</button><a className="sidebar-link" href="/accounts"><span>◉</span> Аккаунт</a>
        <div className="workspace-user"><div className="user-avatar">U</div><div><strong>Мой аккаунт</strong><span>COREVA member</span></div><b>···</b></div>
      </div>
    </aside>
    {drawer && <button className="sidebar-scrim" onClick={()=>setDrawer(false)} aria-label="Закрыть меню"/>}
    <main className="workspace-main">
      <header className="workspace-topbar"><div className="topbar-left"><button className="icon-button menu-toggle" onClick={()=>setDrawer(true)}>☰</button><div className="breadcrumb"><span>WORKSPACE</span><i>/</i><strong>AI Chat</strong></div></div>
        <div className="topbar-actions"><label className="model-chip"><span className="model-indicator"/><select aria-label="Выбрать провайдера" value={providerId} onChange={(e)=>setProviderId(e.target.value)}><option value="">Серверная модель</option>{providers.map((item)=><option key={item.id} value={item.id}>{item.label} · {item.model}</option>)}</select><span className="chevron">⌄</span></label><button className="icon-button" onClick={()=>setSettings(true)}>⚙</button></div>
      </header>
      <section className="conversation-area">
        {messages.length===0 ? <div className="welcome-panel">
          <div className="welcome-orbit"><div className="orbit-core">C</div><i/><b/></div><div className="welcome-eyebrow">YOUR AI WORKSPACE</div>
          <h1>Что создадим<br/><span>сегодня?</span></h1><p>Общайся с AI, исследуй идеи и превращай мысли в реальные проекты.</p>
          <div className="starter-grid">{[["⌘","Написать код","Создать функцию или найти ошибку"],["◇","Создать проект","Сайт, приложение или игру"],["✳","Изучить тему","Получить объяснение и план"],["↗","Найти идею","Открыть новое направление"]].map(([icon,title,desc])=><button className="starter-card" key={title} onClick={()=>setInput(title+": ")}><span>{icon}</span><strong>{title}</strong><small>{desc}</small></button>)}</div>
        </div> : <div className={"message-list "+(compact?"compact":"")}>
          {messages.map((msg,index)=><article className={"message-row "+msg.role} key={index}><div className={"message-avatar "+msg.role}>{msg.role==="assistant"?"C":"U"}</div><div className="message-content"><div className="message-author">{msg.role==="assistant"?"COREVA AI":"ТЫ"} <span>{msg.role==="assistant"?"· ASSISTANT":""}</span></div><div className="message-text">{msg.content || (busy && index===messages.length-1 ? <span className="typing-dots"><i/><i/><i/></span> : "")}</div></div></article>)}<div ref={bottomRef}/>
        </div>}
      </section>
      <div className="composer-wrap">{error && <div className="chat-error">{error}</div>}
        <form className="composer" onSubmit={send}><textarea ref={inputRef} value={input} onChange={(e)=>setInput(e.target.value)} onKeyDown={(e)=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send();}}} placeholder="Спроси COREVA AI о чём угодно..." rows={1} maxLength={8000}/>
          <div className="composer-bottom"><div className="composer-tools"><button type="button" className="tool-button" onClick={()=>setError("Файловый API ещё не подключён.")}>＋ <span>Добавить</span></button><span className="composer-hint">Enter — отправить · Shift + Enter — новая строка</span></div>
            {busy?<button type="button" className="send-button stop-button" onClick={()=>abortRef.current?.abort()}>■</button>:<button type="submit" className="send-button" disabled={!input.trim()} aria-label="Отправить">↑</button>}
          </div>
        </form><div className="composer-disclaimer">COREVA AI может допускать ошибки. Проверяй важную информацию.</div>
      </div>
    </main>
    {settings && <div className="settings-backdrop" onMouseDown={(e)=>{if(e.target===e.currentTarget)setSettings(false);}}><section className="settings-panel">
      <div className="settings-heading"><div><span>PERSONALIZATION</span><h2>Настройки</h2></div><button className="icon-button" onClick={()=>setSettings(false)}>×</button></div>
      <div className="settings-section"><h3>Внешний вид</h3><p>Настрой рабочее пространство под себя.</p>
        <label className="setting-row"><span><strong>Компактный режим</strong><small>Уменьшить расстояние между сообщениями</small></span><input type="checkbox" checked={compact} onChange={(e)=>setCompact(e.target.checked)}/></label>
        <div className="setting-row"><span><strong>Цвет акцента</strong><small>Выбери цвет интерфейса</small></span><div className="accent-options">{["mint","blue","violet","amber"].map((color)=><button key={color} className={"accent-dot "+color+(accent===color?" active":"")} onClick={()=>setAccent(color)} aria-label={color}/>)}</div></div>
      </div>
      <div className="settings-section"><h3>Модели и API</h3><p>Сейчас чат использует модель, настроенную на сервере COREVA.</p>
        <div className="provider-status"><span className={modelReady?"status-online":"status-offline"}/><div><strong>{modelReady?model:"Модель не подключена"}</strong><small>{modelReady?"Модель доступна на сервере":"Нужно настроить API сервера"}</small></div></div>
        <div className="provider-note">Личные ключи Qwen, DeepSeek и OpenRouter нужно хранить на сервере в зашифрованном виде. Не вставляй секретные ключи в браузер.</div>
      </div><button className="settings-done" onClick={()=>setSettings(false)}>Готово</button>
    </section></div>}
  </div>;
}