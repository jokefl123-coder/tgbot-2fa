import io
import pyotp
import qrcode

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters
)

import os
TOKEN = os.getenv("TOKEN")

# =====================
# STATES
# =====================

REG_LOGIN, REG_PASSWORD, REG_2FA = range(3)
LOG_LOGIN, LOG_PASSWORD, LOG_2FA = range(3)

# =====================
# STORAGE
# =====================

users = {}       # user_id -> {login, password, secret}
sessions = {}    # user_id -> bool
temp = {}        # временные данные FSM


# =====================
# MENU
# =====================

def menu():
    return ReplyKeyboardMarkup(
        [
            ["📝 Регистрация", "🔐 Войти"],
            ["📚 Оценки", "🏠 Профиль"],
            ["🚪 Выход"]
        ],
        resize_keyboard=True
    )


# =====================
# QR
# =====================

def make_qr(secret, login):
    uri = pyotp.TOTP(secret).provisioning_uri(
        name=login,
        issuer_name="FSM Bot"
    )

    qr = qrcode.QRCode(box_size=10, border=2)
    qr.add_data(uri)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    bio = io.BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)

    return bio


# =====================
# START
# =====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 FSM бот запущен",
        reply_markup=menu()
    )


# =====================
# GRADES (НЕ FSM)
# =====================

async def grades(update: Update, context: ContextTypes.DEFAULT_TYPE):

    uid = str(update.effective_user.id)

    if not sessions.get(uid):
        await update.message.reply_text("❌ Войдите в систему")
        return

    await update.message.reply_text(
        "📚 Оценки:\n"
        "Математика: 5\n"
        "БД: 5\n"
        "Сети: 4\n"
        "Программирование: 5"
    )


# =====================
# REGISTER FSM
# =====================

async def reg_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введите логин:")
    return REG_LOGIN


async def reg_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    temp["login"] = update.message.text
    await update.message.reply_text("Введите пароль:")
    return REG_PASSWORD


async def reg_password(update: Update, context: ContextTypes.DEFAULT_TYPE):

    uid = str(update.effective_user.id)

    secret = pyotp.random_base32()

    temp[uid] = {
        "login": temp["login"],
        "password": update.message.text,
        "secret": secret
    }

    qr = make_qr(secret, temp["login"])

    await update.message.reply_text("📱 QR код:")
    await update.message.reply_photo(photo=qr)

    await update.message.reply_text("🔐 Введите 2FA код:")
    return REG_2FA


async def reg_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):

    uid = str(update.effective_user.id)
    code = update.message.text.strip()

    data = temp.get(uid)

    if not data:
        await update.message.reply_text("❌ ошибка")
        return ConversationHandler.END

    if not pyotp.TOTP(data["secret"]).verify(code):
        await update.message.reply_text("❌ неверный код")
        return REG_2FA

    users[uid] = data

    await update.message.reply_text("✅ регистрация завершена", reply_markup=menu())
    return ConversationHandler.END


# =====================
# LOGIN FSM
# =====================

async def log_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введите логин:")
    return LOG_LOGIN


async def log_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    temp["login"] = update.message.text
    await update.message.reply_text("Введите пароль:")
    return LOG_PASSWORD


async def log_password(update: Update, context: ContextTypes.DEFAULT_TYPE):

    uid = str(update.effective_user.id)

    for u, data in users.items():
        if data["login"] == temp["login"] and data["password"] == update.message.text:

            temp[uid] = {
                "uid": u,
                "secret": data["secret"],
                "login": data["login"]
            }

            qr = make_qr(data["secret"], data["login"])

            await update.message.reply_text("📱 QR входа:")
            await update.message.reply_photo(photo=qr)

            await update.message.reply_text("🔐 2FA код:")
            return LOG_2FA

    await update.message.reply_text("❌ неверные данные", reply_markup=menu())
    return ConversationHandler.END


async def log_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):

    uid = str(update.effective_user.id)
    data = temp.get(uid)

    if not data:
        await update.message.reply_text("❌ ошибка")
        return ConversationHandler.END

    if pyotp.TOTP(data["secret"]).verify(update.message.text.strip()):
        sessions[uid] = True

        await update.message.reply_text("✅ вход выполнен", reply_markup=menu())
        return ConversationHandler.END

    await update.message.reply_text("❌ неверный код")
    return LOG_2FA


# =====================
# MENU BUTTONS (ОБЫЧНЫЙ TEXT HANDLER)
# =====================

async def menu_router(update: Update, context: ContextTypes.DEFAULT_TYPE):

    text = update.message.text
    uid = str(update.effective_user.id)

    if text == "🏠 Профиль":
        if not sessions.get(uid):
            await update.message.reply_text("❌ войдите")
            return

        user = users.get(uid)

        await update.message.reply_text(
            f"👤 Профиль\n"
            f"Логин: {user['login']}"
        )

    elif text == "🚪 Выход":
        sessions.pop(uid, None)
        await update.message.reply_text("🚪 вышли")

    elif text == "📝 Регистрация":
        await reg_start(update, context)

    elif text == "🔐 Войти":
        await log_start(update, context)

    elif text == "📚 Оценки":
        await grades(update, context)


# =====================
# MAIN
# =====================

def main():

    app = Application.builder().token(TOKEN).build()

    register_fsm = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^📝 Регистрация$"), reg_start)],
        states={
            REG_LOGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_login)],
            REG_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_password)],
            REG_2FA: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_2fa)],
        },
        fallbacks=[]
    )

    login_fsm = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🔐 Войти$"), log_start)],
        states={
            LOG_LOGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_login)],
            LOG_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_password)],
            LOG_2FA: [MessageHandler(filters.TEXT & ~filters.COMMAND, log_2fa)],
        },
        fallbacks=[]
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(register_fsm)
    app.add_handler(login_fsm)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu_router))

    print("🤖 FSM bot running...")
    app.run_polling()


if __name__ == "__main__":
    main()