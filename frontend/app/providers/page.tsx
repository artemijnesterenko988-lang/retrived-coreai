"use client";
import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { createClient } from "@/lib/supabase/client";
const API = process.env.NEXT_PUBLIC_API_URL || "";
const catalog = [
 ["openai","OpenAI","gpt-4.1-mini","Платный API; нужен действующий ключ."],
 ["anthropic","Anthropic","claude-sonnet-4-5","Платный API; нужен действующий ключ."],
 ["deepseek","DeepSeek","deepseek-chat","Есть отдельные тарифы и лимиты."],
 ["qwen","Qwen / Alibaba","qwen-plus","Бесплатный лимит зависит от региона и аккаунта."],
 ["openrouter","OpenRouter","openrouter/free","Есть бесплатные модели с лимитами."],
 ["google","Google Gemini","gemini-2.5-flash","Бесплатный уровень зависит от региона и модели."],
 ["groq","Groq","llama-3.3-70b-versatile","Есть бесплатные лимиты на некоторых моделях."],
 ["cerebras","Cerebras","llama-3.3-70b","Есть ограниченный бесплатный доступ к некоторым моделям."],
 ["mistral","Mistral","mistral-small-latest","Доступность зависит от плана и модели."],
 ["custom","Свой OpenAI-compatible API","model-name","Укажи совместимый Base URL и модель."]
] as const;
type Provider = {id:string;provider:string;label:string;base_url:string;model:string;created_at:string};
export default function ProvidersPage(){
 const [items,setItems]=useState<Provider[]>([]),[provider,setProvider]=useState("openrouter"),[label,setLabel]=useState("OpenRouter"),[key,setKey]=useState(""),[model,setModel]=useState("openrouter/free"),[base,setBase]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[testing,setTesting]=useState("");
 const selected=catalog.find(x=>x[0]===provider)!;
 async function authHeaders(){const {data}=await createClient().auth.getSession();if(!data.session?.access_token)throw new Error("Сначала войди в аккаунт COREVA.");return {Authorization:"Bearer "+data.session.access_token};}
 async function load(){if(!API)return;try{const h=await authHeaders();const r=await fetch(API+"/v1/providers",{headers:h});if(!r.ok)throw new Error("Не удалось загрузить список подключений.");const j=await r.json();setItems(j.data||[]);}catch(e){setError((e as Error).message);}}
 useEffect(()=>{load();},[]);
 function choose(v:string){setProvider(v);const item=catalog.find(x=>x[0]===v)!;setModel(item[2]);setLabel(item[1]);setBase("");}
 async function save(e:FormEvent){e.preventDefault();setError("");setNotice("");if(!API){setError("Backend API ещё не опубликован. Подключение пока недоступно.");return;}setBusy(true);try{const h=await authHeaders();const r=await fetch(API+"/v1/providers",{method:"POST",headers:{...h,"Content-Type":"application/json"},body:JSON.stringify({provider,label,api_key:key,model,base_url:base||null})});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.detail||"Не удалось сохранить API.");setKey("");setItems(old=>[j,...old]);setNotice("Подключение сохранено. Ключ зашифрован на сервере.");}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 async function test(id:string){setError("");setNotice("");setTesting(id);try{const h=await authHeaders();const r=await fetch(API+"/v1/providers/"+id+"/test",{method:"POST",headers:h});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.detail||"Проверка не прошла.");setNotice(j.models?.length?"Подключение работает. Найдено моделей: "+j.models.length+".":j.note||"Ключ принят провайдером.");}catch(e){setError((e as Error).message);}finally{setTesting("");}}
 async function remove(id:string){if(!confirm("Удалить сохранённое подключение?"))return;try{const h=await authHeaders();const r=await fetch(API+"/v1/providers/"+id,{method:"DELETE",headers:h});if(!r.ok)throw new Error("Не удалось удалить подключение.");setItems(old=>old.filter(x=>x.id!==id));}catch(e){setError((e as Error).message);}}
 return <main className="portal-page"><header className="portal-head"><Link href="/chat" className="portal-brand"><span className="portal-logo">C</span> COREVA</Link><nav><Link href="/chat">Чат</Link><Link href="/models">Модели</Link><Link className="active" href="/providers">Провайдеры</Link><Link href="/accounts">Аккаунт</Link></nav></header><section className="portal-content"><div className="portal-kicker">COREVA / CONNECTIONS</div><h1>Подключения API</h1><p className="portal-lead">Добавляй собственные ключи, проверяй доступ и используй разные модели в одном чате.</p>
 {error&&<div className="portal-alert">{error}</div>}{notice&&<div className="portal-success">{notice}</div>}
 <div className="provider-layout"><form className="provider-form" onSubmit={save}><div className="portal-section-title">Новое подключение</div><label>Провайдер<select value={provider} onChange={e=>choose(e.target.value)}>{catalog.map(p=><option key={p[0]} value={p[0]}>{p[1]}</option>)}</select></label><div className="provider-help">{selected[3]}</div><label>Название подключения<input value={label} onChange={e=>setLabel(e.target.value)} required maxLength={80}/></label><label>API key<input value={key} onChange={e=>setKey(e.target.value)} type="password" autoComplete="off" placeholder="Вставь API key" required minLength={8}/></label><label>Модель<input value={model} onChange={e=>setModel(e.target.value)} required maxLength={120}/></label><label>Base URL<input value={base} onChange={e=>setBase(e.target.value)} placeholder={provider==="custom"?"https://api.example.com/v1":"Автоматически для провайдера"}/></label><button className="portal-primary" disabled={busy}>{busy?"Сохраняю…":"Сохранить подключение"}</button><small className="provider-footnote">Ключ не показывается повторно и хранится в зашифрованном виде. Не делись им.</small></form>
 <div className="provider-list"><div className="portal-section-title">Мои подключения <span>{items.length}</span></div>{items.length===0?<div className="portal-empty">Пока нет подключённых провайдеров.<br/>Добавь первый API выше.</div>:items.map(item=><article className="provider-card" key={item.id}><div className="provider-card-top"><div><strong>{item.label}</strong><small>{catalog.find(p=>p[0]===item.provider)?.[1]||item.provider}</small></div><span className="provider-bullet"/></div><div className="provider-model">{item.model}</div><div className="provider-url">{item.base_url}</div><div className="provider-actions"><button onClick={()=>test(item.id)} disabled={!!testing}>{testing===item.id?"Проверяю…":"Проверить API"}</button><button className="danger-link" onClick={()=>remove(item.id)}>Удалить</button></div></article>)}</div></div></section></main>;
}
