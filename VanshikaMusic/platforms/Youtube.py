# -----------------------------------------------
# 🔸 VanshikaMusic Project
# 🔹 Developed & Maintained by: Ronak (https://github.com/Mysteriousbots)
# 💬 Telegram: @Oyeronak (https://t.me/Oyeronak)
# 📅 Copyright © 2026 – All Rights Reserved
#
# 📖 License:
# This source code is open for educational and non-commercial use ONLY.
# You are required to retain this credit in all copies or substantial portions of this file.
# Commercial use, redistribution, or removal of this notice is strictly prohibited
# without prior written permission from the author.
#
# ❤️ Made with dedication and love by @Oyeronak | Mysteriousbots
# -----------------------------------------------
import asyncio
import os
import re
from typing import Union
import yt_dlp
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message
from youtubesearchpython.__future__ import VideosSearch, Playlist
import aiohttp

API_URL = os.environ.get("SHRUTI_API_URL", "https://api.shrutibots.in")
API_KEY = os.environ.get("SHRUTI_API_KEY", "ShrutiBotsjP8WyWa3Zk9BSYCareJI")

DOWNLOAD_DIR = "downloads"
CACHE_CHANNEL = int(os.environ.get("CACHE_CHANNEL", "0"))


def time_to_seconds(time):
    stringt = str(time)
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(stringt.split(":"))))


def _extract_video_id(link: str) -> str:
    if "v=" in link:
        return link.split("v=")[-1].split("&")[0]
    if "youtu.be/" in link:
        return link.split("youtu.be/")[-1].split("?")[0].split("&")[0]
    if "/shorts/" in link:
        return link.split("/shorts/")[-1].split("?")[0].split("&")[0]
    return link.strip()


async def _get_cache_channel():
    if CACHE_CHANNEL != 0:
        return CACHE_CHANNEL
    import config
    return config.LOGGER_ID


async def _upload_to_cache(video_id: str, media_type: str, file_path: str):
    try:
        from VanshikaMusic import app
        from VanshikaMusic.core.mongo import mongodb

        cache_col = mongodb.yt_cache
        channel_id = await _get_cache_channel()

        if media_type == "audio":
            sent = await app.send_audio(
                chat_id=channel_id,
                audio=file_path,
                caption=f"🎵 Cached Audio\nID: `{video_id}`",
            )
        else:
            sent = await app.send_video(
                chat_id=channel_id,
                video=file_path,
                caption=f"🎬 Cached Video\nID: `{video_id}`",
            )

        if sent:
            await cache_col.update_one(
                {"video_id": video_id, "type": media_type},
                {"$set": {"chat_id": channel_id, "message_id": sent.id}},
                upsert=True,
            )
    except Exception as e:
        print(f"[CACHE UPLOAD ERROR] {e}")


async def _download_from_cache(video_id: str, media_type: str, file_path: str):
    try:
        from VanshikaMusic import app
        from VanshikaMusic.core.mongo import mongodb

        cache_col = mongodb.yt_cache
        data = await cache_col.find_one({"video_id": video_id, "type": media_type})
        if not data:
            return None

        msg = await app.get_messages(data["chat_id"], data["message_id"])
        if not msg or msg.empty:
            await cache_col.delete_one({"video_id": video_id, "type": media_type})
            return None

        downloaded = await app.download_media(msg, file_name=file_path)
        if downloaded and os.path.exists(downloaded) and os.path.getsize(downloaded) > 0:
            return downloaded
        return None
    except Exception as e:
        print(f"[CACHE DOWNLOAD ERROR] {e}")
        return None


def _ytdlp_download_sync(video_id: str, media_type: str, file_path: str):
    url = f"https://www.youtube.com/watch?v={video_id}"
    if media_type == "audio":
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(DOWNLOAD_DIR, f"{video_id}.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
    else:
        ydl_opts = {
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "outtmpl": file_path,
            "merge_output_format": "mp4",
            "quiet": True,
            "no_warnings": True,
        }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return file_path
    return None


async def _download_via_ytdlp(video_id: str, media_type: str, file_path: str):
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, _ytdlp_download_sync, video_id, media_type, file_path
        )
    except Exception as e:
        print(f"[YTDLP FALLBACK ERROR] {e}")
        return None


async def download_song(link: str) -> Union[str, None]:
    video_id = _extract_video_id(link)
    if not video_id or len(video_id) < 3:
        print(f"[YT ERROR] Invalid video_id: {link}")
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.mp3")
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return file_path

    # 1. Pehle MongoDB + Telegram Channel Cache check karo
    cached_file = await _download_from_cache(video_id, "audio", file_path)
    if cached_file:
        return cached_file

    # 2. API se download karo
    if API_KEY:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{API_URL}/download",
                    params={"url": video_id, "type": "audio", "api_key": API_KEY},
                    timeout=aiohttp.ClientTimeout(total=300),
                ) as resp:
                    if resp.status == 200:
                        with open(file_path, "wb") as f:
                            async for chunk in resp.content.iter_chunked(131072):
                                f.write(chunk)
                    else:
                        print(f"[API AUDIO ERROR] Status: {resp.status} | {await resp.text()}")
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                asyncio.create_task(_upload_to_cache(video_id, "audio", file_path))
                return file_path
        except Exception as e:
            print(f"[API AUDIO EXCEPTION] {e}")
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception:
                    pass
    else:
        print("[YT WARNING] SHRUTI_API_KEY not set in Heroku Config Vars. Trying yt-dlp fallback...")

    # 3. API fail ho toh yt-dlp fallback
    fallback_file = await _download_via_ytdlp(video_id, "audio", file_path)
    if fallback_file:
        asyncio.create_task(_upload_to_cache(video_id, "audio", fallback_file))
        return fallback_file
    return None


async def download_video(link: str) -> Union[str, None]:
    video_id = _extract_video_id(link)
    if not video_id or len(video_id) < 3:
        print(f"[YT ERROR] Invalid video_id: {link}")
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.mp4")
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return file_path

    # 1. Pehle MongoDB + Telegram Channel Cache check karo
    cached_file = await _download_from_cache(video_id, "video", file_path)
    if cached_file:
        return cached_file

    # 2. API se download karo
    if API_KEY:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{API_URL}/download",
                    params={"url": video_id, "type": "video", "api_key": API_KEY},
                    timeout=aiohttp.ClientTimeout(total=600),
                ) as resp:
                    if resp.status == 200:
                        with open(file_path, "wb") as f:
                            async for chunk in resp.content.iter_chunked(131072):
                                f.write(chunk)
                    else:
                        print(f"[API VIDEO ERROR] Status: {resp.status} | {await resp.text()}")
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                asyncio.create_task(_upload_to_cache(video_id, "video", file_path))
                return file_path
        except Exception as e:
            print(f"[API VIDEO EXCEPTION] {e}")
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except Exception:
                    pass
    else:
        print("[YT WARNING] SHRUTI_API_KEY not set in Heroku Config Vars. Trying yt-dlp fallback...")

    # 3. API fail ho toh yt-dlp fallback
    fallback_file = await _download_via_ytdlp(video_id, "video", file_path)
    if fallback_file:
        asyncio.create_task(_upload_to_cache(video_id, "video", fallback_file))
        return fallback_file
    return None


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        return bool(re.search(self.regex, link))

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            if message.entities:
                for entity in message.entities:
                    if entity.type == MessageEntityType.URL:
                        text = message.text or message.caption
                        return text[entity.offset: entity.offset + entity.length]
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == MessageEntityType.TEXT_LINK:
                        return entity.url
        return None

    async def details(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
            duration_min = result["duration"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
            vidid = result["id"]
            duration_sec = int(time_to_seconds(duration_min)) if duration_min else 0
        return title, duration_min, duration_sec, thumbnail, vidid

    async def title(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["title"]

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["duration"]

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["thumbnails"][0]["url"].split("?")[0]

    async def video(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            downloaded_file = await download_video(link)
            if downloaded_file:
                return 1, downloaded_file
            return 0, "Video download failed"
        except Exception as e:
            return 0, f"Video download error: {e}"

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            plist = await Playlist.get(link)
        except Exception:
            return []
        videos = plist.get("videos") or []
        ids = []
        for data in videos[:limit]:
            if not data:
                continue
            vid = data.get("id")
            if not vid:
                continue
            ids.append(vid)
        return ids

    async def track(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
            duration_min = result["duration"]
            vidid = result["id"]
            yturl = result["link"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
        track_details = {
            "title": title,
            "link": yturl,
            "vidid": vidid,
            "duration_min": duration_min,
            "thumb": thumbnail,
        }
        return track_details, vidid

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {"quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        with ydl:
            formats_available = []
            r = ydl.extract_info(link, download=False)
            for format in r["formats"]:
                try:
                    if "dash" not in str(format["format"]).lower():
                        formats_available.append(
                            {
                                "format": format["format"],
                                "filesize": format.get("filesize"),
                                "format_id": format["format_id"],
                                "ext": format["ext"],
                                "format_note": format["format_note"],
                                "yturl": link,
                            }
                        )
                except Exception:
                    continue
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        a = VideosSearch(link, limit=10)
        result = (await a.next()).get("result")
        title = result[query_type]["title"]
        duration_min = result[query_type]["duration"]
        vidid = result[query_type]["id"]
        thumbnail = result[query_type]["thumbnails"][0]["url"].split("?")[0]
        return title, duration_min, thumbnail, vidid

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> Union[tuple, str]:
        if videoid:
            link = self.base + link
        try:
            if video:
                downloaded_file = await download_video(link)
            else:
                downloaded_file = await download_song(link)
            if downloaded_file:
                return downloaded_file, True
            return None, False
        except Exception as e:
            print(f"[DOWNLOAD METHOD ERROR] {e}")
            return None, False


YouTube = YouTubeAPI()
