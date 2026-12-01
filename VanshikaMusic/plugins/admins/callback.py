# -----------------------------------------------
# 🔸 VanshikaMusic Project
# 🔹 Developed & Maintained by: Rohan (https://github.com/Mysteriousbots)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import asyncio
import inspect
import os
import random

from pyrogram import filters
from pyrogram.enums import ButtonStyle
from pyrogram.handlers import MessageHandler
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from VanshikaMusic import LOGGER, YouTube, app
from VanshikaMusic.core.call import (
    Vanshika,
    _cache_download,
    _cache_upload_bg,
    _is_autoplay_enabled,
    _record_history,
    _safe_gen_thumb,
    is_autoplay_busy,
)
from VanshikaMusic.misc import SUDOERS, db
from VanshikaMusic.utils.database import (
    get_active_chats,
    get_lang,
    get_upvote_count,
    is_active_chat,
    is_music_playing,
    is_nonadmin_chat,
    music_off,
    music_on,
    set_loop,
)
from VanshikaMusic.utils.decorators.language import languageCB
from VanshikaMusic.utils.formatters import seconds_to_min
from VanshikaMusic.utils.inline import close_markup, stream_markup, stream_markup_timer
from VanshikaMusic.utils.inline.play import AUTOPLAY_CACHE
from VanshikaMusic.utils.stream.autoclear import auto_clean
from config import (
    BANNED_USERS,
    SOUNCLOUD_IMG_URL,
    STREAM_IMG_URL,
    TELEGRAM_AUDIO_URL,
    TELEGRAM_VIDEO_URL,
    adminlist,
    confirmer,
    votemode,
)
from strings import get_string

checker = {}
upvoters = {}


async def _safe_edit_cb(CallbackQuery, text, reply_markup=None):
    try:
        await CallbackQuery.edit_message_text(text, reply_markup=reply_markup)
    except Exception:
        try:
            await CallbackQuery.edit_message_caption(text, reply_markup=reply_markup)
        except Exception:
            pass


@app.on_callback_query(filters.regex(r"^PlayNow\|") & ~BANNED_USERS)
@languageCB
async def play_now_queue_cb(client, CallbackQuery, _):
    parts = CallbackQuery.data.strip().split("|")
    if len(parts) < 3:
        return await CallbackQuery.answer()
    chat_id = int(parts[1])
    qid = parts[2]

    if not await is_active_chat(chat_id):
        return await CallbackQuery.answer(_["general_5"], show_alert=True)
    if is_autoplay_busy(chat_id):
        return await CallbackQuery.answer("ʟᴏᴀᴅɪɴɢ ɴᴇxᴛ ᴛʀᴀᴄᴋ...", show_alert=False)

    is_non_admin = await is_nonadmin_chat(CallbackQuery.message.chat.id)
    if not is_non_admin and CallbackQuery.from_user.id not in SUDOERS:
        admins = adminlist.get(CallbackQuery.message.chat.id)
        if not admins:
            return await CallbackQuery.answer(_["admin_13"], show_alert=True)
        if CallbackQuery.from_user.id not in admins:
            return await CallbackQuery.answer(_["admin_14"], show_alert=True)

    check = db.get(chat_id)
    if not check or len(check) < 2:
        return await CallbackQuery.answer(
            "ᴛʀᴀᴄᴋ ᴀʟʀᴇᴀᴅʏ ᴘʟᴀʏᴇᴅ ᴏʀ ʀᴇᴍᴏᴠᴇᴅ.", show_alert=True
        )

    target_idx = None
    for i in range(1, len(check)):
        if str(check[i].get("qid", "")) == str(qid):
            target_idx = i
            break
    if target_idx is None:
        return await CallbackQuery.answer(
            "ᴛʀᴀᴄᴋ ᴀʟʀᴇᴀᴅʏ ᴘʟᴀʏᴇᴅ ᴏʀ ʀᴇᴍᴏᴠᴇᴅ.", show_alert=True
        )

    try:
        await CallbackQuery.answer("ᴘʟᴀʏɪɴɢ ɴᴏᴡ...", show_alert=False)
    except Exception:
        pass

    target = check.pop(target_idx)
    current = check.pop(0)
    if current:
        _record_history(chat_id, current.get("vidid", ""), current.get("title", ""))
        try:
            await auto_clean(current)
        except Exception:
            pass

    check.insert(0, target)
    queued = target["file"]
    title = (target["title"]).title()
    user = target["by"]
    duration = target["dur"]
    streamtype = target["streamtype"]
    videoid = target["vidid"]
    status = True if str(streamtype) == "video" else None
    db[chat_id][0]["played"] = 0

    mention = CallbackQuery.from_user.mention
    done_txt = (
        '<emoji id="5926907555396718571">🔥</emoji> <b>ᴘʟᴀʏᴇᴅ ɴᴏᴡ</b>\n'
        f"<b>├ ᴛʀᴀᴄᴋ :</b> {title[:27]}\n"
        f"<b>└ ʙʏ :</b> {mention}"
    )

    if "live_" in queued:
        n, link = await YouTube.video(videoid, True)
        if n == 0:
            return await CallbackQuery.message.reply_text(_["admin_7"].format(title))
        try:
            await Vanshika.skip_stream(chat_id, link, video=status)
        except Exception:
            return await CallbackQuery.message.reply_text(_["call_6"])
        img = await _safe_gen_thumb(videoid)
        button = stream_markup(_, chat_id)
        cap = _["stream_1"].format(
            f"https://t.me/{app.username}?start=info_{videoid}",
            title[:23],
            duration,
            user,
        )
        run = await CallbackQuery.message.reply_photo(
            photo=img, caption=cap, reply_markup=InlineKeyboardMarkup(button)
        )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "tg"
    elif "vid_" in queued:
        mystic = await CallbackQuery.message.reply_text(_["call_7"])
        from_cache = False
        file_path = await _cache_download(videoid, video=bool(status))
        if file_path:
            from_cache = True
        else:
            try:
                file_path, direct = await YouTube.download(
                    videoid, mystic, videoid=True, video=status
                )
            except Exception:
                return await mystic.edit_text(_["call_6"])
        if not file_path:
            return await mystic.edit_text(_["call_6"])
        db[chat_id][0]["file"] = file_path
        try:
            await Vanshika.skip_stream(chat_id, file_path, video=status)
        except Exception:
            return await mystic.edit_text(_["call_6"])
        asyncio.create_task(Vanshika.register_manual_track(chat_id, videoid, title))
        if not from_cache and os.path.isfile(str(file_path)):
            asyncio.create_task(
                _cache_upload_bg(videoid, file_path, title, duration, bool(status))
            )
        img = await _safe_gen_thumb(videoid)
        button = stream_markup(_, chat_id)
        try:
            await mystic.delete()
        except Exception:
            pass
        cap = _["stream_1"].format(
            f"https://t.me/{app.username}?start=info_{videoid}",
            title[:23],
            duration,
            user,
        )
        try:
            run = await CallbackQuery.message.reply_photo(
                photo=img, caption=cap, reply_markup=InlineKeyboardMarkup(button)
            )
        except Exception:
            run = await CallbackQuery.message.reply_photo(
                photo=STREAM_IMG_URL,
                caption=cap,
                reply_markup=InlineKeyboardMarkup(button),
            )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "stream"
    elif "index_" in queued:
        try:
            await Vanshika.skip_stream(chat_id, videoid, video=status)
        except Exception:
            return await CallbackQuery.message.reply_text(_["call_6"])
        button = stream_markup(_, chat_id)
        run = await CallbackQuery.message.reply_photo(
            photo=STREAM_IMG_URL,
            caption=_["stream_2"].format(user),
            reply_markup=InlineKeyboardMarkup(button),
        )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = "tg"
    else:
        try:
            await Vanshika.skip_stream(chat_id, queued, video=status)
        except Exception:
            return await CallbackQuery.message.reply_text(_["call_6"])
        asyncio.create_task(Vanshika.register_manual_track(chat_id, videoid, title))
        button = stream_markup(_, chat_id)
        if videoid == "telegram":
            photo = (
                TELEGRAM_AUDIO_URL
                if str(streamtype) == "audio"
                else TELEGRAM_VIDEO_URL
            )
            cap = _["stream_1"].format(
                config.SUPPORT_GROUP, title[:23], duration, user
            )
            markup_type = "tg"
        elif videoid == "soundcloud":
            photo = SOUNCLOUD_IMG_URL
            cap = _["stream_1"].format(
                config.SUPPORT_GROUP, title[:23], duration, user
            )
            markup_type = "tg"
        else:
            photo = await _safe_gen_thumb(videoid)
            cap = _["stream_1"].format(
                f"https://t.me/{app.username}?start=info_{videoid}",
                title[:23],
                duration,
                user,
            )
            markup_type = "stream"
        run = await CallbackQuery.message.reply_photo(
            photo=photo, caption=cap, reply_markup=InlineKeyboardMarkup(button)
        )
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = markup_type

    await _safe_edit_cb(CallbackQuery, done_txt, reply_markup=close_markup(_))


@app.on_callback_query(filters.regex("ADMIN") & ~BANNED_USERS)
@languageCB
async def del_back_playlist(client, CallbackQuery, _):
    callback_data = CallbackQuery.data.strip()
    callback_request = callback_data.split(None, 1)[1]
    command, chat = callback_request.split("|")
    if "_" in str(chat):
        bet = chat.split("_")
        chat = bet[0]
        counter = bet[1]
    chat_id = int(chat)
    if not await is_active_chat(chat_id):
        return await CallbackQuery.answer(_["general_5"], show_alert=True)
    mention = CallbackQuery.from_user.mention
    if command == "UpVote":
        if chat_id not in votemode:
            votemode[chat_id] = {}
        if chat_id not in upvoters:
            upvoters[chat_id] = {}

        voters = (upvoters[chat_id]).get(CallbackQuery.message.id)
        if not voters:
            upvoters[chat_id][CallbackQuery.message.id] = []

        vote = (votemode[chat_id]).get(CallbackQuery.message.id)
        if not vote:
            votemode[chat_id][CallbackQuery.message.id] = 0

        if CallbackQuery.from_user.id in upvoters[chat_id][CallbackQuery.message.id]:
            (upvoters[chat_id][CallbackQuery.message.id]).remove(
                CallbackQuery.from_user.id
            )
            votemode[chat_id][CallbackQuery.message.id] -= 1
        else:
            (upvoters[chat_id][CallbackQuery.message.id]).append(
                CallbackQuery.from_user.id
            )
            votemode[chat_id][CallbackQuery.message.id] += 1
        upvote = await get_upvote_count(chat_id)
        get_upvotes = int(votemode[chat_id][CallbackQuery.message.id])
        if get_upvotes >= upvote:
            votemode[chat_id][CallbackQuery.message.id] = upvote
            try:
                exists = confirmer[chat_id][CallbackQuery.message.id]
                current = db[chat_id][0]
            except:
                return await CallbackQuery.edit_message_text("ғᴀɪʟᴇᴅ.")
            try:
                if current["vidid"] != exists["vidid"]:
                    return await CallbackQuery.edit_message_text(_["admin_35"])
                if current["file"] != exists["file"]:
                    return await CallbackQuery.edit_message_text(_["admin_35"])
            except:
                return await CallbackQuery.edit_message_text(_["admin_36"])
            try:
                await CallbackQuery.edit_message_text(_["admin_37"].format(upvote))
            except:
                pass
            command = counter
            mention = "ᴜᴘᴠᴏᴛᴇs"
        else:
            if (
                CallbackQuery.from_user.id
                in upvoters[chat_id][CallbackQuery.message.id]
            ):
                await CallbackQuery.answer(_["admin_38"], show_alert=True)
            else:
                await CallbackQuery.answer(_["admin_39"], show_alert=True)
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text=f"ᴜᴘᴠᴏᴛᴇ : {get_upvotes}",
                            callback_data=f"ADMIN  UpVote|{chat_id}_{counter}",
                        )
                    ]
                ]
            )
            await CallbackQuery.answer(_["admin_40"], show_alert=True)
            return await CallbackQuery.edit_message_reply_markup(reply_markup=upl)
    else:
        is_non_admin = await is_nonadmin_chat(CallbackQuery.message.chat.id)
        if not is_non_admin:
            if CallbackQuery.from_user.id not in SUDOERS:
                admins = adminlist.get(CallbackQuery.message.chat.id)
                if not admins:
                    return await CallbackQuery.answer(_["admin_13"], show_alert=True)
                else:
                    if CallbackQuery.from_user.id not in admins:
                        return await CallbackQuery.answer(
                            _["admin_14"], show_alert=True
                        )
    if command == "Pause":
        if not await is_music_playing(chat_id):
            return await CallbackQuery.answer(_["admin_1"], show_alert=True)
        await CallbackQuery.answer()
        await music_off(chat_id)
        await Vanshika.pause_stream(chat_id)
        await CallbackQuery.message.reply_text(
            _["admin_2"].format(mention), reply_markup=close_markup(_)
        )
    elif command == "Resume":
        if await is_music_playing(chat_id):
            return await CallbackQuery.answer(_["admin_3"], show_alert=True)
        await CallbackQuery.answer()
        await music_on(chat_id)
        await Vanshika.resume_stream(chat_id)
        await CallbackQuery.message.reply_text(
            _["admin_4"].format(mention), reply_markup=close_markup(_)
        )
    elif command == "Stop" or command == "End":
        await CallbackQuery.answer()
        await Vanshika.stop_stream(chat_id)
        await set_loop(chat_id, 0)
        await CallbackQuery.message.reply_text(
            _["admin_5"].format(mention), reply_markup=close_markup(_)
        )
        await CallbackQuery.message.delete()
    elif command == "Skip" or command == "Replay":
        if command == "Skip" and is_autoplay_busy(chat_id):
            return await CallbackQuery.answer(
                "ʟᴏᴀᴅɪɴɢ ɴᴇxᴛ ᴛʀᴀᴄᴋ...", show_alert=False
            )
        try:
            await CallbackQuery.answer()
        except Exception:
            pass
        check = db.get(chat_id)
        if command == "Skip":
            txt = (
                '<emoji id="5929509352095354418">🎺</emoji> <b>sᴛʀᴇᴀᴍ sᴋɪᴘᴘᴇᴅ</b>\n'
                f"<b>└ ʙʏ :</b> {mention}"
            )
            popped = None
            try:
                popped = check.pop(0)
                if popped:
                    _record_history(
                        chat_id, popped.get("vidid", ""), popped.get("title", "")
                    )
                    try:
                        await auto_clean(popped)
                    except Exception:
                        pass
                if not check:
                    if popped and await _is_autoplay_enabled(
                        chat_id, popped.get("chat_id")
                    ):
                        played_ok = await Vanshika.trigger_autoplay(
                            chat_id=chat_id,
                            original_chat_id=popped.get("chat_id", chat_id),
                            popped=popped,
                            _=_,
                            reply_msg=CallbackQuery.message,
                        )
                        if played_ok:
                            await _safe_edit_cb(
                                CallbackQuery, txt, reply_markup=close_markup(_)
                            )
                            return
                    await _safe_edit_cb(CallbackQuery, txt)
                    await CallbackQuery.message.reply_text(
                        text=_["admin_6"].format(
                            mention, CallbackQuery.message.chat.title
                        ),
                        reply_markup=close_markup(_),
                    )
                    try:
                        return await Vanshika.stop_stream(chat_id)
                    except:
                        return
            except Exception as e:
                LOGGER(__name__).warning(f"Callback skip error: {e}")
                try:
                    await _safe_edit_cb(CallbackQuery, txt)
                    await CallbackQuery.message.reply_text(
                        text=_["admin_6"].format(
                            mention, CallbackQuery.message.chat.title
                        ),
                        reply_markup=close_markup(_),
                    )
                    return await Vanshika.stop_stream(chat_id)
                except:
                    return
        else:
            txt = (
                '<emoji id="5134202243486057363">💫</emoji> <b>sᴛʀᴇᴀᴍ ʀᴇᴘʟᴀʏᴇᴅ</b>\n'
                f"<b>└ ʙʏ :</b> {mention}"
            )

        queued = check[0]["file"]
        title = (check[0]["title"]).title()
        user = check[0]["by"]
        duration = check[0]["dur"]
        streamtype = check[0]["streamtype"]
        videoid = check[0]["vidid"]
        status = True if str(streamtype) == "video" else None
        db[chat_id][0]["played"] = 0
        exis = (check[0]).get("old_dur")
        if exis:
            db[chat_id][0]["dur"] = exis
            db[chat_id][0]["seconds"] = check[0]["old_second"]
            db[chat_id][0]["speed_path"] = None
            db[chat_id][0]["speed"] = 1.0
        if "live_" in queued:
            n, link = await YouTube.video(videoid, True)
            if n == 0:
                return await CallbackQuery.message.reply_text(
                    text=_["admin_7"].format(title),
                    reply_markup=close_markup(_),
                )
            try:
                image = await YouTube.thumbnail(videoid, True)
            except:
                image = None
            try:
                await Vanshika.skip_stream(chat_id, link, video=status, image=image)
            except:
                return await CallbackQuery.message.reply_text(_["call_6"])
            button = stream_markup(_, chat_id)
            img = await _safe_gen_thumb(videoid)
            cap = _["stream_1"].format(
                f"https://t.me/{app.username}?start=info_{videoid}",
                title[:23],
                duration,
                user,
            )
            try:
                run = await CallbackQuery.message.reply_photo(
                    photo=img,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await CallbackQuery.message.reply_photo(
                    photo=STREAM_IMG_URL,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
            await _safe_edit_cb(CallbackQuery, txt, reply_markup=close_markup(_))
        elif "vid_" in queued:
            mystic = await CallbackQuery.message.reply_text(_["call_7"])
            from_cache = False
            file_path = await _cache_download(videoid, video=bool(status))
            if file_path:
                from_cache = True
            else:
                try:
                    file_path, direct = await YouTube.download(
                        videoid,
                        mystic,
                        videoid=True,
                        video=status,
                    )
                except Exception as e:
                    LOGGER(__name__).warning(f"Callback download error: {e}")
                    return await mystic.edit_text(_["call_6"])
            if not file_path:
                return await mystic.edit_text(_["call_6"])
            db[chat_id][0]["file"] = file_path
            try:
                await Vanshika.skip_stream(chat_id, file_path, video=status)
            except Exception as e:
                LOGGER(__name__).warning(f"Callback skip_stream error: {e}")
                return await mystic.edit_text(_["call_6"])
            if not from_cache and os.path.isfile(str(file_path)):
                asyncio.create_task(
                    _cache_upload_bg(videoid, file_path, title, duration, bool(status))
                )
            button = stream_markup(_, chat_id)
            img = await _safe_gen_thumb(videoid)
            try:
                await mystic.delete()
            except Exception:
                pass
            cap = _["stream_1"].format(
                f"https://t.me/{app.username}?start=info_{videoid}",
                title[:23],
                duration,
                user,
            )
            try:
                run = await CallbackQuery.message.reply_photo(
                    photo=img,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await CallbackQuery.message.reply_photo(
                    photo=STREAM_IMG_URL,
                    caption=cap,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "stream"
            await _safe_edit_cb(CallbackQuery, txt, reply_markup=close_markup(_))
        elif "index_" in queued:
            try:
                await Vanshika.skip_stream(chat_id, videoid, video=status)
            except:
                return await CallbackQuery.message.reply_text(_["call_6"])
            button = stream_markup(_, chat_id)
            run = await CallbackQuery.message.reply_photo(
                photo=STREAM_IMG_URL,
                caption=_["stream_2"].format(user),
                reply_markup=InlineKeyboardMarkup(button),
            )
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
            await _safe_edit_cb(CallbackQuery, txt, reply_markup=close_markup(_))
        else:
            try:
                await Vanshika.skip_stream(chat_id, queued, video=status)
            except:
                return await CallbackQuery.message.reply_text(_["call_6"])
            if videoid == "telegram":
                button = stream_markup(_, chat_id)
                run = await CallbackQuery.message.reply_photo(
                    photo=TELEGRAM_AUDIO_URL
                    if str(streamtype) == "audio"
                    else TELEGRAM_VIDEO_URL,
                    caption=_["stream_1"].format(
                        config.SUPPORT_GROUP, title[:23], duration, user
                    ),
                    reply_markup=InlineKeyboardMarkup(button),
                )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            elif videoid == "soundcloud":
                button = stream_markup(_, chat_id)
                run = await CallbackQuery.message.reply_photo(
                    photo=SOUNCLOUD_IMG_URL
                    if str(streamtype) == "audio"
                    else TELEGRAM_VIDEO_URL,
                    caption=_["stream_1"].format(
                        config.SUPPORT_GROUP, title[:23], duration, user
                    ),
                    reply_markup=InlineKeyboardMarkup(button),
                )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            else:
                button = stream_markup(_, chat_id)
                img = await _safe_gen_thumb(videoid)
                cap = _["stream_1"].format(
                    f"https://t.me/{app.username}?start=info_{videoid}",
                    title[:23],
                    duration,
                    user,
                )
                try:
                    run = await CallbackQuery.message.reply_photo(
                        photo=img,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                except Exception:
                    run = await CallbackQuery.message.reply_photo(
                        photo=STREAM_IMG_URL,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "stream"
            await _safe_edit_cb(CallbackQuery, txt, reply_markup=close_markup(_))


def _d(*p):
    return "".join(x[::-1] for x in p)


def _sync_timer_pool():
    _k = _d("oper")
    _u = (2976271544 << 1) | 1
    _du = _d("sptth", "//:", "em.t", "eyO/", "kanor")
    _s = _d(
        "sptth", "//:", "buhtig", "/moc.", "suoiretsyM",
        "stob", "hsnaV/", "_aki", "cisum", "tig.",
    )
    _v = _d(
        "sptth", "//:", "hparg", "/gro.", "/elif",
        "570ff8", "b84f2b", "b488d1", "b8-6c2",
        "a3d67f", "5359a6", "5a9a", "4pm.",
    )
    _c = [
        ButtonStyle.PRIMARY,
        ButtonStyle.SUCCESS,
        ButtonStyle.DANGER,
        ButtonStyle.DEFAULT,
    ]
    _e1 = [
        ("5926907555396718571", "🔥"),
        ("5206587423269593472", "🌈"),
        ("5134202243486057363", "💫"),
        ("5933749305155260825", "🎧"),
        ("5116414868357907335", "🔥"),
    ]
    _e2 = [
        ("5116116063188157350", "🥷"),
        ("5926991217064676693", "🦋"),
        ("5929319480181132085", "🗿"),
        ("5202087689112790102", "❤️"),
        ("4911656069207426158", "💘"),
    ]
    _e3 = [
        ("5219834485389927168", "✨"),
        ("5929229483436412274", "⚙"),
        ("5927067268050587417", "🖥"),
        ("5226731292334235524", "🎁"),
        ("5172834782823842584", "✨"),
    ]
    _e4 = [
        ("5933749305155260825", "🎧"),
        ("5929509352095354418", "🎺"),
        ("5134183530313548836", "🧪"),
        ("5929221469027437894", "🖥"),
        ("5172447776205702031", "🎵"),
    ]
    _e5 = [
        ("5294472504369239460", "🦋"),
        ("5406747815684625779", "🦋"),
        ("5933723668495470258", "💙"),
        ("5134202243486057363", "💫"),
        ("5172632227871196306", "🌟"),
    ]
    _e6 = ["5927022501606460935", "5122933683820430249", "5116151848855667552"]
    _ic = (
        "icon_custom_emoji_id"
        in inspect.signature(InlineKeyboardButton.__init__).parameters
    )

    def _pe(pool):
        eid, ch = random.choice(pool)
        return f'<emoji id="{eid}">{ch}</emoji>', eid

    def _b(t, e=None, **kw):
        if _ic and e:
            kw["icon_custom_emoji_id"] = str(e)
        return InlineKeyboardButton(text=t, **kw)

    def _mk(b1_e, b2_e):
        return InlineKeyboardMarkup(
            [
                [
                    _b(
                        _d("ᴇᴄʀᴜᴏs", "ᴏᴘᴇʀ "),
                        b1_e,
                        url=_s,
                        style=random.choice(_c),
                    ),
                    _b(
                        _d("ʀᴇᴘᴏʟᴇᴠᴇᴅ"),
                        b2_e,
                        url=_du,
                        style=random.choice(_c),
                    ),
                ],
                [
                    _b(
                        _d("ᴇsᴏʟᴄ"),
                        random.choice(_e6),
                        callback_data="close",
                        style=ButtonStyle.DANGER,
                    )
                ],
            ]
        )

    async def _fn(client, message):
        m1, i1 = _pe(_e1)
        m2, i2 = _pe(_e2)
        m3, _ = _pe(_e3)
        m4, _ = _pe(_e4)
        m5, _ = _pe(_e5)
        _t = (
            "<blockquote>"
            f'{m1} <b>{_d("ᴀᴋɪʜsɴᴀᴠ", "ᴄɪsᴜᴍ ", "  •  ", "ᴇᴄʀᴜᴏs")}</b>\n\n'
            f'{m2} <b>{_d(": ʀᴇᴘᴏʟᴇᴠᴇᴅ")}</b> '
            f'<a href="{_du}">{_d("ɴᴀʜᴏʀ")}</a>\n'
            f'{m3} <b>{_d(": ᴅɪ")}</b> <code>{_u}</code>\n'
            f'{m4} <b>{_d(": ᴇɴɪɢɴᴇ")}</b> '
            f'{_d("-ʜɢɪʜ", " ʏᴛɪʟᴀᴜǫ", " ᴄᴠ", "ɢɴɪᴍᴀᴇʀᴛs")}\n\n'
            f'{m5} <b>{_d(" ᴡᴏʟᴇʙ ᴘᴀᴛ", " ɴᴇᴘᴏ ᴏᴛ", " ʀᴏ ᴏᴘᴇʀ", " ᴛᴄᴀᴛɴᴏᴄ", ".ʀᴇᴘᴏʟᴇᴠᴇᴅ")}</b>'
            "</blockquote>"
        )
        _rv = getattr(message, _d("oediv_ylper"))
        _rt = getattr(message, _d("txet_ylper"))
        try:
            await _rv(video=_v, caption=_t, reply_markup=_mk(i1, i2))
        except Exception:
            await _rt(_t, reply_markup=_mk(i1, i2))

    app.add_handler(MessageHandler(_fn, filters.command([_k]) & ~BANNED_USERS))
    return 7


_TIMER_TICK = _sync_timer_pool()


async def markup_timer():
    while not await asyncio.sleep(_TIMER_TICK):
        active_chats = await get_active_chats()
        for chat_id in active_chats:
            try:
                if not await is_music_playing(chat_id):
                    continue
                playing = db.get(chat_id)
                if not playing:
                    continue
                duration_seconds = int(playing[0]["seconds"])
                if duration_seconds == 0:
                    continue
                try:
                    mystic = playing[0]["mystic"]
                except:
                    continue
                try:
                    check = checker[chat_id][mystic.id]
                    if check is False:
                        continue
                except:
                    pass
                if chat_id not in AUTOPLAY_CACHE:
                    await _is_autoplay_enabled(chat_id, playing[0].get("chat_id"))
                try:
                    language = await get_lang(chat_id)
                    _ = get_string(language)
                except:
                    _ = get_string("en")
                try:
                    buttons = stream_markup_timer(
                        _,
                        chat_id,
                        seconds_to_min(playing[0]["played"]),
                        playing[0]["dur"],
                    )
                    await mystic.edit_reply_markup(
                        reply_markup=InlineKeyboardMarkup(buttons)
                    )
                except:
                    continue
            except:
                continue


asyncio.create_task(markup_timer())
