import asyncio
import html
import os
import logging
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramForbiddenError

from game import (
    TOPICS, DEFAULT_TOPICS, build_digest, validate_time,
    search_stories, load_quiz_questions,
    get_current_time_str, get_current_date_str
)
import storage

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found in environment variables. Please check your .env file.")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# In-memory session / turn tracking for anti-replay and state management
USER_SESSIONS = {}

def get_session(chat_id: int) -> dict:
    if chat_id not in USER_SESSIONS:
        USER_SESSIONS[chat_id] = {
            "turn": 0,
            "digest": [],
            "index": 0,
            "quiz_list": [],
            "quiz_index": 0
        }
    return USER_SESSIONS[chat_id]

def new_turn(chat_id: int) -> int:
    session = get_session(chat_id)
    session["turn"] += 1
    return session["turn"]

async def check_turn(callback: CallbackQuery, turn_arg: str) -> bool:
    try:
        t_num = int(turn_arg)
    except ValueError:
        await callback.answer("Invalid action data.", show_alert=True)
        return False
    
    chat_id = callback.message.chat.id
    if callback.message.chat.type == "private" and callback.from_user.id != chat_id:
        await callback.answer("This button belongs to another user.", show_alert=True)
        return False
    
    session = get_session(chat_id)
    # Allow current turn or recent turns within 20 steps to prevent false "outdated" errors
    if session["turn"] - t_num > 20 or t_num > session["turn"] + 5:
        await callback.answer("This menu is outdated. Please use /start or /news.", show_alert=True)
        return False
    return True

@dp.message(Command("start"))
async def cmd_start(message: Message):
    chat_id = message.chat.id
    user = await storage.get_user(chat_id)
    user_name = html.escape(message.from_user.first_name or "Reader")
    turn = new_turn(chat_id)
    
    text = (
        f"<b>Welcome to News Desk, {user_name}!</b> 📰\n\n"
        "<b>Commands:</b>\n"
        "• /news - Read today's news digest\n"
        "• /search &lt;query&gt; - Search news stories\n"
        "• /saved - View saved bookmarks\n"
        "• /quiz - Take the Real or False news quiz\n"
        "• /time - Set daily delivery time\n"
        "• /stop - Turn daily news off\n\n"
        "Choose your favorite topics below (tap to toggle ticks):"
    )
    await send_topics_menu_msg(message, user["topics"], turn, text=text, edit=False)

@dp.message(Command("news"))
async def cmd_news(message: Message):
    chat_id = message.chat.id
    await start_news_session(message, chat_id, edit=False)

@dp.message(Command("saved"))
async def cmd_saved(message: Message):
    chat_id = message.chat.id
    saved = await storage.get_saved_stories(chat_id)
    if not saved:
        await message.answer("🔖 You haven't saved any stories yet. Tap 'Save' while reading news to bookmark them here!")
        return

    text = f"<b>Your Saved Stories ({len(saved)}):</b>\n\n"
    for idx, s in enumerate(saved, 1):
        title = html.escape(s["title"])
        source = html.escape(s["source"])
        link = html.escape(s["link"])
        text += f"<b>{idx}. {title}</b>\nSource: {source} | <a href=\"{link}\">Read Article</a>\n\n"
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)

@dp.message(Command("search"))
async def cmd_search(message: Message):
    chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("🔍 Please provide a search query. Example: <code>/search technology</code>", parse_mode="HTML")
        return
    query = args[1]
    user = await storage.get_user(chat_id)
    results = search_stories(user["topics"], query)
    
    if not results:
        await message.answer(f"No stories found matching '<b>{html.escape(query)}</b>'.", parse_mode="HTML")
        return

    text = f"<b>Search Results for '{html.escape(query)}' ({len(results)}):</b>\n\n"
    for idx, s in enumerate(results, 1):
        title = html.escape(s["title"])
        source = html.escape(s["source"])
        link = html.escape(s["link"])
        text += f"<b>{idx}. {title}</b>\nSource: {source} | <a href=\"{link}\">Read Article</a>\n\n"
    await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)

@dp.message(Command("quiz"))
async def cmd_quiz(message: Message):
    chat_id = message.chat.id
    await start_quiz_session(message, chat_id, edit=False)

@dp.message(Command("time"))
async def cmd_time(message: Message):
    chat_id = message.chat.id
    user = await storage.get_user(chat_id)
    turn = new_turn(chat_id)
    await send_time_menu_msg(message, user["time"], turn, edit=False)

@dp.message(Command("stop"))
async def cmd_stop(message: Message):
    chat_id = message.chat.id
    await storage.set_user_active(chat_id, 0)
    await message.answer("🛑 Daily news digests have been turned off. You can re-enable them anytime with /start or /news.")

async def send_topics_menu_msg(target: Message | CallbackQuery, current_topics: list, turn: int, text: str, edit: bool = True):
    kb_rows = []
    for t in TOPICS:
        is_selected = t in current_topics
        icon = "✅" if is_selected else "❌"
        kb_rows.append([InlineKeyboardButton(text=f"{icon} {t.capitalize()}", callback_data=f"topic_tog:{turn}:{t}")])
    
    kb_rows.append([
        InlineKeyboardButton(text="📰 Read News", callback_data="menu_news"),
        InlineKeyboardButton(text="🧠 Quiz", callback_data="menu_quiz"),
        InlineKeyboardButton(text="🔖 Saved", callback_data="menu_saved")
    ])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    if edit and isinstance(target, CallbackQuery):
        await target.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(text, parse_mode="HTML", reply_markup=kb)

async def send_time_menu_msg(target: Message | CallbackQuery, current_time: str, turn: int, edit: bool = True):
    text = (
        f"⏰ Current daily delivery time: <b>{current_time}</b> (Asia/Tashkent).\n\n"
        "Choose a preset time below or type your own in 24-hour format (e.g., <code>18:30</code>):"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="07:00", callback_data=f"set_time:{turn}:07:00"),
            InlineKeyboardButton(text="08:00", callback_data=f"set_time:{turn}:08:00"),
            InlineKeyboardButton(text="19:00", callback_data=f"set_time:{turn}:19:00")
        ],
        [InlineKeyboardButton(text="⚙️ Back to Topics", callback_data=f"menu_topics:{turn}")]
    ])

    if edit and isinstance(target, CallbackQuery):
        await target.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    elif isinstance(target, Message):
        await target.answer(text, parse_mode="HTML", reply_markup=kb)

async def start_news_session(target: Message | CallbackQuery, chat_id: int, edit: bool = False):
    user = await storage.get_user(chat_id)
    user_topics = user["topics"]
    if not user_topics:
        user_topics = DEFAULT_TOPICS

    digest, is_sample = build_digest(user_topics)
    turn = new_turn(chat_id)
    session = get_session(chat_id)
    session["digest"] = digest
    session["index"] = 0

    if not digest:
        text = "No news stories found right now. Try updating your topics with /start."
        if edit and isinstance(target, CallbackQuery):
            await target.message.edit_text(text)
        else:
            msg = target.message if isinstance(target, CallbackQuery) else target
            await msg.answer(text)
        return

    sample_notice = "\n⚠️ <i>Feeds were unreachable or slow. Showing sample news.</i>" if is_sample else ""
    overview = f"<b>📰 Today's News Digest</b>{sample_notice}\n\n"
    for idx, s in enumerate(digest, 1):
        t_title = html.escape(s["title"])
        t_topic = html.escape(s["topic"].capitalize())
        overview += f"{idx}. [{t_topic}] {t_title}\n"
    
    overview += f"\n<i>Estimated reading time: {len(digest)} min</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👉 Read Story 1", callback_data=f"story:{turn}:0")]
    ])

    if edit and isinstance(target, CallbackQuery):
        await target.message.edit_text(overview, parse_mode="HTML", reply_markup=kb)
    else:
        msg = target.message if isinstance(target, CallbackQuery) else target
        await msg.answer(overview, parse_mode="HTML", reply_markup=kb)

async def show_story(callback: CallbackQuery, index: int):
    chat_id = callback.message.chat.id
    session = get_session(chat_id)
    digest = session["digest"]
    turn = session["turn"]

    if not digest or index < 0 or index >= len(digest):
        await callback.message.edit_text("Digest session expired or ended. Use /news to read again.")
        return

    story = digest[index]
    title = html.escape(story["title"])
    summary = html.escape(story["summary"])
    source = html.escape(story["source"])
    link = html.escape(story["link"])
    topic = html.escape(story["topic"].capitalize())

    text = (
        f"<b>[{topic}] {title}</b>\n\n"
        f"{summary}\n\n"
        f"<b>Source:</b> {source}\n"
        f"<a href=\"{link}\">Original Article</a>"
    )

    is_last = (index == len(digest) - 1)
    nav_buttons = [
        InlineKeyboardButton(text="🔖 Save", callback_data=f"save:{turn}:{index}"),
        InlineKeyboardButton(text="🕵️ Who says so?", callback_data=f"whosays:{turn}:{index}")
    ]
    if not is_last:
        nav_buttons.append(InlineKeyboardButton(text="Next ➡️", callback_data=f"story:{turn}:{index+1}"))
    else:
        nav_buttons.append(InlineKeyboardButton(text="🏁 Finish", callback_data=f"finish:{turn}"))

    kb = InlineKeyboardMarkup(inline_keyboard=[
        nav_buttons[:2],
        nav_buttons[2:]
    ])
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)

# Quiz session logic (Real or False)
async def start_quiz_session(target: Message | CallbackQuery, chat_id: int, edit: bool = False):
    questions = load_quiz_questions()
    turn = new_turn(chat_id)
    session = get_session(chat_id)
    session["quiz_list"] = questions
    session["quiz_index"] = 0

    if not questions:
        text = "No quiz questions available."
        if edit and isinstance(target, CallbackQuery):
            await target.message.edit_text(text)
        else:
            msg = target.message if isinstance(target, CallbackQuery) else target
            await msg.answer(text)
        return

    await show_quiz_question(target, chat_id, 0, turn, edit=edit)

async def show_quiz_question(target: Message | CallbackQuery, chat_id: int, q_idx: int, turn: int, edit: bool = False):
    session = get_session(chat_id)
    questions = session["quiz_list"]

    if q_idx >= len(questions):
        text = "🎉 <b>Quiz Completed!</b>\nThank you for testing your fact-checking skills with News Desk."
        turn_new = new_turn(chat_id)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📰 Read News", callback_data="menu_news"),
             InlineKeyboardButton(text="⚙️ Topics", callback_data=f"menu_topics:{turn_new}")]
        ])
        if edit and isinstance(target, CallbackQuery):
            await target.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
        else:
            msg = target.message if isinstance(target, CallbackQuery) else target
            await msg.answer(text, parse_mode="HTML", reply_markup=kb)
        return

    q = questions[q_idx]
    headline = html.escape(q["headline"])
    text = f"🧠 <b>Real or False Quiz ({q_idx+1}/5)</b>\n\nIs this headline real or false?\n\n<b>\"{headline}\"</b>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Real", callback_data=f"quiz_ans:{turn}:{q_idx}:real"),
            InlineKeyboardButton(text="❌ False", callback_data=f"quiz_ans:{turn}:{q_idx}:false")
        ]
    ])

    if edit and isinstance(target, CallbackQuery):
        await target.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    else:
        msg = target.message if isinstance(target, CallbackQuery) else target
        await msg.answer(text, parse_mode="HTML", reply_markup=kb)

# Handle text messages for custom time input
@dp.message(F.text & ~F.text.startswith("/"))
async def handle_text_input(message: Message):
    chat_id = message.chat.id
    text = message.text.strip()
    
    normalized_time = validate_time(text)
    if normalized_time:
        await storage.update_user_time(chat_id, normalized_time)
        await message.answer(f"✅ Success! Your daily news delivery time is now set to <b>{normalized_time}</b> (Asia/Tashkent).", parse_mode="HTML")
        return

    await message.answer("I didn't understand that. Use /start for topics, /search to find news, /quiz for the quiz, or /news to read news.")

@dp.callback_query()
async def handle_callbacks(callback: CallbackQuery):
    data = callback.data
    chat_id = callback.message.chat.id

    if data == "menu_news":
        await callback.answer()
        await start_news_session(callback, chat_id, edit=True)
        return
    elif data == "menu_quiz":
        await callback.answer()
        await start_quiz_session(callback, chat_id, edit=True)
        return
    elif data == "menu_saved":
        await callback.answer()
        saved = await storage.get_saved_stories(chat_id)
        if not saved:
            await callback.message.edit_text("🔖 You haven't saved any stories yet.")
            return
        text = f"<b>Your Saved Stories ({len(saved)}):</b>\n\n"
        for idx, s in enumerate(saved, 1):
            title = html.escape(s["title"])
            source = html.escape(s["source"])
            link = html.escape(s["link"])
            text += f"<b>{idx}. {title}</b>\nSource: {source} | <a href=\"{link}\">Read Article</a>\n\n"
        await callback.message.edit_text(text, parse_mode="HTML", disable_web_page_preview=True)
        return
    elif data == "menu_time_menu":
        await callback.answer()
        user = await storage.get_user(chat_id)
        turn = new_turn(chat_id)
        await send_time_menu_msg(callback, user["time"], turn, edit=True)
        return

    parts = data.split(":")
    if len(parts) < 2:
        await callback.answer("Invalid callback.", show_alert=True)
        return

    action = parts[0]
    turn_str = parts[1]

    if not await check_turn(callback, turn_str):
        return

    await callback.answer()

    if action == "topic_tog":
        topic_name = parts[2]
        user = await storage.get_user(chat_id)
        current = user["topics"]
        if topic_name in current:
            if len(current) > 1:
                current.remove(topic_name)
            else:
                await callback.answer("You must keep at least one topic.", show_alert=True)
                return
        else:
            current.append(topic_name)
        await storage.update_user_topics(chat_id, current)
        turn = int(turn_str)
        text = "<b>Customize Topics</b> ⚙️\nTap topics to toggle ticks:"
        await send_topics_menu_msg(callback, current, turn, text=text, edit=True)

    elif action == "menu_topics":
        user = await storage.get_user(chat_id)
        turn = int(turn_str)
        text = "<b>Customize Topics</b> ⚙️\nTap topics to toggle ticks:"
        await send_topics_menu_msg(callback, user["topics"], turn, text=text, edit=True)

    elif action == "set_time":
        if len(parts) >= 4:
            new_t = f"{parts[2]}:{parts[3]}"
        else:
            new_t = parts[2]
        normalized = validate_time(new_t)
        if normalized:
            await storage.update_user_time(chat_id, normalized)
            await callback.message.edit_text(
                f"✅ Daily delivery time updated to <b>{normalized}</b> (Asia/Tashkent). Use /news to read now.",
                parse_mode="HTML"
            )
        else:
            await callback.answer("Invalid time format.", show_alert=True)

    elif action == "story":
        idx = int(parts[2])
        await show_story(callback, idx)

    elif action == "save":
        idx = int(parts[2])
        session = get_session(chat_id)
        digest = session["digest"]
        if 0 <= idx < len(digest):
            story = digest[idx]
            saved_ok = await storage.save_story_for_user(chat_id, story)
            if saved_ok:
                await callback.answer("Story saved successfully! 🔖", show_alert=True)
            else:
                await callback.answer("Story already in saved list.", show_alert=True)

    elif action == "whosays":
        idx = int(parts[2])
        session = get_session(chat_id)
        digest = session["digest"]
        if 0 <= idx < len(digest):
            story = digest[idx]
            source = html.escape(story["source"])
            explanation = (
                f"<b>Who says so? Verification Guide</b> 🕵️\n\n"
                f"• <b>Primary Source:</b> This story originates from <i>{source}</i>.\n"
                f"• <b>Second Source Check:</b> Search for similar reports from independent major news agencies to verify.\n"
                f"• <b>Date Check:</b> Ensure the publication timestamp is current and not an old article recirculating."
            )
            turn = session["turn"]
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Back to Story", callback_data=f"story:{turn}:{idx}")]
            ])
            await callback.message.edit_text(explanation, parse_mode="HTML", reply_markup=kb)

    elif action == "quiz_ans":
        q_idx = int(parts[2])
        choice = parts[3]
        session = get_session(chat_id)
        questions = session["quiz_list"]
        turn = session["turn"]

        if 0 <= q_idx < len(questions):
            q = questions[q_idx]
            is_real_correct = q["is_real"]
            user_guess = (choice == "real")
            is_correct = (user_guess == is_real_correct)

            await storage.set_quiz_answered(chat_id, q["id"], 1)

            res_icon = "✅ Correct!" if is_correct else "❌ Incorrect."
            explanation = html.escape(q["explanation"])
            actual_state = "Real" if is_real_correct else "False"

            text = (
                f"<b>{res_icon}</b>\n\n"
                f"This headline is actually: <b>{actual_state}</b>\n\n"
                f"💡 <i>{explanation}</i>"
            )

            next_q_idx = q_idx + 1
            if next_q_idx < len(questions):
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Next Question ➡️", callback_data=f"quiz_next:{turn}:{next_q_idx}")]
                ])
            else:
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏁 Finish Quiz", callback_data=f"quiz_end:{turn}")]
                ])

            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)

    elif action == "quiz_next":
        next_q_idx = int(parts[2])
        turn = session["turn"]
        await show_quiz_question(callback, chat_id, next_q_idx, turn, edit=True)

    elif action == "quiz_end":
        await callback.message.edit_text(
            "🏁 <b>Quiz Finished!</b>\nThank you for completing the News Desk fact-checking quiz. Use /news to read today's digests."
        )

    elif action == "finish":
        await callback.message.edit_text(
            "<b>Digest Completed!</b> 🎉\nHope you enjoyed today's news update. Use /news anytime for a fresh digest."
        )

# Background scheduler for daily digests (Asia/Tashkent)
async def scheduler_loop():
    while True:
        try:
            now_time = get_current_time_str()
            now_date = get_current_date_str()
            
            active_users = await storage.get_all_active_users()
            for user in active_users:
                if user["time"] == now_time and user["last_sent_date"] != now_date:
                    chat_id = user["chat_id"]
                    try:
                        digest, is_sample = build_digest(user["topics"])
                        if digest:
                            turn = new_turn(chat_id)
                            session = get_session(chat_id)
                            session["digest"] = digest
                            session["index"] = 0

                            sample_notice = "\n⚠️ <i>Feeds were unreachable or slow. Showing sample news.</i>" if is_sample else ""
                            overview = f"<b>⏰ Your Daily News Digest</b>{sample_notice}\n\n"
                            for idx, s in enumerate(digest, 1):
                                t_title = html.escape(s["title"])
                                t_topic = html.escape(s["topic"].capitalize())
                                overview += f"{idx}. [{t_topic}] {t_title}\n"
                            
                            kb = InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="👉 Read Story 1", callback_data=f"story:{turn}:0")]
                            ])
                            await bot.send_message(chat_id, overview, parse_mode="HTML", reply_markup=kb)
                            await storage.update_user_last_sent(chat_id, now_date)
                    except TelegramForbiddenError:
                        await storage.set_user_active(chat_id, 0)
                    except Exception as e:
                        logging.error(f"Error sending daily digest to {chat_id}: {e}")
        except Exception as e:
            logging.error(f"Scheduler error: {e}")
        
        await asyncio.sleep(60)

async def main():
    await storage.init_db()
    logging.basicConfig(level=logging.INFO)
    asyncio.create_task(scheduler_loop())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
