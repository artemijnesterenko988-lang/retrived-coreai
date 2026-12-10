export default function ChatPage() {
  return (
    <div className="chat">
      <h1 style={{ margin: "8px 0 16px", fontSize: 24 }}>Чат COREVA AI</h1>
      <div className="chat-box">
        <p className="note">
          Модель ещё не подключена. Ответы не генерируются: чат не имитирует ответ нейросети.
          Как только будет выбран провайдер модели и добавлены его ключи, здесь появится настоящая генерация.
        </p>
      </div>
      <form className="chat-form" onSubmit={(e) => e.preventDefault()}>
        <input className="input" placeholder="Сообщение (недоступно, модель не подключена)" disabled />
        <button className="btn" disabled type="submit">Отправить</button>
      </form>
    </div>
  );
}
