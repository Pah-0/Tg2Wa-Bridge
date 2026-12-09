import asyncio
import io
from datetime import datetime as dt

from neonize.exc import DownloadError
from telethon.types import DocumentAttributeSticker, InputStickerSetEmpty

from bridge_bot.config import bot
from bridge_bot.utils.log_utils import logger
from bridge_bot.utils.lottie_utils import (
    cache_was,
    is_lottie_sticker,
    png_to_webp,
    was_to_tg_sticker,
)
from bridge_bot.utils.media_utils import get_video_thumbnail, webp_to_tg_video_sticker
from bridge_bot.utils.msg_store import (
    delete_message,
    edit_message,
    get_message,
    get_messages,
    save_message,
)
from bridge_bot.utils.msg_utils import (
    add_bridge_header_tg,
    get_wa_edit_data,
    replace_mentions_for_tg,
    replace_wa_mentions,
    whatsapp_md_to_telegram_md,
)
from bridge_bot.utils.ordering import hold_new_message_turn, hold_target_turn
from bridge_bot.utils.parse_md import parse as custom_parse
from bridge_bot.utils.tg_split import TG_CAPTION_MAX, TG_TEXT_MAX, split_tg_text
from bridge_bot.utils.tg_transfer import upload_file

# A reaction can arrive while its message is still being bridged.
REACTION_RETRIES = 3
REACTION_RETRY_DELAY = 5
retry_tasks = set()


async def send_parts(tg_chat_id, text, reply_to=None, file=None, **kwargs):
    """Sends bridge markdown to TG, split over as many messages as it needs.

    With file, the first part is its caption. Returns the sent messages.
    """
    parts = split_tg_text(text, TG_CAPTION_MAX if file is not None else TG_TEXT_MAX)
    first, entities = parts[0]
    if file is not None:
        rep = await bot.tg_client.send_file(
            tg_chat_id,
            file,
            caption=first,
            formatting_entities=entities,
            parse_mode=None,
            reply_to=reply_to,
            **kwargs,
        )
    else:
        rep = await bot.tg_client.send_message(
            tg_chat_id,
            first,
            formatting_entities=entities,
            parse_mode=None,
            reply_to=reply_to,
        )
    sent = [rep]
    for part, entities in parts[1:]:
        sent.append(
            await bot.tg_client.send_message(
                tg_chat_id, part, formatting_entities=entities, parse_mode=None
            )
        )
    return sent


async def save_parts(event, tg_chat_id, sent):
    """Saves every part of a bridged message under its WhatsApp id."""
    for rep in sent:
        await save_message(
            event.chat.id,
            tg_chat_id,
            event.from_user.jid,
            event._message,
            rep.id,
            event.id,
            timestamp=event.timestamp,
        )


async def text_to_tg(event, tg_chat_id, client):
    """Forwards text messages to TG"""
    try:
        chat_id = event.chat.id
        msg = None
        text = await replace_mentions_for_tg(bot.tg_client, event.text)
        text = await replace_wa_mentions(text, event)
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        sent = await send_parts(tg_chat_id, text, msg.tg_id if msg else None)
        return await save_parts(event, tg_chat_id, sent)
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def img_to_tg(event, tg_chat_id, client):
    """Forwards image messages to TG"""
    try:
        chat_id = event.chat.id
        msg = None
        image = await event.download()
        image = io.BytesIO(image)
        image.name = "image." + event.media.mimetype.split("/")[1]
        text = await replace_mentions_for_tg(bot.tg_client, event.caption)
        text = await replace_wa_mentions(text, event)
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        sent = await send_parts(tg_chat_id, text, msg.tg_id if msg else None, image)
        return await save_parts(event, tg_chat_id, sent)
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def vid_to_tg(event, tg_chat_id, client):
    """Forwards video messages to TG"""
    try:
        chat_id = event.chat.id
        msg = None
        video_ = await event.download()
        video = io.BytesIO(video_)
        video.name = (
            "video_"
            + dt.now().isoformat("_", "seconds")
            + "."
            + event.media.mimetype.split("/")[1]
        )
        text = await replace_mentions_for_tg(bot.tg_client, event.caption)
        text = await replace_wa_mentions(text, event)
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        thum = await get_video_thumbnail(video_)
        video = await upload_file(bot.tg_client, video) or video
        sent = await send_parts(
            tg_chat_id, text, msg.tg_id if msg else None, video, thumb=thum
        )
        return await save_parts(event, tg_chat_id, sent)
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def audio_to_tg(event, tg_chat_id, client):
    """Forwards audio messages to TG"""
    try:
        chat_id = event.chat.id
        is_ptt = event.media.PTT
        msg = None
        if is_ptt:
            ext = ".opus"
            name = "voice"
        else:
            ext = ".mp3"
            name = "audio"
        audio = await event.download()
        audio = io.BytesIO(audio)
        audio.name = f"{name}_" + dt.now().isoformat("_", "seconds") + ext
        # text = await replace_mentions_for_tg(bot.tg_client, event.caption)
        text = ""
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        rep = await bot.tg_client.send_file(
            tg_chat_id,
            audio,
            caption=text,
            reply_to=msg.tg_id if msg else None,
            voice_note=is_ptt,
            parse_mode=custom_parse,
        )
        return await save_message(
            chat_id,
            tg_chat_id,
            event.from_user.jid,
            event._message,
            rep.id,
            event.id,
            timestamp=event.timestamp,
        )
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def doc_to_tg(event, tg_chat_id, client):
    """Forwards document messages to TG"""
    try:
        chat_id = event.chat.id
        msg = None
        document = await event.download()
        document = io.BytesIO(document)
        document.name = event.media.fileName
        text = await replace_mentions_for_tg(bot.tg_client, event.caption)
        text = await replace_wa_mentions(text, event)
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        document = await upload_file(bot.tg_client, document) or document
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        sent = await send_parts(
            tg_chat_id,
            text,
            msg.tg_id if msg else None,
            document,
            force_document=True,
        )
        return await save_parts(event, tg_chat_id, sent)
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def sticker_to_tg(event, tg_chat_id, client):
    """Forwards sticker messages to TG"""
    try:
        chat_id = event.chat.id
        ext = "webp"
        msg = None
        sticker = await event.download()
        if not sticker:
            raise ValueError(f"Sticker {event.id} downloaded empty")
        was = None
        if is_lottie_sticker(event.sticker):
            was = sticker
            try:
                sticker, ext = await was_to_tg_sticker(was)
            except Exception as e:
                # Telegram can't show a .was; send its still preview instead.
                if not event.sticker.pngThumbnail:
                    raise
                await logger(
                    e=f"@sticker_to_tg: Couldn't convert Lottie sticker {event.id}: {e}",
                    warning=True,
                )
                sticker = await asyncio.to_thread(
                    png_to_webp, event.sticker.pngThumbnail
                )
        elif event.sticker.isAnimated:
            try:
                sticker = await webp_to_tg_video_sticker(sticker)
                ext = "webm"
            except Exception as e:
                # Still bridge it, as the original WebP.
                await logger(
                    e=f"@sticker_to_tg: Couldn't convert animated sticker {event.id}: {e}",
                    warning=True,
                )
        sticker = io.BytesIO(sticker)
        sticker.name = "sticker." + ext
        text = ""
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        if event.reply_to_message:
            msg = await get_message(
                chat_id, tg_chat_id, wa_id=event.reply_to_message.id
            )
        if not msg:
            rep = await bot.tg_client.send_file(
                tg_chat_id,
                sticker,
                attributes=[
                    DocumentAttributeSticker(alt="", stickerset=InputStickerSetEmpty())
                ],
            )
        else:
            rep = await bot.tg_client.send_file(
                tg_chat_id,
                sticker,
                attributes=[
                    DocumentAttributeSticker(alt="", stickerset=InputStickerSetEmpty())
                ],
                reply_to=msg.tg_id,
            )
        if was and rep.document:
            # So it goes back to WA as the same Lottie sticker.
            await cache_was(rep.document.id, was)
        await rep.reply(text, parse_mode=custom_parse)
        return await save_message(
            chat_id,
            tg_chat_id,
            event.from_user.jid,
            event._message,
            rep.id,
            event.id,
            timestamp=event.timestamp,
        )
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def delete_for_tg(event, tg_chat_id, client):
    "Deletes bridged messages when deleted on Whatsapp."
    try:
        chat_id = event.chat.id
        msgs = await get_messages(chat_id, tg_chat_id, event.revoked_id)
        if not msgs:
            return
        for msg in msgs:
            if not await delete_message(chat_id, tg_chat_id, msg.tg_id):
                await logger(
                    e=f"@wa_to_tg: Failed to delete message from database, msg;\n{msg}",
                    error=True,
                )
        try:
            await bot.tg_client.delete_messages(tg_chat_id, [msg.tg_id for msg in msgs])
        except Exception:
            pass
        # clean reaction messages in database (on both end)
        for msg in msgs:
            await delete_message(chat_id, tg_chat_id, msg.tg_id, is_reaction=True)
        await delete_message(
            chat_id, tg_chat_id, wa_id=event.revoked_id, is_reaction=True
        )
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def edit_for_tg(event, tg_chat_id, client):
    "Edits bridged messages when edited on Whatsapp."
    try:
        chat_id = event.chat.id
        msgs = await get_messages(chat_id, tg_chat_id, event.edited_id)
        if not msgs:
            return
        text = event.caption or event.text
        text = await replace_mentions_for_tg(bot.tg_client, text)
        text = await replace_wa_mentions(text, event)
        text = add_bridge_header_tg(whatsapp_md_to_telegram_md(text), event.from_user)
        update_data = get_wa_edit_data(event)
        if not update_data:
            await logger(
                e=f"@wa_to_tg: Unknown edit event, event;\n{event.message}", error=True
            )
            return
        parts = split_tg_text(text, TG_CAPTION_MAX if event.media else TG_TEXT_MAX)
        # The edit can need more or fewer messages than the original.
        for msg, (part, entities) in zip(msgs, parts):
            status = await edit_message(chat_id, tg_chat_id, update_data, msg.tg_id)
            if not status:
                await logger(
                    e=f"@wa_to_tg: Failed to edit message in database, msg;\n{msg}",
                    error=True,
                )
            try:
                await bot.tg_client.edit_message(
                    tg_chat_id,
                    msg.tg_id,
                    part,
                    formatting_entities=entities,
                    parse_mode=None,
                )
            except Exception:
                pass
        for part, entities in parts[len(msgs) :]:
            rep = await bot.tg_client.send_message(
                tg_chat_id, part, formatting_entities=entities, parse_mode=None
            )
            await save_message(
                chat_id,
                tg_chat_id,
                event.from_user.jid,
                update_data["raw"],
                rep.id,
                event.edited_id,
                timestamp=msgs[0].timestamp,
            )
        if extra := msgs[len(parts) :]:
            for msg in extra:
                await delete_message(chat_id, tg_chat_id, msg.tg_id)
            try:
                await bot.tg_client.delete_messages(
                    tg_chat_id, [msg.tg_id for msg in extra]
                )
            except Exception:
                pass
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


async def edit_del_for_tg(event, tg_chat_id, client):
    if event.is_revoke:
        return await delete_for_tg(event, tg_chat_id, client)
    elif event.is_edit:
        return await edit_for_tg(event, tg_chat_id, client)


async def retry_reaction_msg(event, tg_chat_id, client, retries):
    await asyncio.sleep(REACTION_RETRY_DELAY)
    await handle_reaction_msg(event, tg_chat_id, client, retries)


async def handle_reaction_msg(event, tg_chat_id, client, retries=REACTION_RETRIES):
    """Handles Whatsapp reaction updates and bridges them to Telegram as a live message"""
    try:
        chat_id = event.chat.id
        msg_id = event.reaction.key.ID
        msg_ = await get_message(chat_id, tg_chat_id, wa_id=msg_id)
        if not msg_:
            if retries:
                # The message may still be on its way; check again later
                # without holding up the rest of the chat.
                task = asyncio.create_task(
                    retry_reaction_msg(event, tg_chat_id, client, retries - 1)
                )
                retry_tasks.add(task)
                task.add_done_callback(retry_tasks.discard)
                return
            await logger(
                e=f"Original Whatsapp message with id: {msg_id} not found for reaction in chat: {chat_id}",
                warning=True,
            )
            return
        reaction_emoji = event.reaction.text
        reaction_text = (
            f"Reacted {reaction_emoji} to:"
            if reaction_emoji
            else "Removed their reaction"
        )
        text = add_bridge_header_tg(
            whatsapp_md_to_telegram_md(reaction_text), event.from_user
        )
        msg = await get_message(chat_id, tg_chat_id, wa_id=msg_id, is_reaction=True)
        if msg:
            try:
                await bot.tg_client.edit_message(
                    tg_chat_id, msg.tg_id, text, parse_mode=custom_parse
                )
            except Exception:
                pass
            return
        rep = await bot.tg_client.send_message(
            tg_chat_id,
            text,
            reply_to=msg_.tg_id,
            parse_mode=custom_parse,
        )
        return await save_message(
            chat_id,
            tg_chat_id,
            None,
            None,
            rep.id,
            msg_id,
            is_reaction=True,
            timestamp=event.timestamp,
        )
    except DownloadError as e:
        if "status code 403" in str(e):
            await logger(
                e="@wa_to_tg: media expired, skipping forward",
                warning=True,
            )
            return
        await logger(Exception)
    except Exception:
        await logger(Exception)


filter_dict = {
    "audio": audio_to_tg,
    "conversation": text_to_tg,
    "document": doc_to_tg,
    "extendedText": text_to_tg,
    "image": img_to_tg,
    "sticker": sticker_to_tg,
    "video": vid_to_tg,
    "reaction": handle_reaction_msg,
    "protocol": edit_del_for_tg,
}


async def forward_events(event, _, client):
    chat_id = event.chat.id
    if chat_id not in bot.group_dict.get("active_wa_bridges"):
        return
    if not (handler := filter_dict.get(event.short_name)):
        return
    # New messages keep their order; replies and the rest wait only for
    # the message they target.
    if event.short_name == "reaction":
        await hold_target_turn("wa", chat_id, [event.reaction.key.ID])
    elif event.short_name == "protocol":
        if event.is_revoke:
            await hold_target_turn("wa", chat_id, [event.revoked_id])
        elif event.is_edit:
            await hold_target_turn("wa", chat_id, [event.edited_id])
    else:
        reply_to = event.reply_to_message.id if event.reply_to_message else None
        await hold_new_message_turn("wa", chat_id, event.id, reply_to)
    forwarders = [
        handler(event, bridge.get("tg_chat"), client)
        for bridge in bot.group_dict.setdefault("tg_bridges", {}).values()
        if bridge.get("wa_chat") == chat_id
    ]
    await asyncio.gather(*forwarders)


def add_wa_bridge_handlers():
    bot.add_handler(forward_events)
