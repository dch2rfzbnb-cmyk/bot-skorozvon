import logging
import warnings
warnings.filterwarnings("ignore", message=".*per_message.*", category=UserWarning)
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ConversationHandler, ContextTypes, filters,
)
from config import TELEGRAM_BOT_TOKEN
import db
import skorozvon_client as sk

logger = logging.getLogger(__name__)

# ── Conversation states ──────────────────────────────────────────────────────
(
    MAIN_MENU,
    ADD_MAP_PROJECT,
    ADD_MAP_CHAT,
    REMOVE_MAP_SELECT,
    ADD_ADMIN_WAIT,
    ADMINS_MENU,
    REMOVE_ADMIN_SELECT,
) = range(7)


# ── Auth guard ───────────────────────────────────────────────────────────────

async def _require_admin(update: Update) -> bool:
    user_id = update.effective_user.id
    if not await db.is_admin(user_id):
        await update.effective_message.reply_text("⛔ Нет доступа.")
        return False
    return True


# ── Keyboards ────────────────────────────────────────────────────────────────

def _main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Маппинги", callback_data="map_list")],
        [InlineKeyboardButton("➕ Добавить маппинг", callback_data="map_add")],
        [InlineKeyboardButton("➖ Удалить маппинг", callback_data="map_remove")],
        [InlineKeyboardButton("👥 Администраторы", callback_data="admins")],
        [InlineKeyboardButton("🔄 Обновить проекты из Скорозвона", callback_data="refresh_projects")],
    ])


# ── /admin entry point ───────────────────────────────────────────────────────

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await _require_admin(update):
        return ConversationHandler.END
    await update.message.reply_text("🛠 Панель управления:", reply_markup=_main_kb())
    return MAIN_MENU


# ── Main menu callbacks ──────────────────────────────────────────────────────

async def cb_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    logger.info("cb_main_menu called: data=%s user=%s", query.data, update.effective_user.id)
    await query.answer()
    if not await _require_admin(update):
        return ConversationHandler.END

    data = query.data

    if data == "map_list":
        mappings = await db.get_all_mappings()
        if not mappings:
            text = "Маппингов нет."
        else:
            lines = [f"<b>{m['project_name']}</b>\n  └ chat: <code>{m['tg_chat_id']}</code>" for m in mappings]
            text = "📋 Активные маппинги:\n\n" + "\n\n".join(lines)
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=_back_kb())
        return MAIN_MENU

    if data == "map_add":
        return await _show_project_list(query, context)

    if data == "map_remove":
        return await _show_remove_map_list(query)

    if data == "admins":
        return await _show_admins_menu(query)

    if data == "refresh_projects":
        await query.edit_message_text("⏳ Загружаю проекты из Скорозвона...")
        try:
            projects = await sk.fetch_all_projects()
            await db.save_sk_projects(projects)
            await query.edit_message_text(
                f"✅ Обновлено {len(projects)} проектов.",
                reply_markup=_back_kb()
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Ошибка: {e}", reply_markup=_back_kb())
        return MAIN_MENU

    if data == "back":
        await query.edit_message_text("🛠 Панель управления:", reply_markup=_main_kb())
        return MAIN_MENU

    return MAIN_MENU


def _back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back")]])


# ── Add mapping: select project ──────────────────────────────────────────────

async def _show_project_list(query, context) -> int:
    projects = await db.get_sk_projects()
    if not projects:
        await query.edit_message_text(
            "Список проектов пуст. Нажмите «Обновить проекты» сначала.",
            reply_markup=_back_kb()
        )
        return MAIN_MENU

    # Build paginated keyboard (max 8 per page)
    page = context.user_data.get("proj_page", 0)
    per_page = 8
    start = page * per_page
    chunk = projects[start:start + per_page]

    buttons = [[InlineKeyboardButton(p["title"], callback_data=f"proj_{p['project_id']}")] for p in chunk]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data="proj_prev"))
    if start + per_page < len(projects):
        nav.append(InlineKeyboardButton("➡️", callback_data="proj_next"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back")])

    total_pages = (len(projects) - 1) // per_page + 1
    await query.edit_message_text(
        f"➕ Выберите проект (стр. {page+1}/{total_pages}):",
        reply_markup=InlineKeyboardMarkup(buttons)
    )
    return ADD_MAP_PROJECT


async def cb_add_map_project(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "proj_next":
        context.user_data["proj_page"] = context.user_data.get("proj_page", 0) + 1
        return await _show_project_list(query, context)
    if query.data == "proj_prev":
        context.user_data["proj_page"] = max(0, context.user_data.get("proj_page", 0) - 1)
        return await _show_project_list(query, context)
    if query.data == "back":
        context.user_data.pop("proj_page", None)
        await query.edit_message_text("🛠 Панель управления:", reply_markup=_main_kb())
        return MAIN_MENU

    if query.data.startswith("proj_"):
        project_id = query.data[5:]
        projects = await db.get_sk_projects()
        proj = next((p for p in projects if p["project_id"] == project_id), None)
        if not proj:
            await query.edit_message_text("Проект не найден.", reply_markup=_back_kb())
            return MAIN_MENU
        context.user_data["pending_project_id"] = project_id
        context.user_data["pending_project_name"] = proj["title"]
        context.user_data.pop("proj_page", None)
        await query.edit_message_text(
            f"Проект: <b>{proj['title']}</b>\n\nВведите Telegram chat_id чата:\n"
            f"(например: <code>-1001234567890</code>)",
            parse_mode="HTML"
        )
        return ADD_MAP_CHAT

    return ADD_MAP_PROJECT


async def cb_add_map_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    project_id = context.user_data.get("pending_project_id")
    project_name = context.user_data.get("pending_project_name")

    if not project_id:
        await update.message.reply_text("Что-то пошло не так. Начните заново /admin")
        return ConversationHandler.END

    if not text.lstrip("-").isdigit():
        await update.message.reply_text("❌ Неверный формат. Введите числовой chat_id:")
        return ADD_MAP_CHAT

    await db.add_mapping(project_id, project_name, text)
    context.user_data.pop("pending_project_id", None)
    context.user_data.pop("pending_project_name", None)

    await update.message.reply_text(
        f"✅ Маппинг добавлен:\n<b>{project_name}</b> → <code>{text}</code>",
        parse_mode="HTML",
        reply_markup=_main_kb()
    )
    return MAIN_MENU


# ── Remove mapping ───────────────────────────────────────────────────────────

async def _show_remove_map_list(query) -> int:
    mappings = await db.get_all_mappings()
    if not mappings:
        await query.edit_message_text("Маппингов нет.", reply_markup=_back_kb())
        return MAIN_MENU

    buttons = [
        [InlineKeyboardButton(f"❌ {m['project_name']}", callback_data=f"delmap_{m['project_id']}")]
        for m in mappings
    ]
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back")])
    await query.edit_message_text("➖ Выберите маппинг для удаления:", reply_markup=InlineKeyboardMarkup(buttons))
    return REMOVE_MAP_SELECT


async def cb_remove_map(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back":
        await query.edit_message_text("🛠 Панель управления:", reply_markup=_main_kb())
        return MAIN_MENU

    if query.data.startswith("delmap_"):
        project_id = query.data[7:]
        mappings = await db.get_all_mappings()
        proj = next((m for m in mappings if m["project_id"] == project_id), None)
        name = proj["project_name"] if proj else project_id
        await db.remove_mapping(project_id)
        await query.edit_message_text(
            f"✅ Маппинг удалён: <b>{name}</b>",
            parse_mode="HTML",
            reply_markup=_main_kb()
        )
        return MAIN_MENU

    return REMOVE_MAP_SELECT


# ── Admins menu ──────────────────────────────────────────────────────────────

async def _show_admins_menu(query) -> int:
    from config import ADMIN_USER_IDS
    admins_db = await db.get_admins()
    lines = []
    for uid in ADMIN_USER_IDS:
        lines.append(f"👑 <code>{uid}</code> (главный, из .env)")
    for a in admins_db:
        uname = f"@{a['username']}" if a["username"] else str(a["user_id"])
        lines.append(f"👤 {uname} <code>{a['user_id']}</code>")

    buttons = []
    for a in admins_db:
        uname = a["username"] or str(a["user_id"])
        buttons.append([InlineKeyboardButton(f"❌ {uname}", callback_data=f"deladmin_{a['user_id']}")])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back")])

    text = "👥 Администраторы:\n\n" + "\n".join(lines) if lines else "👥 Администраторов нет."
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(buttons))
    return ADMINS_MENU


async def cb_admins_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back":
        await query.edit_message_text("🛠 Панель управления:", reply_markup=_main_kb())
        return MAIN_MENU

    if query.data.startswith("deladmin_"):
        user_id = int(query.data[9:])
        from config import ADMIN_USER_IDS
        if user_id in ADMIN_USER_IDS:
            await query.answer("Нельзя удалить главного админа.", show_alert=True)
            return ADMINS_MENU
        await db.remove_admin(user_id)
        await query.edit_message_text(f"✅ Администратор {user_id} удалён.", reply_markup=_main_kb())
        return MAIN_MENU

    return ADMINS_MENU


# ── /add_admin ───────────────────────────────────────────────────────────────

async def cmd_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await _require_admin(update):
        return ConversationHandler.END
    await update.message.reply_text(
        "👤 Введите Telegram user_id нового администратора\n"
        "или перешлите любое его сообщение:"
    )
    return ADD_ADMIN_WAIT


async def cb_add_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    # Accept forwarded message or plain user_id text
    if update.message.forward_origin:
        origin = update.message.forward_origin
        # PTB v21: forward_origin is ForwardOriginUser, ForwardOriginChat, etc.
        user = getattr(origin, "sender_user", None)
        if user:
            new_id = user.id
            username = user.username
        else:
            await update.message.reply_text("Не удалось получить user_id из пересланного сообщения. Введите вручную:")
            return ADD_ADMIN_WAIT
    else:
        text = update.message.text.strip()
        if not text.isdigit():
            await update.message.reply_text("❌ Введите числовой user_id или перешлите сообщение:")
            return ADD_ADMIN_WAIT
        new_id = int(text)
        username = None

    from config import ADMIN_USER_IDS
    if new_id in ADMIN_USER_IDS or await db.is_admin(new_id):
        await update.message.reply_text("Этот пользователь уже является администратором.")
        return ConversationHandler.END

    await db.add_admin(new_id, username, added_by=update.effective_user.id)
    uname_str = f"@{username}" if username else str(new_id)
    await update.message.reply_text(
        f"✅ Администратор добавлен: {uname_str} (<code>{new_id}</code>)",
        parse_mode="HTML"
    )
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


# ── Build Application ────────────────────────────────────────────────────────

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Exception in handler:", exc_info=context.error)


async def _debug_all_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catch-all: logs every callback query that reaches top-level handlers."""
    q = update.callback_query
    logger.warning(
        "UNHANDLED callback_query: data=%s user=%s chat=%s",
        q.data, update.effective_user.id, update.effective_chat.id
    )
    await q.answer("⚠️ Команда не распознана")


def build_application() -> Application:
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_error_handler(error_handler)

    admin_conv = ConversationHandler(
        entry_points=[CommandHandler("admin", cmd_admin)],
        states={
            MAIN_MENU: [CallbackQueryHandler(cb_main_menu)],
            ADD_MAP_PROJECT: [CallbackQueryHandler(cb_add_map_project)],
            ADD_MAP_CHAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, cb_add_map_chat)],
            REMOVE_MAP_SELECT: [CallbackQueryHandler(cb_remove_map)],
            ADMINS_MENU: [CallbackQueryHandler(cb_admins_menu)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
        per_message=False,
    )

    add_admin_conv = ConversationHandler(
        entry_points=[CommandHandler("add_admin", cmd_add_admin)],
        states={
            ADD_ADMIN_WAIT: [
                MessageHandler(filters.FORWARDED, cb_add_admin_input),
                MessageHandler(filters.TEXT & ~filters.COMMAND, cb_add_admin_input),
            ],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
        per_message=False,
    )

    app.add_handler(admin_conv)
    app.add_handler(add_admin_conv)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.Command("start"), cb_group_message))
    # Catch-all: если callback дошёл сюда — ConversationHandler его не поймал
    app.add_handler(CallbackQueryHandler(_debug_all_callbacks))

    return app


async def cb_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Когда бот получает сообщение в группе — сообщает всем админам chat_id."""
    chat = update.effective_chat
    chat_id = chat.id
    chat_title = chat.title or "—"

    from config import ADMIN_USER_IDS
    admins_db = await db.get_admins()
    all_admin_ids = list(ADMIN_USER_IDS) + [a["user_id"] for a in admins_db]

    text = (
        f"📌 Бот добавлен в чат:\n"
        f"<b>{chat_title}</b>\n"
        f"chat_id: <code>{chat_id}</code>\n\n"
        f"Используй этот chat_id при добавлении маппинга через /admin"
    )
    for admin_id in set(all_admin_ids):
        try:
            await context.bot.send_message(chat_id=admin_id, text=text, parse_mode="HTML")
        except Exception:
            pass
