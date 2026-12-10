import Link from "next/link";

const features = [
  { number: "01", title: "Код без лишней рутины", text: "Разбирай ошибки, проектируй архитектуру и создавай новые функции вместе с ИИ." },
  { number: "02", title: "Сайты и приложения", text: "Превращай идеи в интерфейсы, компоненты и полноценные цифровые продукты." },
  { number: "03", title: "Игры и проекты", text: "Продумывай игровые механики, логику, уровни и инструменты разработки." },
  { number: "04", title: "Файлы и документы", text: "Работай с материалами проекта и получай результаты в удобном формате." },
];

const plans = [
  { name: "Free", price: "Бесплатно", description: "Для знакомства с COREVA AI", items: ["Базовый доступ", "Основные возможности", "Лимиты будут объявлены позже"], featured: false },
  { name: "Pro", price: "Скоро", description: "Для регулярной работы и проектов", items: ["Расширенные возможности", "Больше ресурсов", "Приоритетный доступ"], featured: true },
  { name: "Ultra", price: "Скоро", description: "Максимум возможностей COREVA", items: ["Максимальные лимиты", "Продвинутые инструменты", "Дополнительные функции"], featured: false },
];

export default function HomePage() {
  return (
    <div className="landing">
      <div className="ambient ambient-one" aria-hidden="true" />
      <div className="ambient ambient-two" aria-hidden="true" />
      <section className="hero container">
        <div className="eyebrow"><span className="status-dot" /> НОВОЕ ПОКОЛЕНИЕ AI WORKSPACE</div>
        <h1>Твои идеи.<br /><span className="gradient-text">Новые возможности.</span></h1>
        <p className="hero-copy">COREVA AI — пространство для программирования, создания продуктов и решения сложных задач. Всё начинается с одной идеи.</p>
        <div className="hero-actions">
          <Link className="btn btn-primary btn-large" href="/signup">Начать бесплатно <span aria-hidden="true">↗</span></Link>
          <a className="btn btn-ghost btn-large" href="#features">Изучить возможности</a>
        </div>
        <div className="hero-meta"><span>Создавай быстрее</span><i /> <span>Думай шире</span><i /> <span>Развивайся с COREVA</span></div>
        <div className="preview-window">
          <div className="preview-top"><div className="window-dots"><b /><b /><b /></div><span>COREVA / WORKSPACE</span><span className="preview-live"><i /> PREVIEW</span></div>
          <div className="preview-body">
            <div className="preview-side"><div className="mini-logo">C</div><div className="side-line active" /><div className="side-line" /><div className="side-line short" /><div className="side-spacer" /><div className="side-avatar">U</div></div>
            <div className="preview-main"><div className="preview-greeting">ТВОЁ ПРОСТРАНСТВО</div><h2>С чего начнём?</h2><p>Опиши задачу — и преврати задумку в следующий проект.</p><div className="prompt-box"><span>Напиши идею своего следующего проекта...</span><span className="prompt-arrow">↑</span></div><div className="suggestions"><span>⌘ Помощь с кодом</span><span>✳ Создать сайт</span><span>◇ Разработать игру</span></div></div>
          </div>
        </div>
        <div className="scroll-cue"><span /> ПРОКРУТИ ВНИЗ</div>
      </section>

      <section id="features" className="container content-section">
        <div className="section-kicker">ВОЗМОЖНОСТИ</div>
        <div className="section-heading"><h2>Одна платформа.<br /><span className="muted-heading">Множество направлений.</span></h2><p>Инструменты для тех, кто хочет не просто спрашивать, а создавать.</p></div>
        <div className="feature-grid">{features.map((feature) => <article className="feature-card" key={feature.number}><div className="feature-number">{feature.number}</div><div className="feature-mark">✳</div><h3>{feature.title}</h3><p>{feature.text}</p><span className="feature-line" /></article>)}</div>
      </section>

      <section id="plans" className="container content-section plans-section">
        <div className="section-kicker">ТАРИФЫ</div>
        <div className="section-heading"><h2>Выбери свой<br /><span className="muted-heading">уровень возможностей.</span></h2><p>Система подписок появится позже. Сейчас тарифы представлены только для ознакомления — оплата и оформление недоступны.</p></div>
        <div className="plans-grid">{plans.map((plan) => <article className={`plan-card ${plan.featured ? "plan-featured" : ""}`} key={plan.name}><div className="plan-top"><span>{plan.name}</span>{plan.featured && <span className="plan-label">ПОПУЛЯРНЫЙ</span>}</div><div className="plan-price">{plan.price}</div><p className="plan-description">{plan.description}</p><div className="plan-divider" /><ul>{plan.items.map((item) => <li key={item}><span>✓</span>{item}</li>)}</ul><button className="plan-button" type="button" disabled>{plan.name === "Free" ? "Скоро будет доступен" : "Скоро"}</button></article>)}</div>
        <p className="plans-note">Никаких списаний и скрытых платежей — подписки пока не запущены.</p>
      </section>

      <section className="final-cta container"><div className="cta-glow" /><div className="section-kicker">ТВОЙ СЛЕДУЮЩИЙ ШАГ</div><h2>Большие идеи<br /><span className="gradient-text">начинаются здесь.</span></h2><p>Создай аккаунт и будь готов к запуску первой беты COREVA AI.</p><Link className="btn btn-primary btn-large" href="/signup">Создать аккаунт <span aria-hidden="true">↗</span></Link></section>
    </div>
  );
}
