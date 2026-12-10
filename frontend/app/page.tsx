import Link from "next/link";

const features = [
  { title: "Программирование", text: "Написание, отладка и объяснение кода. Ревью изменений и подсказки по архитектуре." },
  { title: "Сайты и приложения", text: "От идеи до готового интерфейса: структура, компоненты, адаптивная вёрстка." },
  { title: "Разработка игр", text: "Механики, сценарии, логика уровней и помощь с движками." },
  { title: "Работа с файлами", text: "Анализ документов и данных, создание файлов и проектов для скачивания." },
];

export default function HomePage() {
  return (
    <>
      <section className="hero container">
        <h1>
          <span className="accent">Интеллект.</span> Создание.<br />Возможности.
        </h1>
        <p>
          COREVA AI помогает писать код, создавать сайты и игры, разбирать файлы и решать сложные задачи
          в одном рабочем пространстве.
        </p>
        <div className="hero-actions">
          <Link className="btn btn-primary" href="/signup">Начать работу</Link>
          <a className="btn" href="#features">Возможности</a>
        </div>
      </section>

      <section id="features" className="container">
        <h2>Что умеет COREVA AI</h2>
        <div className="grid">
          {features.map((f) => (
            <article key={f.title} className="card">
              <h3>{f.title}</h3>
              <p>{f.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="container">
        <h2>Статус</h2>
        <div className="card">
          <p>
            Регистрация, вход и профиль работают. Чат подключится к модели, когда будет выбран провайдер
            модели и добавлены его ключи. До этого чат не отвечает, и это не заглушка под видом ответа.
          </p>
        </div>
      </section>
    </>
  );
}
