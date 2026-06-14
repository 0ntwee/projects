import sqlite3
import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
import config

# ========== ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ ==========
def init_db():
    conn = sqlite3.connect('reminders.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS feelings
                 (date TEXT PRIMARY KEY, mood TEXT, note TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS meds
                 (id INTEGER PRIMARY KEY, name TEXT, time TEXT)''')
    conn.commit()
    conn.close()

init_db()

# ========== КОМАНДЫ БОТА ==========

# Стартовая команда
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("💊 Сегодняшние таблетки", callback_data='today_meds')],
        [InlineKeyboardButton("😊 Как самочувствие?", callback_data='how_feeling')],
        [InlineKeyboardButton("📅 Посмотреть статистику", callback_data='stats')],
        [InlineKeyboardButton("🆘 Спросить про симптом", callback_data='ask_symptom')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "Привет! Я твой медицинский помощник.\nВыбери действие:",
        reply_markup=reply_markup
    )

# Простое напоминание: покажем какие таблетки в это время
async def today_meds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    now = datetime.datetime.now().strftime("%H:%M")
    # Для прототипа — жёстко зададим расписание
    med_schedule = {
        "08:00": "Витамин D",
        "20:00": "Магний"
    }
    
    meds_today = [med for time, med in med_schedule.items() if time >= now[:5]]
    
    if meds_today:
        text = "💊 Остались на сегодня:\n• " + "\n• ".join(meds_today)
    else:
        text = "На сегодня таблетки все приняты! 🌟"
    
    await update.callback_query.message.reply_text(text)
    await update.callback_query.answer()

# Календарь самочувствия
async def how_feeling(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🌞 Отлично", callback_data='mood_great')],
        [InlineKeyboardButton("🙂 Нормально", callback_data='mood_ok')],
        [InlineKeyboardButton("😐 Так себе", callback_data='mood_meh')],
        [InlineKeyboardButton("😫 Плохо", callback_data='mood_bad')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.callback_query.message.reply_text(
        "Как ты себя чувствуешь сегодня?",
        reply_markup=reply_markup
    )
    await update.callback_query.answer()

# Сохраняем настроение
async def save_mood(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    mood_map = {
        'mood_great': '🌞 Отлично',
        'mood_ok': '🙂 Нормально', 
        'mood_meh': '😐 Так себе',
        'mood_bad': '😫 Плохо'
    }
    mood = mood_map[query.data]
    today = datetime.date.today().isoformat()
    
    conn = sqlite3.connect('reminders.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO feelings (date, mood, note) VALUES (?, ?, ?)",
              (today, mood, ""))
    conn.commit()
    conn.close()
    
    await query.message.reply_text(f"Запомнила! Сегодня: {mood} 💝")
    await query.answer()

# Показываем статистику за последнюю неделю
async def show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect('reminders.db')
    c = conn.cursor()
    last_week = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    c.execute("SELECT date, mood FROM feelings WHERE date >= ? ORDER BY date DESC", (last_week,))
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        await update.callback_query.message.reply_text("Пока нет записей о самочувствии. Начни сегодня! 📝")
    else:
        text = "📊 *Твоё самочувствие за неделю:*\n"
        for date, mood in rows:
            text += f"• {date}: {mood}\n"
        await update.callback_query.message.reply_text(text, parse_mode='Markdown')
    await update.callback_query.answer()

# Простейший ИИ без галлюцинаций (только по базе знаний)
async def ask_symptom(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text(
        "Опиши одним сообщением свой симптом.\n"
        "Я поищу информацию в проверенных источниках (инструкциях к лекарствам)."
    )
    context.user_data['waiting_for_symptom'] = True
    await update.callback_query.answer()

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get('waiting_for_symptom'):
        symptom = update.message.text
        # Поиск в "базе знаний" (пока просто пример)
        answer = simple_medical_rag(symptom)
        await update.message.reply_text(
            f"🤔 По твоему запросу «{symptom}»:\n\n{answer}\n\n"
            "⚠️ Это справочная информация, не заменяет врача."
        )
        context.user_data['waiting_for_symptom'] = False

def simple_medical_rag(query):
    """Примитивный поиск по инструкциям"""
    # Временно — заглушка. Потом заменим на реальный поиск по папке knowledge/
    knowledge_base = {
        "головная боль": "Согласно инструкции к ибупрофену: при головной боли взрослым по 200-400 мг, не более 1200 мг в сутки. Не принимать при язве желудка.",
        "температура": "При температуре выше 38.5°C можно принять парацетамол 500 мг. Обильное питьё и покой.",
        "кашель": "При сухом кашле рекомендуются препараты с декстрометорфаном. При влажном — амброксол. Обязательно проветривать помещение."
    }
    
    for key, answer in knowledge_base.items():
        if key in query.lower():
            return answer
    
    return "В моей базе знаний нет точной информации по этому симптому. Пожалуйста, обратись к врачу или опиши симптом подробнее (температура, головная боль, кашель)."

# ========== ЗАПУСК БОТА ==========
def main():
    app = Application.builder().token(config.TOKEN).build()
    
    # Команды
    app.add_handler(CommandHandler("start", start))
    
    # Колбэки от кнопок
    app.add_handler(CallbackQueryHandler(today_meds, pattern='today_meds'))
    app.add_handler(CallbackQueryHandler(how_feeling, pattern='how_feeling'))
    app.add_handler(CallbackQueryHandler(save_mood, pattern='mood_'))
    app.add_handler(CallbackQueryHandler(show_stats, pattern='stats'))
    app.add_handler(CallbackQueryHandler(ask_symptom, pattern='ask_sympton|ask_symptom'))
    
    # Обработка текстовых сообщений
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("Бот запущен! 🚀")
    app.run_polling()

if __name__ == '__main__':
    main()
