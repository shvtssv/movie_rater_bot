
import logging #инструмент для ведения логов (записи что происходит в программе, какие ошибки)
import os # инструмент для работы с операционной системой (например, чтение переменных окружения)

from dotenv import load_dotenv #функция, которая читает файл .env (там лежит секретный токен бота)
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup #Update — объект, содержащий информацию о сообщении от пользователя
                                                                   #InlineKeyboardButton — кнопка внутри сообщения
                                                                   #InlineKeyboardMarkup — разметка (расположение) кнопок
from telegram.ext import (
    ApplicationBuilder, #ApplicationBuilder — создатель приложения (бота)
    CommandHandler,   #CommandHandler — обработчик команд (например, /start)
    MessageHandler,   #MessageHandler — обработчик обычных сообщений (не команд)
    ContextTypes,     #ContextTypes — типы контекста (дополнительная информация)
    filters,          #filters — фильтры (например, только текстовые сообщения)
)

from kino_client import extract_kp_id, get_movie_info  #extract_kp_id — функция, которая вытаскивает ID фильма из ссылки
                                                       #get_movie_info — функция, которая получает информацию о фильме по его ID
from storage import init_db, save_request              #init_db — функция, которая инициализирует базу данных
                                                       #save_request — функция, которая сохраняет запрос в базу данных

logging.basicConfig(     #logging.basicConfig — настраиваем логирование
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",  #format — формат записи: время - имя - уровень - сообщение
    level=logging.INFO,    #level=logging.INFO — уровень логирования (INFO — информационные сообщения)
)
logger = logging.getLogger(__name__)   #logger = logging.getLogger(__name__) — создаём объект логгера с именем текущего модуля


load_dotenv()   #load_dotenv() — загружаем переменные из файла .env
BOT_TOKEN = os.getenv("BOT_TOKEN")  #BOT_TOKEN = os.getenv("BOT_TOKEN") — читаем переменную окружения BOT_TOKEN


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None: 
    #async def — асинхронная функция (может ждать ответа от сервера, не блокируя программу)
    #update — объект с информацией о сообщении
    #context — контекст (дополнительные данные)
    text = (    #Создаём текст приветствия
        "Привет! Я бот, который показывает рейтинг фильма на Кинопоиске.\n\n"
        "Пришли мне ссылку вида:\n"
        "https://www.kinopoisk.ru/film/535341/\n\n"
        "Команды:\n"
        "/start — начать\n"
        "/help — справка\n"
        "/stats — статистика запросов"
    )
    await update.message.reply_text(text) #await update.message.reply_text(text) — отправляем ответ пользователю
    #await — "подожди, пока сообщение отправится"
    #Что делает эта функция? Отправляет приветственное сообщение при команде /start.


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None: #Просто вызывает функцию start
    #/help показывает то же, что и /start
    await start(update, context)


def format_movie_message(movie: dict) -> str: #Принимает словарь movie с информацией о фильме
    #Возвращает строку для отправки пользователю
    title = movie.get("title") or "Фильм" #movie.get("title") or "Фильм" — получаем название фильма, если его нет — пишем "Фильм"
    year = movie.get("year")  #year — год выпуска
    rating = movie.get("rating") #rating — рейтинг

    lines = [f"🎬 {title}" + (f" ({year})" if year else "")]
    #Создаём список строк. Первая строка: "🎬 Название фильма (год)" или "🎬 Название фильма"
    if rating is not None: #Проверяем, есть ли вообще рейтинг у фильма (не пустой ли он)
        lines.append(f"⭐ Рейтинг Кинопоиска: {rating}") #Добавляем строку с рейтингом (только если он есть)
        if rating >= 8.0: #Если рейтинг 8+ → совет "обязательно смотреть"
            lines.append("🔥 Обязателен к просмотру")
        elif rating >= 6.0: #Если рейтинг 6-8 → совет "крепкий фильм"
            lines.append("👍 Крепкий фильм")
        else:
            lines.append("🤷‍♂️ На любителя") #Если рейтинг ниже 6 → совет "на любителя"
    else:
        lines.append("Рейтинг недоступен") #Если рейтинга вообще нет → пишем "недоступен"

    return "\n".join(lines) #Берёт список строк lines и склеивает их через перенос строки в одну большую строку.


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None: #'обработать_ссылку', принимает данные о сообщении пользователя
    #и дополнительные инструменты, работает с ними, но сама ничего не возвращает
    message = update.message #message = update.message — Берём сообщение пользователя
    url = message.text.strip() #Берём текст сообщения (ссылку) и убираем пробелы

    await message.reply_text("⏳ Ищу информацию о фильме...") #Отправляем "жду..."

    movie_id = extract_kp_id(url) #Вытаскиваем ID фильма из ссылки
    if not movie_id: #Если ID не нашли → отправляем ошибку "это не ссылка на фильм"
        await message.reply_text(
            "❌ Похоже, это не ссылка на фильм Кинопоиска.\n"
            "Пришли, пожалуйста, полную ссылку вида:\n"
            "https://www.kinopoisk.ru/film/326/"
        )
        return

    movie = get_movie_info(movie_id) #Ищем инфу о фильме по ID
    if not movie: #Если инфу не нашли → отправляем ошибку "недоступен"
        await message.reply_text(
            "⚠️ Не удалось получить информацию о фильме.\n"
            "Возможно, сервис временно недоступен."
        )
        return

    # сохраняем статистику
    save_request(
        user_id=message.from_user.id,
        username=message.from_user.username,
        movie_id=movie_id,
        rating=movie.get("rating"),
    )

    text = format_movie_message(movie) #Форматируем инфу о фильме в красивый текст

    keyboard = [ #Создаём кнопку "Открыть на Кинопоиске" с ссылкой на фильм
        [
            InlineKeyboardButton(
                "🔗 Открыть на Кинопоиске", url=movie.get("url")
            )
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await message.reply_text(text, reply_markup=reply_markup) # Отправляем результат с кнопкой


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None: #Создаём функцию, которая показывает статистику и умеет ждать
    from storage import get_stats #Берём функцию "получить_статистику" из файла storage.py

    total, top_movies = get_stats() #total = сколько всего запросов сделано
    #top_movies = список самых популярных фильмов
    lines = [f"Всего запросов: {total}"] #Создаём список строк, начинаем с общего количества

    if top_movies:
        lines.append("\nТоп фильмов по запросам:") #Если фильмов нет, пишем "статистики нет"
        for title, count in top_movies: #Проходим по списку популярных фильмов, где каждый элемент содержит название и количество запросов
            lines.append(f"• {title} — {count}") #Добавляем строку в формате "• Название — 10"
    else:
        lines.append("Пока статистики нет — сделайте первые запросы 🙂")

    await update.message.reply_text("\n".join(lines))


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не задан в .env")

    init_db()

    application = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link)
    )

    application.run_polling()


if __name__ == "__main__":
    main()
