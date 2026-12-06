import os
import re
import asyncio
import aiohttp
import socket
import time
from datetime import datetime
from telethon import TelegramClient

# --- الإعدادات (تأكد من إضافتها في GitHub Secrets) ---
API_ID = int(os.environ.get("TG_API_ID", 0))
API_HASH = os.environ.get("TG_API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")

# --- المصادر (مختارة بعناية من أقوى مستودعات 2026) ---
MTProto_SOURCES = [
    "https://raw.githubusercontent.com/tgmtproxy/telegram-mtproto-proxy-list/main/proxies.txt",
    "https://raw.githubusercontent.com/Surfboardv2ray/TGProto/main/proxies-tested.txt",
    "https://raw.githubusercontent.com/shablin/mtproto-proxy/main/data/valid_proxy.txt",
    "https://raw.githubusercontent.com/kort0881/telegram-proxy-collector/main/proxy_all_mtproto.txt",
]

SOCKS5_SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
]

async def fetch_source(session, url):
    try:
        async with session.get(url, timeout=15) as r:
            if r.status == 200:
                return await r.text()
    except Exception:
        pass
    return ""

def extract_mtproto(text):
    # استخراج روابط tg://proxy أو t.me/proxy
    pattern = r'(tg://proxy\?[^\s]+|https://t\.me/proxy\?[^\s]+)'
    matches = re.findall(pattern, text)
    return list(set(matches))

def extract_socks5(text):
    # استخراج ip:port أو socks5://ip:port
    pattern = r'(?:socks5://)?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}:\d{2,5})'
    matches = re.findall(pattern, text)
    return list(set([f"socks5://{m}" for m in matches]))

async def check_socks5(proxy_url, session):
    try:
        start = time.perf_counter()
        # فحص حقيقي: محاولة الوصول إلى تيليجرام عبر البروكسي
        async with session.get("https://api.telegram.org", proxy=proxy_url, timeout=10) as r:
            if r.status == 200:
                latency = int((time.perf_counter() - start) * 1000)
                return {"proxy": proxy_url, "latency": latency, "type": "SOCKS5"}
    except Exception:
        pass
    return None

async def check_mtproto(proxy_link, client):
    try:
        start = time.perf_counter()
        # فحص MTProto عبر Telethon (اتصال حقيقي)
        result = await client.connect() # محاولة اتصال وهمي بالبروكسي
        # ملاحظة: Telethon يتطلب إعدادات أكثر تعقيداً للاتصال ببروكسي محدد.
        # سنستخدم فحص TCP سريع كبديل مبدئي في هذا المثال لتجنب التعقيد.
        # للفحص المتقدم، استخدم مكتبة tdlib (كما في مشروع VioletEsfenaj).
        return None # سيتم استبداله بفحص TCP في الدالة الرئيسية
    except Exception:
        return None

async def tcp_ping(host, port, timeout=3):
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
        writer.close()
        await writer.wait_closed()
        return True
    except Exception:
        return False

async def main():
    print("🚀 بدء صيد البروكسيات...")
    
    async with aiohttp.ClientSession() as session:
        # 1. جلب المصادر
        mtproto_texts = await asyncio.gather(*[fetch_source(session, u) for u in MTProto_SOURCES])
        socks5_texts = await asyncio.gather(*[fetch_source(session, u) for u in SOCKS5_SOURCES])
        
        mtproto_links = []
        for t in mtproto_texts:
            mtproto_links.extend(extract_mtproto(t))
        mtproto_links = list(set(mtproto_links))[:50] # نفحص 50 فقط لتوفير الوقت
        
        socks5_links = []
        for t in socks5_texts:
            socks5_links.extend(extract_socks5(t))
        socks5_links = list(set(socks5_links))[:100]

        print(f"📥 تم جلب {len(mtproto_links)} MTProto و {len(socks5_links)} SOCKS5")

        # 2. فحص SOCKS5 (متوازي)
        sem = asyncio.Semaphore(20)
        async def check_s5(link):
            async with sem:
                return await check_socks5(link, session)
        
        results_socks5 = await asyncio.gather(*[check_s5(l) for l in socks5_links])
        valid_socks5 = [r for r in results_socks5 if r]
        valid_socks5.sort(key=lambda x: x["latency"])
        print(f"✅ SOCKS5 صالحة: {len(valid_socks5)}")

        # 3. فحص MTProto (TCP Ping سريع)
        valid_mtproto = []
        for link in mtproto_links:
            # استخراج host و port من الرابط
            match = re.search(r'server=([^&]+)&port=(\d+)', link)
            if match:
                host, port = match.group(1), int(match.group(2))
                if await tcp_ping(host, port, 2):
                    valid_mtproto.append(link)
        
        print(f"✅ MTProto تستجيب: {len(valid_mtproto)}")

        # 4. إرسال النتائج إلى تيليجرام
        if BOT_TOKEN and CHAT_ID:
            msg = "🏆 **نتائج صيد البروكسيات**\n\n"
            msg += f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            
            if valid_socks5:
                msg += "🔥 **أسرع 5 SOCKS5:**\n"
                for i, p in enumerate(valid_socks5[:5], 1):
                    msg += f"{i}. `{p['proxy']}` ({p['latency']}ms)\n"
            
            if valid_mtproto:
                msg += "\n⚡ **أفضل 5 MTProto:**\n"
                for i, p in enumerate(valid_mtproto[:5], 1):
                    msg += f"{i}. [اضغط للاتصال]({p})\n"
            
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            payload = {"chat_id": CHAT_ID, "text": msg, "parse_mode": "Markdown", "disable_web_page_preview": True}
            async with session.post(url, json=payload) as r:
                print("📤 تم الإرسال إلى تيليجرام" if r.status == 200 else "❌ فشل الإرسال")
        else:
            print("⚠️ لم يتم إعداد BOT_TOKEN أو CHAT_ID")

if __name__ == "__main__":
    asyncio.run(main())
