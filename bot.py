from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    ConversationHandler,
    filters
)

import pyotp
import qrcode
import os
import json

TOKEN = "8615478202:AAFtTHYowZm3MJ2QyK5XYlqyf2z141lGRmg"

LOGIN = "student"
PASSWORD = "123456"

SECRET_FILE = "secret.txt"
USERS_FILE = "users.json"

ENTER_LOGIN = 1
ENTER_PASSWORD = 2
ENTER_2FA = 3


def get_secret():

    if not os.path.exists(SECRET_FILE):

        secret = pyotp.random_base32()

        with open(SECRET_FILE, "w") as f:
            f.write(secret)

        return secret

    with open(SECRET_FILE, "r") as f:
        return f.read().strip()


def load_users():

    if not os.path.exists(USERS_FILE):
        return []

    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_users(users):

    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=4)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "Система двухфакторной аутентификации\n\n"
        "/setup - получить QR-код\n"
        "/login - вход\n"
        "/grades - оценки\n"
        "/logout - выход"
    )


async def setup(update: Update, context: ContextTypes.DEFAULT_TYPE):

    secret = get_secret()

    totp = pyotp.TOTP(secret)

    uri = totp.provisioning_uri(
        name="student",
        issuer_name="Diploma2FA"
    )

    img = qrcode.make(uri)

    img.save("qrcode.png")

    await update.message.reply_photo(
        photo=open("qrcode.png", "rb"),
        caption="Отсканируйте QR-код через Google Authenticator"
    )


async def login(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "Введите логин:"
    )

    return ENTER_LOGIN


async def enter_login(update: Update, context: ContextTypes.DEFAULT_TYPE):

    context.user_data["login"] = update.message.text

    await update.message.reply_text(
        "Введите пароль:"
    )

    return ENTER_PASSWORD


async def enter_password(update: Update, context: ContextTypes.DEFAULT_TYPE):

    login = context.user_data["login"]
    password = update.message.text

    if login != LOGIN or password != PASSWORD:

        await update.message.reply_text(
            "❌ Неверный логин или пароль"
        )

        return ConversationHandler.END

    await update.message.reply_text(
        "Логин и пароль подтверждены.\n"
        "Введите код из Google Authenticator:"
    )

    return ENTER_2FA


async def enter_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):

    code = update.message.text

    secret = get_secret()

    totp = pyotp.TOTP(secret)

    if totp.verify(code):

        users = load_users()

        user_id = update.effective_user.id

        if user_id not in users:
            users.append(user_id)

        save_users(users)

        await update.message.reply_text(
            "✅ Авторизация успешна"
        )

    else:

        await update.message.reply_text(
            "❌ Неверный код"
        )

    return ConversationHandler.END


async def grades(update: Update, context: ContextTypes.DEFAULT_TYPE):

    users = load_users()

    user_id = update.effective_user.id

    if user_id not in users:

        await update.message.reply_text(
            "❌ Сначала выполните вход через /login"
        )

        return

    await update.message.reply_text(
        "📚 Электронный журнал\n\n"
        "Математика: 5\n"
        "Базы данных: 5\n"
        "Компьютерные сети: 4\n"
        "Программирование: 5"
    )


async def logout(update: Update, context: ContextTypes.DEFAULT_TYPE):

    users = load_users()

    user_id = update.effective_user.id

    if user_id in users:
        users.remove(user_id)

    save_users(users)

    await update.message.reply_text(
        "Вы вышли из системы"
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):

    await update.message.reply_text(
        "Операция отменена"
    )

    return ConversationHandler.END


def main():

    app = Application.builder().token(TOKEN).build()

    login_handler = ConversationHandler(
        entry_points=[
            CommandHandler("login", login)
        ],
        states={
            ENTER_LOGIN: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    enter_login
                )
            ],
            ENTER_PASSWORD: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    enter_password
                )
            ],
            ENTER_2FA: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    enter_2fa
                )
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel)
        ]
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("setup", setup))
    app.add_handler(CommandHandler("grades", grades))
    app.add_handler(CommandHandler("logout", logout))
    app.add_handler(login_handler)

    print("2FA бот запущен")

    app.run_polling()


if __name__ == "__main__":
    main()