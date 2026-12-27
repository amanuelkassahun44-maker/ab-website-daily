import os
import re
import sys
import json
import html
import time
import ssl
import base64
import shutil
import hashlib
import subprocess
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta, timezone

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "ab_leads_db.json")
EAT = timezone(timedelta(hours=3))  # Ethiopia Time (UTC+3)

# ============================================================================
# AB WEBSITE DESIGNING & MANAGEMENT — CLOUD DAILY ENGINE v3.0
# What's New in v3.0:
#   - Auto-generates a unique, post-matched photo (no garbled text!) and posts
#     it together with the daily Amharic post via Telegram sendPhoto!
#     Chain: NVIDIA FLUX.1-schnell -> FLUX.1-dev -> SD 3.5 Large -> SDXL
#            -> Pollinations free fallback -> text-only safety fallback
#   - STRICT lead filtering across Ethiopia:
#       1) Priority 1: Valid Phone Number (+ no website / broken website)
#       2) Priority 2: Social Media Account (Telegram/WhatsApp/FB/IG/TikTok/etc.)
#       3) NEVER sends leads with NO phone AND NO social media!
#   - Detects social media links placed in OSM's "website" tag (e.g. Facebook,
#     Instagram, Telegram, TikTok) and treats them properly as HOT_NO_WEBSITE
#     with clickable social links instead of wrongly auditing them as websites!
#   - Rejects invalid phone tags like "Ask. Mr. A." (requires >= 8 real digits)
#   - Searches Addis Ababa first (filtered server-side for phone/social tags!),
#     then expands to major Ethiopian cities when a niche runs low
#   - Zero external pip packages! Secrets strictly from GitHub Secrets/Env Vars.
# ============================================================================

AGENCY_INFO = {
    "name": "AB Website Designing & Management",
    "website": "https://ab-website-designing.netlify.app/",
    "phones": "0943872144 / 0938307609",
    "telegram": "@Bi44ruk / @ABCrater1",
    "start_price": "10,500",
}

AB_BOT_TOKEN = os.environ.get("AB_BOT_TOKEN", "").strip()
AB_CHAT_ID = os.environ.get("AB_CHAT_ID", "").strip()
AB_CHANNEL_ID = os.environ.get("AB_CHANNEL_ID", "").strip()
NVIDIA_API_KEY = os.environ.get("NVIDIA_API_KEY", "").strip()   # Existing GitHub Secret
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()   # Optional
LEADS_PER_NICHE = int(os.environ.get("LEADS_PER_NICHE", "3"))

APP_UA = "ABWebDailyEngine/3.0 (+https://ab-website-designing.netlify.app/)"

# Search regions: (label, Overpass bbox "south,west,north,east", Nominatim viewbox "west,south,east,north")
SEARCH_REGIONS = [
    ("Addis Ababa", "8.83,38.64,9.10,38.92", "38.64,8.83,38.92,9.10"),
    ("Adama", "8.48,39.21,8.60,39.32", "39.21,8.48,39.32,8.60"),
    ("Hawassa", "6.98,38.43,7.10,38.52", "38.43,6.98,38.52,7.10"),
    ("Bahir Dar", "11.54,37.33,11.63,37.44", "37.33,11.54,37.44,11.63"),
    ("Dire Dawa", "9.55,41.80,9.64,41.91", "41.80,9.55,41.91,9.64"),
    ("Bishoftu", "8.70,38.93,8.80,39.04", "38.93,8.70,39.04,8.80"),
    ("Mekelle", "13.45,39.42,13.55,39.53", "39.42,13.45,39.53,13.45"),
    ("Gondar", "12.56,37.42,12.66,37.50", "37.42,12.56,37.50,12.66"),
    ("Jimma", "7.64,36.79,7.72,36.88", "36.79,7.64,36.88,7.72"),
]

# Fix Mekelle Nominatim viewbox (north=13.55)
SEARCH_REGIONS = [
    (name, bbox, f"{bbox.split(',')[1]},{bbox.split(',')[0]},{bbox.split(',')[3]},{bbox.split(',')[2]}")
    for name, bbox, _ in SEARCH_REGIONS
]

OVERPASS_ENDPOINTS = [
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

NICHE_QUERIES = {
    "1": ("Clinics & Dental", "ክሊኒኮችና የጥርስ ህክምና", '["amenity"~"clinic|dentist|hospital|doctors"]', ["clinic", "dental"]),
    "2": ("Hotels & Guest Houses", "ሆቴሎችና ጌስት ሃውሶች", '["tourism"~"hotel|guest_house|apartment"]', ["hotel", "guest house"]),
    "3": ("Cafes & Restaurants", "ካፌዎችና ሬስቶራንቶች", '["amenity"~"cafe|restaurant"]', ["restaurant", "cafe"]),
    "4": ("Car Rental", "የመኪና ኪራይ", '["amenity"="car_rental"]', ["car rental"]),
    "5": ("Shops & Hardware", "ሱቆችና ማከፋፈያዎች", '["shop"~"clothes|shoes|electronics|furniture|hardware|cosmetics|beauty"]', ["boutique", "electronics"]),
    "6": ("Schools & Training", "ትምህርት ቤቶችና ማሰልጠኛዎች", '["amenity"~"school|college|language_school"]', ["school", "college"]),
}

# Social domains that do NOT count as a real custom business website
SOCIAL_HOST_MAP = {
    "facebook.com": "Facebook",
    "fb.com": "Facebook",
    "fb.me": "Facebook",
    "instagram.com": "Instagram",
    "t.me": "Telegram",
    "telegram.me": "Telegram",
    "telegram.dog": "Telegram",
    "wa.me": "WhatsApp",
    "whatsapp.com": "WhatsApp",
    "tiktok.com": "TikTok",
    "linkedin.com": "LinkedIn",
    "twitter.com": "X/Twitter",
    "x.com": "X/Twitter",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "linktr.ee": "Linktree",
    "beacons.ai": "Beacons",
}

# 30 Unique, Non-Repetitive Educational Posts (All updated to 10,500 ETB!)
EDUCATIONAL_POSTS = [
    (
        "💡 ድርጅትዎ በGoogle Maps ላይ አድራሻ ብቻ ነው ያለው? ዌብሳይት ሲታከልበት ምን ይቀየራል?\n\n"
        "አንድ ደንበኛ Google Maps ላይ ሱቅ፣ ክሊኒክ ወይም ካፌ ሲፈልግ፣ ዌብሳይት ያለውን ድርጅት ከሌለው በበለጠ ያምነዋል — ምክንያቱም እቃዎቹን፣ አገልግሎቶቹንና ስልኩን ወዲያውኑ ያያል!\n\n"
        "በ AB Website Designing & Management ዘመናዊ ዌብሳይት ከGoogle Maps ምዝገባ ጋር ከ10,500 ብር ጀምሮ እንገነባለን።"
    ),
    (
        "📱 ለምንድን ነው በቴሌግራም እና በቲክቶክ ብቻ እቃ መለጠፍ የማይበቃው?\n\n"
        "ከሁለት ቀን በፊት የለጠፉት እቃ በቻናል ውስጥ ወደ ታች ተቀብሮ ይጠፋል! አዲስ ደንበኛ ሲገባ የሚፈልገውን እቃ በቀላሉ ፈልጎ ማግኘት አይችልም።\n\n"
        "ዌብሳይት ሲኖርዎት ግን ሁሉም እቃዎችዎ በምድብ ተደራጅተው ደንበኛው በ1 ሰከንድ አግኝቶ በቀጥታ ወደ ቴሌግራምዎ ያዛል!"
    ),
    (
        "🍽️ የካፌና የሬስቶራንት ባለቤቶች፦ ዋጋ በተቀየረ ቁጥር የወረቀት ሜኑ ለማሳተም ብር እያባከኑ ነው?\n\n"
        "ዘመናዊ የQR Code ዲጂታል ሜኑ ሲኖርዎት፦\n"
        "• የህትመት ወጪዎ ለዘላለም ይቀራል!\n"
        "• ምግቦችዎን በጥራት ያለው ፎቶ ያሳያሉ!\n"
        "• ለውጭ ሀገር እንግዶች በ4 ቋንቋ (አማርኛ፣ EN፣ ቻይንኛ፣ አረብኛ) ይሰራል!\n\n"
        "በ15,000 ብር (Pro ፓኬጅ) ለድርጅትዎ እንገነባለን!"
    ),
    (
        "⏱️ የዌብሳይት ፍጥነት ሽያጭዎን እንዴት ይነካል?\n\n"
        "በሞባይል ስልክ የሚገባ ደንበኛ ቀርፋፋ ዌብሳይት አይጠብቅም — ከ3 ሰከንድ በላይ ከዘገየ ዘግቶት ወደ ተወዳዳሪዎ ይሄዳል!\n\n"
        "እኛ የምንገነባቸው ዌብሳይቶች 'Mobile-First' ተደርገው ስለሚነደፉ በኢትዮጵያ ኢንተርኔት ላይ እንኳን በፍጥነት ይከፈታሉ — ከ10,500 ብር ጀምሮ!"
    ),
    (
        "🏗️ ለማሽነሪ፣ ለውሃ ቁፋሮ እና ለኮንስትራክሽን ድርጅቶች ጠቃሚ ምክር!\n\n"
        "ፋብሪካዎችና ትላልቅ ገዢዎች ፕሮፎርማ ከመጠየቃቸው በፊት የድርጅትዎን ኦፊሴላዊ ዌብሳይትና ያሉዎትን ማሽኖች በስልካቸው ያያሉ።\n\n"
        "በ1 ክሊክ የፕሮፎርማ መጠየቂያ ያለው ዘመናዊ ዌብሳይት ለንግድዎ ትልቅ እምነት ይፈጥራል — ቀድመን ዲዛይኑን በነጻ እናሳይዎታለን!"
    ),
    (
        "🎁 ብር ከመክፈልዎ በፊት ውጤቱን በአይንዎ ማየት አለብዎት!\n\n"
        "ብዙ ነጋዴዎች ዌብሳይት ሲያሰሩ 'ውጤቱ ምን ይመስላል?' ብለው ይጨነቃሉ።\n\n"
        "በ AB Website Designing & Management (We Create, We Manage) — ምንም ብር ሳይከፍሉ መጀመሪያ ለድርጅትዎ የሚሆነውን ዲዛይን ናሙና (Prototype) ሰርተን በስልክዎ እናሳይዎታለን። ከወደዱት ብቻ አብረን እንሰራለን!"
    ),
    (
        "🏥 የክሊኒክ፣ የጥርስ ህክምና እና የውበት ሳሎን ባለቤቶች!\n\n"
        "ብዙ ደንበኞች ቀጠሮ ለመያዝ የሚፈልጉት ማታ ከስራ ሰዓት ውጪ ወይም እሁድ ነው — ስልክ በማይነሳበት ሰዓት!\n\n"
        "የ24 ሰዓት የኦንላይን ቀጠሮ መያዣ ዌብሳይት ሲኖርዎት፣ እርስዎ እረፍት ላይ እያሉም ደንበኞች ቀንና ሰዓት መርጠው ይመዘገባሉ — ከ10,500 ብር ጀምሮ!"
    ),
    (
        "🔐 ዌብሳይት ሲያሰሩ ሁልጊዜ መፈተሽ ያለብዎት 3 የደህንነት ነጥቦች!\n\n"
        "1. HTTPS / SSL የቁልፍ ምልክት (🔒) መኖሩን\n"
        "2. በሞባይል ስልክ ስክሪን ላይ ጽሁፉ ሳይቆረጥ መክፈቱን\n"
        "3. በ1 ንክኪ ወደ ስልክዎ፣ ቴሌግራምዎ እና ኢሜይልዎ የሚወስዱ ቁልፎች መስራታቸውን!\n\n"
        "ሁሉም የAB ዌብሳይቶች እነዚህን 3 መስፈርቶች 100% አሟልተው ይመረቃሉ!"
    ),
    (
        "🏠 በሶሻል ሚዲያ ብቻ ንግድዎን መገንባት ማለት 'በኪራይ መሬት ላይ ቤት መስራት' ነው!\n\n"
        "የማህበራዊ ሚዲያ ገጽዎ በአንድ ቀን ሊዘጋ ወይም እይታው ሊቀንስ ይችላል። የራስዎ ዌብሳይት ግን ማንም የማይዘጋው የራስዎ ዲጂታል ንብረት ነው!\n\n"
        "ዛሬውኑ የራስዎን ቋሚ ዌብሳይት ከ10,500 ብር ጀምሮ ያስገንቡ!"
    ),
    (
        "💳 በኢትዮጵያ በዌብሳይት ላይ ትዕዛዝ ለመቀበል ምርጡ መንገድ የትኛው ነው?\n\n"
        "• ለአነስተኛና መካከለኛ ሱቆች፦ 'ቀጥታ ወደ Telegram/WhatsApp ማዘዣ' — 0% ኮሚሽን፣ ፈጣንና ቀላል!\n"
        "• ለትላልቅ ድርጅቶች (ንግድ ፈቃድ ላላቸው)፦ Chapa API (Telebirr, CBE, Visa/Mastercard)!\n\n"
        "ለንግድዎ ትክክለኛውን አማራጭ በነጻ እናማክርዎታለን!"
    ),
    (
        "✉️ በቢዝነስ ካርድዎ እና በፕሮፎርማዎ ላይ ተራ @gmail.com ነው የምትጠቀሙት?\n\n"
        "የራስዎ ኦፊሴላዊ ዌብሳይትና የድርጅት ኢሜይል (ምሳሌ፦ info@yourcompany.com) ሲኖርዎት፣ ትላልቅ ደንበኞችና ድርጅቶች ከእርስዎ ጋር ለመስራት ያላቸው እምነት በእጅጉ ይጨምራል!\n\n"
        "የግል .com ስምና የድርጅት ኢሜይል ማዋቀር ከAB ጋር ቀላል ነው!"
    ),
    (
        "🚗 የመኪና ኪራይ፣ የሆቴል እና የቱር ድርጅቶች!\n\n"
        "ከውጭ ሀገር የሚመጡ እንግዶችና ዲያስፖራዎች ወደ አዲስ አበባ ከመድረሳቸው በፊት የሚፈልጉት Google ላይ ነው።\n\n"
        "የቀን ዋጋ ማስያ ካልኩሌተር እና የቀጥታ ማስያዣ ያለው ዌብሳይት፣ ያለ ደላላ ኮሚሽን ደንበኛን በቀጥታ ወደ እርስዎ ያመጣል!"
    ),
    (
        "🛠️ ዌብሳይት ከተሰራ በኋላ 'አስተዳደር (Management)' ለምን ወሳኝ ነው?\n\n"
        "ብዙ ድርጅቶች ዌብሳይት አሰርተው ስልክ ሲቀየር ወይም ዋጋ ሲጨምር የሚያስተካክልላቸው ያጣሉ።\n\n"
        "ለዚህ ነው መፈክራችን 'We Create, We Manage (እንፈጥራለን፣ እናስተዳድራለን)' የሆነው — ዌብሳይትዎ ሁልጊዜ ወቅታዊና ደህንነቱ የተጠበቀ እንዲሆን አብረንዎ እንቆማለን!"
    ),
    (
        "📊 3ቱ የAB Website Designing የ2026 ግልጽ ፓኬጆች፦\n\n"
        "🥉 መነሻ (Starter) — 10,500 ብር\n"
        "   ለክሊኒክ፣ ሳሎን፣ ውሃ ቁፋሮና አገልግሎት ሰጪዎች (2 ቋንቋ + Google Maps + 10 ፎቶ)\n\n"
        "🥈 ፕሮፌሽናል (Pro ⭐) — 15,000 ብር\n"
        "   ለሱቆች፣ ማሽነሪ፣ ካፌ (QR ሜኑ) እና መኪና ኪራይ (30 እቃዎች + 4 ቋንቋ + ዋጋ/ፕሮፎርማ ማስያ)\n\n"
        "🥇 ቪአይፒ (VIP) — 20,000 ብር\n"
        "   ያልተገደበ እቃ + የባለቤት መቆጣጠሪያ (Admin) + የ24 ሰዓት AI Chatbot!"
    ),
    (
        "🔄 አሮጌና ቀርፋፋ ዌብሳይት አለዎት? ማደስ (Redesign) አዲስ ገጽታ ይሰጠዋል!\n\n"
        "ከ5 ዓመት በፊት የተሰራ ዌብሳይት በዘመናዊ ስልኮች ላይ ይዛባል፣ ደንበኛም አይስብም።\n\n"
        "አሮጌውን ዌብሳይትዎን ሳይጠፋ በአዲስ ዘመናዊ ዲዛይን፣ በፈጣን ፍጥነትና በሙሉ የሞባይል ምቾት እናድስልዎታለን!"
    ),
    (
        "🌍 ዌብሳይት ለአስመጪና ላኪዎች (Import / Export) ምን ጥቅም አለው?\n\n"
        "የውጭ ሀገር አቅራቢዎችና ገዢዎች ከእርስዎ ጋር ውል ከመፈራረማቸው በፊት መጀመሪያ የሚጠይቁት የድርጅትዎን ዌብሳይት ነው!\n\n"
        "በእንግሊዝኛና በአማርኛ የተሰራ ዘመናዊ ዌብሳይት የድርጅትዎን ዓለም አቀፍ ተአማኒነት ይገነባል — ከ10,500 ብር ጀምሮ!"
    ),
    (
        "🌙 እርስዎ ማታ ተኝተው እያለ የሚሸጥ ሰራተኛ አለዎት?\n\n"
        "የስልክ መልስ የሚሰጠው ሰራተኛዎ ማታ ቤቱ ይሄዳል፤ ዌብሳይትዎ ግን 24 ሰዓት፣ 365 ቀን ሳይደክም እቃዎችዎን እያሳየ የሀገር ውስጥና የዲያስፖራ ትዕዛዝ ይቀበላል!"
    ),
    (
        "🏢 የሪል እስቴት ሽያጭ ወኪሎች፦ የቤት ገዢዎችን በስልክ ማስረዳት ደክሞዎታል?\n\n"
        "በውስጡ የቅድመ-ክፍያና የወርሃዊ ክፍያ ማስያ (Payment Calculator) ያለው ዘመናዊ ዌብሳይት ሲኖርዎት፣ ደንበኛው በስልኩ ዋጋውን አስልቶ ዝግጁ ሆኖ ይደውልልዎታል!"
    ),
    (
        "📸 ፎቶዎችዎን በጨለማ ስልክ ከመለጠፍ ንጹህ ዌብሳይት ላይ ማቅረብ ለምን ያዋጣል?\n\n"
        "በአንድ የቴሌግራም መስኮት የተዘበራረቁ ፎቶዎች ደንበኛን ያሰለቻሉ። በጥራት የተደራጀ የምርት ካታሎግ (Catalog) ዌብሳይት ግን የእቃዎን ዋጋና ጥራት ከፍ ያደርገዋል!"
    ),
    (
        "🎓 ለትምህርት ቤቶች እና ለማሰልጠኛ ተቋማት ጠቃሚ መረጃ!\n\n"
        "ወላጆችና ተማሪዎች ስለ ኮርሶች፣ የምዝገባ ቀን እና ዋጋ ለማወቅ ሁልጊዜ በአካል መምጣት አያስፈልጋቸውም። የኦንላይን መመዝገቢያ ቅጽ ያለው ዌብሳይት የቢሮዎን ስራ በእጅጉ ያቀላል!"
    ),
    (
        "🤔 'የራሴ ዌብሳይት ሲኖረኝ ዋጋ ስቀይር እንዴት ነው?' ብለው ያስባሉ?\n\n"
        "ሁለት ቀላል አማራጮች አሉን፦\n"
        "1. በሚስጥር ቁጥርዎ በስልክዎ እየገቡ እቃና ዋጋ የሚቀይሩበት (Admin Panel)!\n"
        "2. ወይም እኛው በ24/7 የዌብሳይት አስተዳደር አገልግሎታችን በደቂቃዎች ውስጥ እንቀይርልዎታለን!"
    ),
    (
        "❓ ለምን 'FAQ (ተደጋጋሚ ጥያቄዎች)' ክፍል በዌብሳይትዎ ውስጥ መኖር አለበት?\n\n"
        "ደንበኞች በቀን 50 ጊዜ የሚጠይቋቸውን ተመሳሳይ ጥያቄዎች ('አድራሻችሁ የት ነው?', 'በክፍለ-ሀገር ትልካላችሁ?', 'ዋጋው ስንት ነው?') ዌብሳይትዎ ራሱ ሲመልስልዎት፣ የእርስዎ ጊዜ ለትላልቅ ሽያጮች ይተርፋል!"
    ),
    (
        "⚖️ ለህግ፣ ለኦዲት እና ለምክር አገልግሎት ቢሮዎች!\n\n"
        "የባለሙያ አገልግሎት የሚገዛ ደንበኛ የቢሮዎን ታማኝነት የሚለካው በመጀመሪያ እይታ ነው። ንጹህና ፕሮፌሽናል ዌብሳይት ከሌሎች ተወዳዳሪዎች ጎልተው እንዲታዩ ያደርጋል — ከ10,500 ብር ጀምሮ!"
    ),
    (
        "📍 'Domain' እና 'Hosting' ምንድን ናቸው? በቀላሉ እንረዳቸው!\n\n"
        "• Domain (.com / .et) = የሱቅዎ ስምና አድራሻ ነው።\n"
        "• Hosting = ዌብሳይትዎ 24 ሰዓት የሚቀመጥበት መሬት ነው።\n"
        "• ዌብሳይቱ = ውብ የሆነው ህንፃዎና እቃዎችዎ ናቸው!\n\n"
        "ሁሉንም ውጣ ውረድ ሳይጨነቁ እኛው አንድ ላይ አዘጋጅተን እናስረክብዎታለን!"
    ),
    (
        "🔎 ሰዎች በGoogle ላይ 'በአቅራቢያዬ ያለ...' ብለው ሲፈልጉ እርስዎን ያገኙዎታል?\n\n"
        "የድርጅትዎ ዌብሳይት ከSEO (Search Engine Optimization) እና ከGoogle Maps ጋር ሲገናኝ፣ አካባቢዎ ላይ ያሉ አዳዲስ ደንበኞች ስልክዎንና አቅጣጫዎን በቀላሉ ያገኛሉ!"
    ),
    (
        "🚀 ለአዲስ ጀማሪ ቢዝነሶች (Startups) የመጀመሪያው ትልቅ እርምጃ!\n\n"
        "ትልቅ ቢሮና ውድ ማስታወቂያ ከማውጣትዎ በፊት፣ የራስዎ ዘመናዊ ዌብሳይት ሲኖርዎት ንግድዎ ትልቅ፣ ቋሚ እና አስተማማኝ መስሎ ይታያል። በ10,500 ብር መነሻ ፓኬጅ ዛሬውኑ ይጀምሩ!"
    ),
    (
        "🪑 የፈርኒቸር፣ የኤሌክትሮኒክስ እና የግንባታ እቃ መሸጫዎች!\n\n"
        "ውድ እቃ የሚገዛ ደንበኛ መጀመሪያ በስልኩ ዲዛይኑን፣ ልኬቱንና መረጃውን ማየት ይፈልጋል። ሁሉም እቃዎችዎ በምድብ ተደርድረው የሚታዩበት የካታሎግ ዌብሳይት ሽያጭዎን ያፋጥናል!"
    ),
    (
        "🎯 ለምን ዌብሳይት እና ቴሌግራም አብረው ሲሰሩ ምርጥ ውጤት ያመጣሉ?\n\n"
        "• ዌብሳይቱ = እቃዎን በንጽህና ያሳያል፣ እምነት ይገነባል፣ ከGoogle ደንበኛ ያመጣል።\n"
        "• ቴሌግራምዎ = ደንበኛው የመረጠውን እቃ በ1 ንክኪ ወደ እርስዎ ልኮ በፍጥነት ይገበያያል!\n\n"
        "AB Website Designing ሁለቱንም በአንድ ላይ ያገናኝልዎታል!"
    ),
    (
        "🛡️ ለሆቴሎች እና ጌስት ሃውሶች፦ የደላላ ኮሚሽን ይቀንሱ!\n\n"
        "ደንበኞች በቀጥታ በራስዎ ዌብሳይት ላይ ክፍሎችዎን አይተው ሲያዙ፣ ከሶስተኛ ወገን የኮሚሽን ወጪ ይድናሉ፤ ትርፍዎም ሙሉ በሙሉ የእርስዎ ይሆናል!"
    ),
    (
        "✨ ዌብሳይት ሲያሰሩ 'ዋጋው' ብቻ ሳይሆን 'ጥራቱና ቀጣይ ድጋፉ' ወሳኝ ነው!\n\n"
        "በ AB Website Designing & Management — ከዲዛይን ናሙና ጀምሮ እስከ Google Maps ምዝገባና ቀጣይ አስተዳደር ድረስ ከጎንዎ እንቆማለን።\n\n"
        "መነሻ ዋጋ፦ 10,500 ብር ብቻ (መጀመሪያ ዲዛይኑን በነጻ ያያሉ!)።"
    ),
]

# 1-to-1 curated, text-free photorealistic image prompts for all 30 posts
NO_TEXT_STYLE = (
    "editorial commercial photography, modern clean navy blue and warm gold color accents, "
    "sharp focus, natural soft studio lighting, strictly no text, no letters, no words, no numbers, "
    "no logos, no watermarks, no signs with writing"
)

POST_IMAGE_PROMPTS = [
    f"Modern smartphone showing a glowing 3D city map pin beside a sleek boutique storefront and laptop displaying a colorful visual layout, Addis Ababa warm sunlight vibe, {NO_TEXT_STYLE}",
    f"Organized minimalist modern online storefront grid floating cleanly above a sleek smartphone compared to scattered stacked paper flyers fading in background, {NO_TEXT_STYLE}",
    f"Cozy upscale modern Ethiopian cafe table with freshly brewed coffee, delicious plated brunch, and a customer scanning a clean black-and-white QR code stand with a smartphone, {NO_TEXT_STYLE}",
    f"Sleek modern smartphone opening a vibrant product gallery effortlessly with subtle light trails symbolizing blazing fast mobile speed on a clean desk, {NO_TEXT_STYLE}",
    f"Heavy yellow construction excavator and industrial drilling machinery at a bright sunny African site with an architect reviewing a tablet showing a clean modern portfolio layout, {NO_TEXT_STYLE}",
    f"Friendly East African web designer smiling while presenting a gleaming smartphone prototype mockup across a wooden desk to an impressed small business owner, {NO_TEXT_STYLE}",
    f"Bright modern dental clinic and wellness reception desk with a calm receptionist and a glowing tablet showing an appointment calendar visual, soft clean blue aesthetic, {NO_TEXT_STYLE}",
    f"Sleek laptop and smartphone on a modern glass desk with a glowing translucent crystal padlock hovering gently beside them representing secure browsing and trust, {NO_TEXT_STYLE}",
    f"Architectural miniature model of a sturdy modern glass flagship building standing permanently on solid dark marble beside fragile temporary cardboard booths, dramatic metaphor lighting, {NO_TEXT_STYLE}",
    f"Modern smartphone and contactless payment card resting on a boutique retail counter beside neat shopping bags and warm brass accents, seamless mobile checkout scene, {NO_TEXT_STYLE}",
    f"Executive dark leather desk with crisp matte navy business cards, a metallic fountain pen, an open sleek laptop, and a minimalist glowing envelope icon sculpture, {NO_TEXT_STYLE}",
    f"Stylish luxury SUV parked beside a contemporary boutique hotel entrance at golden hour with a traveler checking a glowing smartphone booking screen, {NO_TEXT_STYLE}",
    f"Two skilled software engineers calibrating and maintaining a sleek dual-monitor dashboard workstation displaying clean abstract analytics graphs, calm dependable atmosphere, {NO_TEXT_STYLE}",
    f"Three ascending minimalist dark navy and brushed gold display pedestals in a bright architectural studio, crowned with a bronze tablet, silver laptop, and golden monitor showing sleek abstract layouts, {NO_TEXT_STYLE}",
    f"Side-by-side transformation on a studio desk: a dusty outdated chunky computer fading behind a razor-thin gleaming modern laptop displaying vibrant visual cards, {NO_TEXT_STYLE}",
    f"International shipping cargo containers and modern logistics port at sunset paired in the foreground with a business executive holding a sleek open laptop, global trade mood, {NO_TEXT_STYLE}",
    f"Peaceful modern city skyline at night outside a quiet home window while a glowing smartphone and laptop rest neatly on a bedside desk softly lit in gold, 24/7 operation mood, {NO_TEXT_STYLE}",
    f"Contemporary luxury residential apartment building interior with sunlight streaming through floor-to-ceiling windows and a real estate tablet resting on a marble island, {NO_TEXT_STYLE}",
    f"Professional studio photography flat-lay of luxury fashion shoes, watch, and leather handbag cleanly arranged on soft beige linen beside a sleek tablet gallery view, {NO_TEXT_STYLE}",
    f"Modern bright university and training classroom with diverse East African students collaborating happily around laptops and digital tablets, welcoming academic atmosphere, {NO_TEXT_STYLE}",
    f"Smiling boutique shop owner standing beside neatly arranged clothing racks easily tapping a bright modern tablet interface to update colorful product cards, {NO_TEXT_STYLE}",
    f"Calm relaxed business owner sipping espresso at a clean sunny desk while soft translucent glowing speech-bubble glass shapes organize neatly above a laptop, {NO_TEXT_STYLE}",
    f"Refined modern legal and consulting office with dark walnut bookshelves, warm lamp light, leather chairs, and an elegant laptop neatly centered on a polished desk, {NO_TEXT_STYLE}",
    f"Isometric architectural studio diorama showing a glowing glass storefront building resting on a clean blue cloud-like foundation platform with a neat golden key, {NO_TEXT_STYLE}",
    f"Young customer walking down a sunlit modern urban avenue holding a smartphone glowing softly with a location compass visual, finding a bright welcoming shop nearby, {NO_TEXT_STYLE}",
    f"Ambitious young East African entrepreneur opening a fresh modern studio office with a sleek laptop, coffee mug, indoor plant, and golden morning sunlight, {NO_TEXT_STYLE}",
    f"Stylish showroom displaying minimalist modern oak sofa, sleek matte electronics, and architectural lighting tiles with a customer browsing a clean tablet catalog, {NO_TEXT_STYLE}",
    f"Dual glowing glass smartphone and modern laptop linked harmoniously by subtle luminous golden arcs on a sleek dark navy tabletop symbolizing seamless website and messaging flow, {NO_TEXT_STYLE}",
    f"Serene upscale boutique hotel suite with crisp white bedding, warm ambient lighting, coffee tray, and welcoming panoramic Addis Ababa hillside window view, {NO_TEXT_STYLE}",
    f"Confident creative design team collaborating warmly around a large monitor and glowing color swatches in a modern navy-and-gold studio, craftsmanship and ongoing care mood, {NO_TEXT_STYLE}",
]

# Dynamic creative topics used if optional NVIDIA_API_KEY / GEMINI_API_KEY is added (infinite never-repeating posts!)
FRESH_AI_TOPICS = [
    "Why Addis Ababa clinics & dental centers benefit from 24/7 appointment booking websites",
    "How Ethiopian cafes save money and impress foreign guests with 4-language QR menus",
    "Why importers & machinery suppliers win bigger contracts with an official Proforma website",
    "Simple explanation of SSL/HTTPS security for Ethiopian business owners",
    "How combining a fast mobile website with Telegram checkout increases orders without commissions",
    "Why slow websites lose mobile shoppers in Ethiopia and how mobile-first design fixes it",
    "How local bakeries, florists, and gift shops attract holiday and Diaspora orders with a website",
    "Why schools and training institutes simplify registration with an online inquiry form",
    "How real estate agents filter serious buyers using an interactive down-payment calculator website",
    "How a clean website + Google Business Profile builds trust for new Ethiopian startups",
]


def now_eat():
    return datetime.now(EAT)


def text_hash(s):
    return hashlib.sha256((s or "").strip().encode("utf-8")).hexdigest()[:16]


def load_db():
    default = {
        "leads": {},
        "last_pdf_date": "",
        "last_post_date": "",
        "post_index": 0,
        "used_post_hashes": [],
        "used_ai_topics": [],
    }
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in default.items():
                data.setdefault(k, v)
            return data
        except Exception:
            return default
    return default


def save_db(db):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


# --- CONTACT EXTRACTION & VALIDATION (PHONE + SOCIAL MEDIA!) ---
def digits_only(s):
    return "".join(ch for ch in (s or "") if ch.isdigit())


def _normalize_single_tel(chunk):
    """Return a clean E.164-friendly dialable phone string, or '' if invalid/truncated."""
    # Take the first number before a slash suffix (e.g. "+251116187793/94" -> "+251116187793")
    base = chunk.split("/")[0].strip()
    # Remove Ethiopian trunk prefix "(0)" after country code "+251"
    base = re.sub(r"^\+?251\s*\(\s*0\s*\)\s*", "+251", base)
    has_plus = base.startswith("+")
    d = digits_only(base)
    if len(d) < 9 or len(d) > 15:
        return ""
    # Ethiopian validation: avoid truncated numbers like "091186849" (9 digits)
    if d.startswith(("09", "07", "011")) and len(d) != 10:
        return ""
    if d.startswith("251"):
        # Handle "+2510..." trunk prefix without parentheses
        if d.startswith("2510") and len(d) == 13:
            d = "251" + d[4:]
        if len(d) != 12:
            return ""
        return "+" + d
    if d.startswith(("09", "07", "011")) and len(d) == 10:
        return "+251" + d[1:]
    return ("+" if has_plus else "") + d


def extract_clean_phone(tags):
    """Extract and validate a real phone number. Rejects text like 'Ask. Mr. A.' and truncated digits."""
    candidates = [
        tags.get("phone", ""),
        tags.get("contact:phone", ""),
        tags.get("mobile", ""),
        tags.get("contact:mobile", ""),
        tags.get("telephone", ""),
        tags.get("contact:telephone", ""),
    ]
    valid_display_parts = []
    first_tel = ""
    seen = set()

    for raw in candidates:
        raw = (raw or "").strip()
        if not raw:
            continue
        # Split on semicolon or comma (preserve slashes like +251116187793/94 inside one entry)
        for chunk in re.split(r"[;,|]+", raw):
            chunk = chunk.strip()
            if not chunk:
                continue
            tel = _normalize_single_tel(chunk)
            if not tel:
                continue
            if not first_tel:
                first_tel = tel
            if chunk.lower() not in seen:
                seen.add(chunk.lower())
                valid_display_parts.append(chunk)

    if valid_display_parts:
        return {
            "valid": True,
            "display": "; ".join(valid_display_parts[:2]),
            "tel": first_tel,
        }
    return {"valid": False, "display": "", "tel": ""}


def normalize_url(raw_url):
    u = (raw_url or "").strip()
    if not u:
        return ""
    if u.startswith(("http://", "https://")):
        return u
    return "https://" + u


def detect_social_platform(url):
    """Return friendly platform name if url points to a social media platform, else ''."""
    try:
        parsed = urllib.parse.urlparse(normalize_url(url))
        host = (parsed.hostname or "").lower().lstrip("www.").lstrip("m.")
        for domain, label in SOCIAL_HOST_MAP.items():
            if host == domain or host.endswith("." + domain):
                return label
    except Exception:
        pass
    return ""


def normalize_social_value(platform, raw_val):
    """Convert raw OSM tag or handle into (display_label, clickable_url)."""
    v = (raw_val or "").strip()
    if not v or v.lower() in ("yes", "no", "none", "null", "n/a", "-"):
        return None
    if v.startswith(("http://", "https://")):
        detected = detect_social_platform(v) or platform
        return (detected, v)
    if "." in v and "/" in v and " " not in v:
        u = normalize_url(v)
        detected = detect_social_platform(u) or platform
        return (detected, u)

    handle = v.lstrip("@").strip()
    if platform == "WhatsApp":
        d = digits_only(v)
        if len(d) >= 9:
            # Convert Ethiopian local 09xxxxxxxx -> 2519xxxxxxxx
            if d.startswith("0") and len(d) == 10:
                d = "251" + d[1:]
            return ("WhatsApp", f"https://wa.me/{d}")
        return None
    if platform == "Telegram":
        if " " not in handle and len(handle) >= 3:
            return (f"Telegram (@{handle})", f"https://t.me/{handle}")
        return None
    if platform == "Instagram":
        if " " not in handle and len(handle) >= 2:
            return (f"Instagram (@{handle})", f"https://instagram.com/{handle}")
        return None
    if platform == "Facebook":
        if " " not in handle and len(handle) >= 2:
            return (f"Facebook ({handle})", f"https://facebook.com/{handle}")
        return None
    if platform == "TikTok":
        if " " not in handle and len(handle) >= 2:
            return (f"TikTok (@{handle})", f"https://tiktok.com/@{handle}")
        return None
    if platform == "X/Twitter":
        if " " not in handle and len(handle) >= 2:
            return (f"X (@{handle})", f"https://x.com/{handle}")
        return None
    if platform == "LinkedIn":
        if " " not in handle and len(handle) >= 2:
            return (f"LinkedIn ({handle})", f"https://linkedin.com/company/{handle}")
        return None
    if platform == "YouTube":
        if " " not in handle and len(handle) >= 2:
            return (f"YouTube (@{handle})", f"https://youtube.com/@{handle}")
        return None
    return None


def extract_contacts(tags):
    """Extract validated phone, real official website (excluding social links), and social media links."""
    phone_info = extract_clean_phone(tags)
    socials = []
    seen_urls = set()

    def add_social(platform, raw_val):
        item = normalize_social_value(platform, raw_val)
        if not item:
            return
        label, url = item
        key = url.lower().rstrip("/")
        if key not in seen_urls:
            seen_urls.add(key)
            socials.append({"platform": platform, "label": label, "url": url})

    # If WhatsApp has a valid phone number and phone tag was empty, promote it to phone too!
    for wk in ("contact:whatsapp", "whatsapp"):
        wv = (tags.get(wk) or "").strip()
        if wv:
            add_social("WhatsApp", wv)
            if not phone_info["valid"]:
                wd = digits_only(wv)
                if len(wd) >= 9:
                    if wd.startswith("0") and len(wd) == 10:
                        tel = "+251" + wd[1:]
                    else:
                        tel = ("+" if wv.startswith("+") else "") + wd
                    phone_info = {"valid": True, "display": wv, "tel": tel}

    social_tag_map = [
        ("Telegram", ("contact:telegram", "telegram")),
        ("Facebook", ("contact:facebook", "facebook")),
        ("Instagram", ("contact:instagram", "instagram")),
        ("TikTok", ("contact:tiktok", "tiktok")),
        ("X/Twitter", ("contact:twitter", "twitter", "contact:x")),
        ("LinkedIn", ("contact:linkedin", "linkedin")),
        ("YouTube", ("contact:youtube", "youtube")),
    ]
    for platform, keys in social_tag_map:
        for k in keys:
            val = (tags.get(k) or "").strip()
            if val:
                for part in re.split(r"[;,\s]+", val):
                    if part.strip():
                        add_social(platform, part.strip())

    # Generic social tag
    for gk in ("social", "contact:social"):
        gv = (tags.get(gk) or "").strip()
        if gv and gv.startswith(("http://", "https://")):
            plat = detect_social_platform(gv) or "Social"
            add_social(plat, gv)

    # Check website tag — separate REAL websites from social-media-only URLs!
    official_web = ""
    for wk in ("website", "contact:website", "url", "contact:url"):
        raw_web = (tags.get(wk) or "").strip()
        if not raw_web:
            continue
        plat = detect_social_platform(raw_web)
        if plat:
            add_social(plat, normalize_url(raw_web))
        elif not official_web:
            official_web = raw_web

    email = (tags.get("email") or tags.get("contact:email") or "").strip()

    return {
        "phone": phone_info,
        "socials": socials,
        "official_website": official_web,
        "email": email,
    }


# --- OSM LEAD COLLECTION (SERVER-SIDE FILTERED FOR PHONE & SOCIAL!) ---
def _post_overpass(query, timeout_sec=35):
    headers = {
        "User-Agent": APP_UA,
        "Referer": "https://ab-website-designing.netlify.app/",
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Connection": "close",
    }
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                raw = resp.read().decode("utf-8", errors="ignore").strip()
                if not raw.startswith("{"):
                    continue
                return json.loads(raw).get("elements", [])
        except urllib.error.HTTPError as e:
            print(f"⚠️ Overpass HTTP {e.code} ({endpoint})")
            if e.code in (429, 504):
                time.sleep(2.5)
        except Exception as e:
            print(f"⚠️ Overpass skipped ({endpoint}): {e}")
    return []


def fetch_via_overpass_contacts(tag_filter, bbox):
    """Fetch ONLY businesses that actually have a phone OR social media / website tag!"""
    q_phone = (
        f"[out:json][timeout:30];("
        f'node{tag_filter}["name"]["phone"]({bbox});'
        f'node{tag_filter}["name"]["contact:phone"]({bbox});'
        f'node{tag_filter}["name"]["mobile"]({bbox});'
        f'node{tag_filter}["name"]["contact:mobile"]({bbox});'
        f'node{tag_filter}["name"]["contact:whatsapp"]({bbox});'
        f'node{tag_filter}["name"]["whatsapp"]({bbox});'
        f'way{tag_filter}["name"]["phone"]({bbox});'
        f'way{tag_filter}["name"]["contact:phone"]({bbox});'
        f'way{tag_filter}["name"]["mobile"]({bbox});'
        f'way{tag_filter}["name"]["contact:mobile"]({bbox});'
        f");out center 250;"
    )
    elements = _post_overpass(q_phone)
    seen = {f"{e.get('type', 'n')}_{e.get('id')}" for e in elements}

    # Add social-tagged businesses in a polite second query
    time.sleep(2.0)
    q_social = (
        f"[out:json][timeout:25];("
        f'node{tag_filter}["name"]["contact:facebook"]({bbox});'
        f'node{tag_filter}["name"]["facebook"]({bbox});'
        f'node{tag_filter}["name"]["contact:instagram"]({bbox});'
        f'node{tag_filter}["name"]["instagram"]({bbox});'
        f'node{tag_filter}["name"]["contact:telegram"]({bbox});'
        f'node{tag_filter}["name"]["telegram"]({bbox});'
        f'node{tag_filter}["name"]["contact:tiktok"]({bbox});'
        f'node{tag_filter}["name"]["tiktok"]({bbox});'
        f'way{tag_filter}["name"]["contact:facebook"]({bbox});'
        f'way{tag_filter}["name"]["facebook"]({bbox});'
        f'way{tag_filter}["name"]["contact:instagram"]({bbox});'
        f'way{tag_filter}["name"]["instagram"]({bbox});'
        f'way{tag_filter}["name"]["contact:telegram"]({bbox});'
        f'way{tag_filter}["name"]["telegram"]({bbox});'
        f");out center 120;"
    )
    for e in _post_overpass(q_social):
        oid = f"{e.get('type', 'n')}_{e.get('id')}"
        if oid not in seen:
            seen.add(oid)
            elements.append(e)

    return elements


def fetch_via_nominatim(search_terms, city_name, viewbox):
    headers = {"User-Agent": APP_UA, "Accept": "application/json", "Connection": "close"}
    normalized = []
    seen = set()
    for term in search_terms:
        params = urllib.parse.urlencode({
            "q": f"{term} {city_name}", "format": "json", "limit": "40", "countrycodes": "et",
            "viewbox": viewbox, "bounded": "1",
            "addressdetails": "1", "extratags": "1",
        })
        try:
            req = urllib.request.Request(f"https://nominatim.openstreetmap.org/search?{params}", headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8", errors="ignore").strip()
                if not raw.startswith("["):
                    continue
                for it in json.loads(raw):
                    oid = f"{it.get('osm_type', 'n')}_{it.get('osm_id', it.get('place_id'))}"
                    if oid in seen:
                        continue
                    seen.add(oid)
                    ext = it.get("extratags") or {}
                    addr = it.get("address") or {}
                    tags = dict(ext)
                    tags["name"] = it.get("name") or it.get("display_name", "").split(",")[0].strip()
                    tags["addr:suburb"] = addr.get("suburb") or addr.get("neighbourhood") or addr.get("road") or city_name
                    normalized.append({
                        "type": it.get("osm_type", "n"),
                        "id": it.get("osm_id", it.get("place_id")),
                        "lat": float(it["lat"]) if it.get("lat") else None,
                        "lon": float(it["lon"]) if it.get("lon") else None,
                        "tags": tags,
                    })
        except Exception as e:
            print(f"⚠️ Nominatim skipped ({term} {city_name}): {e}")
        time.sleep(1.5)
    return normalized


def audit_website(raw_url):
    if not raw_url:
        return {
            "grade": "HOT_NO_WEBSITE",
            "badge": "🔥 HOT — ዌብሳይት የለም",
            "summary": "ኦፊሴላዊ ዌብሳይት የለም (ከመደወልዎ በፊት Google ላይ በ5 ሰከንድ ያረጋግጡ)",
            "needs_help": True,
        }
    url = normalize_url(raw_url)
    issues = []
    start = time.time()
    ssl_ok = url.startswith("https://")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": APP_UA, "Accept": "text/html,*/*;q=0.8", "Connection": "close"})
        with urllib.request.urlopen(req, timeout=7) as resp:
            elapsed = round(time.time() - start, 2)
            body = resp.read(120000).decode("utf-8", errors="ignore").lower()
            if not resp.geturl().startswith("https://"):
                ssl_ok = False
                issues.append("SSL/HTTPS የለውም")
            if elapsed > 3.0:
                issues.append(f"ቀርፋፋ ({elapsed}s)")
            if "viewport" not in body:
                issues.append("ለሞባይል አልተመቻቸም")
    except urllib.error.HTTPError as e:
        issues.append(f"Error HTTP {e.code}")
    except ssl.SSLError:
        ssl_ok = False
        issues.append("SSL ሰርተፊኬት ችግር")
    except Exception:
        issues.append("አይከፍትም ወይም ይዘገያል")

    if not issues:
        return {"grade": "OK_SKIP", "badge": "OK", "summary": f"ጥሩ ይሰራል (SSL={'OK' if ssl_ok else 'NO'})", "needs_help": False}
    return {"grade": "WARM_REDESIGN", "badge": "🛠️ WARM — እድሳት ያስፈልጋል", "summary": " | ".join(issues), "needs_help": True}


def build_message(name, niche_am, audit, has_phone=True, socials=None):
    sp = AGENCY_INFO["start_price"]
    if audit["grade"] == "HOT_NO_WEBSITE":
        if not has_phone and socials:
            opening = f"ሰላም! የ {name}ን ({niche_am}) ገጽ አይተን በጣም ወደድነው። ነገር ግን ከሶሻል ሚዲያ በተጨማሪ ኦፊሴላዊ ዌብሳይት አለመኖሩ አዲስ ደንበኛ እያሳጣዎት ነው።"
        else:
            opening = f"ሰላም! የ {name}ን ({niche_am}) አገልግሎት አይተን በጣም ወደድነው። ነገር ግን ኦፊሴላዊ ዌብሳይት አለመኖሩ አዲስ ደንበኛ እያሳጣዎት ነው።"
        offer = f"በሞባይል ፈጣን ዌብሳይት ከGoogle Maps ጋር ከ{sp} ብር ጀምሮ እንገነባለን!"
    else:
        opening = f"ሰላም! የ {name}ን ዌብሳይት ፈትሸን ነበር፤ አሁን ያለው ላይ ችግር ታይቷል፦ {audit['summary']}።"
        offer = f"አሮጌውን ዌብሳይትዎን በፈጣንና ማራኪ ዲዛይን ከ{sp} ብር ጀምሮ እናድስልዎታለን!"
    return (
        f"{opening}\n\n"
        f"በ {AGENCY_INFO['name']} (We Create, We Manage) — {offer}\n"
        f"🎁 መጀመሪያ ዲዛይኑን በነጻ ሰርተን በስልክዎ እናሳይዎታለን!\n\n"
        f"🌐 {AGENCY_INFO['website']}\n\n"
        f"📞 {AGENCY_INFO['phones']}\n"
        f"✈️ {AGENCY_INFO['telegram']}"
    )


def find_headless_browser():
    env_chrome = os.environ.get("CHROME_PATH", "").strip()
    candidates = [
        env_chrome,
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def generate_pdf_report(today, rows, niche_summary):
    html_path = os.path.join(BASE_DIR, f"leads_{today}.html")
    pdf_path = os.path.join(BASE_DIR, f"leads_{today}.pdf")
    hot_count = sum(1 for r in rows if r["Lead_Grade"] == "HOT_NO_WEBSITE")
    warm_count = sum(1 for r in rows if r["Lead_Grade"] == "WARM_REDESIGN")
    phone_count = sum(1 for r in rows if r["Has_Phone"])
    social_only_count = sum(1 for r in rows if not r["Has_Phone"] and r["Socials"])
    pills = "".join(f'<span class="pill">{html.escape(s)}</span>' for s in niche_summary)

    cards = []
    for idx, r in enumerate(rows, 1):
        badge_cls = "badge-hot" if r["Lead_Grade"] == "HOT_NO_WEBSITE" else "badge-warm"
        if r["Has_Phone"]:
            phone_html = f'<a href="tel:{html.escape(r["Phone_Tel"])}">{html.escape(r["Phone"])}</a>'
        else:
            phone_html = '<span class="muted">አልተገኘም (በሶሻል ሚዲያ ያግኙ)</span>'

        if r["Socials"]:
            soc_links = " • ".join(
                f'<a href="{html.escape(s["url"])}" target="_blank">{html.escape(s["label"])}</a>'
                for s in r["Socials"]
            )
            social_html = soc_links
        else:
            social_html = '<span class="muted">—</span>'

        maps_html = f'<a href="{html.escape(r["Maps_Link"])}" target="_blank">🗺️ Google Maps ክፈት</a>' if r["Maps_Link"] else "—"
        web_html = f'<a href="{html.escape(normalize_url(r["OSM_Website"]))}" target="_blank">{html.escape(r["OSM_Website"])}</a>' if r["OSM_Website"] != "የለም" else "የለም"
        msg_html = html.escape(r["Outreach_Message"]).replace("\n", "<br>")
        contact_tag = '<span class="ctag ctag-phone">📞 ስልክ አለ</span>' if r["Has_Phone"] else '<span class="ctag ctag-soc">💬 ሶሻል ሚዲያ</span>'

        cards.append(f"""
        <div class="lead-card">
          <div class="card-top">
            <div class="lead-title">
              <span class="num">#{idx}</span>
              <div>
                <div class="name">{html.escape(r['Name'])}</div>
                <div class="niche">{html.escape(r['Niche_AM'])} • {html.escape(r['Niche'])} • {html.escape(r['City'])}</div>
              </div>
            </div>
            <div class="badges">
              {contact_tag}
              <span class="badge {badge_cls}">{html.escape(r['Badge'])}</span>
            </div>
          </div>
          <div class="meta-grid">
            <div><strong>📞 ስልክ፦</strong> {phone_html}</div>
            <div><strong>📍 አድራሻ፦</strong> {html.escape(r['Address'])}</div>
            <div><strong>🌐 ዌብሳይት፦</strong> {web_html}</div>
            <div><strong>🗺️ ካርታ፦</strong> {maps_html}</div>
          </div>
          <div class="social-row"><strong>💬 ሶሻል ሚዲያ፦</strong> {social_html}</div>
          <div class="audit-box"><strong>🔍 የፍተሻ ውጤት፦</strong> {html.escape(r['Audit_Summary'])}</div>
          <div class="msg-box">
            <div class="msg-label">📋 Copy-Paste የሚላክ የሽያጭ መልዕክት፦</div>
            <div class="msg-text">{msg_html}</div>
          </div>
        </div>""")

    doc_html = f"""<!DOCTYPE html>
<html lang="am">
<head>
  <meta charset="UTF-8">
  <title>AB Daily Leads — {html.escape(today)}</title>
  <style>
    @page {{ size: A4; margin: 11mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: "Noto Sans Ethiopic", "Ebrima", "Nyala", "Segoe UI", Arial, sans-serif;
      background: #f1f5f9; color: #0f172a; margin: 0; padding: 14px; font-size: 11.5px; line-height: 1.5;
      -webkit-print-color-adjust: exact; print-color-adjust: exact;
    }}
    .header {{ background: linear-gradient(135deg, #0a1628 0%, #16325b 100%); color: #fff; padding: 18px 22px; border-radius: 12px; margin-bottom: 12px; }}
    .header h1 {{ margin: 0 0 4px 0; font-size: 18px; color: #fbbf24; }}
    .sub {{ font-size: 11.5px; color: #cbd5e1; margin-bottom: 10px; }}
    .stats {{ display: flex; gap: 9px; flex-wrap: wrap; }}
    .stat-box {{ background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.18); border-radius: 8px; padding: 6px 11px; font-size: 11px; }}
    .stat-box b {{ color: #fbbf24; font-size: 13px; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }}
    .pill {{ background: #e2e8f0; color: #1e293b; padding: 3px 9px; border-radius: 16px; font-size: 10px; font-weight: 600; }}
    .note {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 7px 11px; border-radius: 6px; font-size: 10.5px; margin-bottom: 12px; color: #78350f; }}
    .lead-card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; page-break-inside: avoid; break-inside: avoid; }}
    .card-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; border-bottom: 1px solid #e2e8f0; padding-bottom: 7px; margin-bottom: 8px; }}
    .lead-title {{ display: flex; align-items: center; gap: 9px; }}
    .num {{ background: #0f172a; color: #fbbf24; font-weight: bold; padding: 3px 8px; border-radius: 6px; font-size: 11.5px; }}
    .name {{ font-size: 13.5px; font-weight: 700; }}
    .niche {{ font-size: 10px; color: #475569; }}
    .badges {{ display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }}
    .badge, .ctag {{ padding: 3px 8px; border-radius: 16px; font-size: 9.5px; font-weight: 700; white-space: nowrap; }}
    .badge-hot {{ background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }}
    .badge-warm {{ background: #ffedd5; color: #9a3412; border: 1px solid #fdba74; }}
    .ctag-phone {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; }}
    .ctag-soc {{ background: #e0f2fe; color: #075985; border: 1px solid #7dd3fc; }}
    .meta-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px 12px; font-size: 10.6px; margin-bottom: 5px; }}
    .social-row {{ font-size: 10.5px; margin-bottom: 6px; background: #f8fafc; padding: 4px 8px; border-radius: 5px; }}
    .muted {{ color: #64748b; }}
    a {{ color: #0284c7; text-decoration: none; font-weight: 600; }}
    .audit-box {{ background: #f8fafc; border-left: 3px solid #0284c7; padding: 5px 9px; font-size: 10.5px; border-radius: 4px; margin-bottom: 7px; }}
    .msg-box {{ background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 7px 10px; }}
    .msg-label {{ font-size: 10px; font-weight: 700; color: #166534; margin-bottom: 3px; }}
    .msg-text {{ font-size: 10.5px; color: #14532d; }}
    .footer {{ text-align: center; font-size: 10px; color: #64748b; margin-top: 14px; padding-top: 8px; border-top: 1px solid #cbd5e1; }}
  </style>
</head>
<body>
  <div class="header">
    <h1>🎯 AB Website Designing &amp; Management — የዕለቱ ደንበኞች ሪፖርት</h1>
    <div class="sub">ቀን፦ {html.escape(today)} | ኢትዮጵያ (ስልክ / ሶሻል ሚዲያ ያላቸው ብቻ!) | መነሻ ዋጋ፦ {AGENCY_INFO['start_price']} ብር</div>
    <div class="stats">
      <div class="stat-box">ጠቅላላ አዳዲስ፦ <b>{len(rows)}</b></div>
      <div class="stat-box">📞 ስልክ ያላቸው፦ <b>{phone_count}</b></div>
      <div class="stat-box">💬 ሶሻል ሚዲያ ብቻ፦ <b>{social_only_count}</b></div>
      <div class="stat-box">🔥 ዌብሳይት የሌላቸው፦ <b>{hot_count}</b></div>
      <div class="stat-box">🛠️ እድሳት የሚፈልጉ፦ <b>{warm_count}</b></div>
    </div>
  </div>
  <div class="pills">{pills}</div>
  <div class="note"><strong>💡 የ5 ሰከንድ ማረጋገጫ፦</strong> ከመደወልዎ በፊት የድርጅቱን ስም Google ላይ ፈትሸው ዌብሳይት አለመኖሩን ያረጋግጡ። ባዶ (ስልክም ሶሻል ሚዲያም የሌላቸው) ድርጅቶች አልተካተቱም!</div>
  {''.join(cards)}
  <div class="footer">AB Website Designing &amp; Management | {html.escape(AGENCY_INFO['website'])} | {html.escape(AGENCY_INFO['telegram'])}</div>
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(doc_html)

    browser = find_headless_browser()
    if browser:
        try:
            if os.path.exists(pdf_path):
                os.remove(pdf_path)
            cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer"]
            if os.name != "nt":
                cmd.extend(["--no-sandbox", "--disable-dev-shm-usage"])
            cmd.extend([f"--print-to-pdf={pdf_path}", Path(html_path).resolve().as_uri()])
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 1000:
                return pdf_path, "application/pdf"
        except Exception as e:
            print(f"⚠️ PDF error: {e}")

    return html_path, "text/html; charset=utf-8"


# --- TELEGRAM SENDERS (WITH EXACT HTTP ERROR LOGGING!) ---
def send_telegram_text(token, chat_id, text):
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text[:3950], "disable_web_page_preview": True}).encode("utf-8")
    for attempt in range(1, 4):
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Connection": "close"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"❌ sendMessage HTTP {e.code} (chat_id={chat_id}): {err_body}")
            return False
        except Exception as e:
            print(f"⚠️ sendMessage retry {attempt}/3: {e}")
            time.sleep(2)
    return False


def send_telegram_photo(token, chat_id, file_path, mime_type="image/jpeg", caption=""):
    """Send generated image + post text together (Telegram caption max = 1024 chars)."""
    if not token or not chat_id or not os.path.exists(file_path):
        return False
    boundary = f"----ABPhotoCloud{int(time.time() * 1000)}"
    body = bytearray()
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(b'Content-Disposition: form-data; name="chat_id"\r\n\r\n')
    body.extend(str(chat_id).encode("utf-8"))
    body.extend(b"\r\n")
    if caption:
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(b'Content-Disposition: form-data; name="caption"\r\n\r\n')
        body.extend(caption[:1020].encode("utf-8"))
        body.extend(b"\r\n")
    filename = os.path.basename(file_path)
    with open(file_path, "rb") as f:
        fb = f.read()
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(f'Content-Disposition: form-data; name="photo"; filename="{filename}"\r\n'.encode("utf-8"))
    body.extend(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    body.extend(fb)
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    for attempt in range(1, 4):
        req = urllib.request.Request(
            url, data=bytes(body),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Connection": "close"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"❌ sendPhoto HTTP {e.code} (chat_id={chat_id}): {err_body}")
            return False
        except Exception as e:
            print(f"⚠️ sendPhoto retry {attempt}/3: {e}")
            time.sleep(2.5)
    return False


def send_telegram_document(token, chat_id, file_path, mime_type="application/pdf", caption=""):
    if not token or not chat_id or not os.path.exists(file_path):
        return False
    boundary = f"----ABPDFCloud{int(time.time() * 1000)}"
    body = bytearray()
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(b'Content-Disposition: form-data; name="chat_id"\r\n\r\n')
    body.extend(str(chat_id).encode("utf-8"))
    body.extend(b"\r\n")
    if caption:
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(b'Content-Disposition: form-data; name="caption"\r\n\r\n')
        body.extend(caption[:950].encode("utf-8"))
        body.extend(b"\r\n")
    filename = os.path.basename(file_path)
    with open(file_path, "rb") as f:
        fb = f.read()
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(f'Content-Disposition: form-data; name="document"; filename="{filename}"\r\n'.encode("utf-8"))
    body.extend(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    body.extend(fb)
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    url = f"https://api.telegram.org/bot{token}/sendDocument"
    for attempt in range(1, 4):
        req = urllib.request.Request(
            url, data=bytes(body),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Connection": "close"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"❌ sendDocument HTTP {e.code} (chat_id={chat_id}): {err_body}")
            return False
        except Exception as e:
            print(f"⚠️ sendDocument retry {attempt}/3: {e}")
            time.sleep(2.5)
    return False


# --- AI IMAGE PROMPT + IMAGE GENERATION (POST-MATCHED PHOTO!) ---
def detect_image_format(raw_bytes):
    if not raw_bytes or len(raw_bytes) < 10000:
        return None, None
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None, None


def build_image_prompt(post_body, post_idx=None):
    """Use curated 1-to-1 prompt for the 30 posts, or ask AI for fresh future posts."""
    if post_idx is not None and 0 <= post_idx < len(POST_IMAGE_PROMPTS):
        return POST_IMAGE_PROMPTS[post_idx]

    ask = (
        "Create ONE concise photorealistic English image-generation prompt (max 45 words) "
        "representing the core business idea of this Amharic social media post. "
        "Do NOT include any text, words, letters, logos, numbers, or signage in the image. "
        "Use modern editorial photography style with subtle navy blue and warm gold accents.\n\n"
        f"POST:\n{post_body}"
    )

    if NVIDIA_API_KEY:
        try:
            payload = json.dumps({
                "model": "deepseek-ai/deepseek-v3",
                "messages": [{"role": "user", "content": ask}],
                "temperature": 0.5,
                "max_tokens": 120,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {NVIDIA_API_KEY}", "Connection": "close"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                txt = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()
                if len(txt) >= 25:
                    return f"{txt}, {NO_TEXT_STYLE}"
        except Exception as e:
            print(f"⚠️ NVIDIA image-prompt gen skipped: {e}")

    if GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            payload = json.dumps({"contents": [{"parts": [{"text": ask}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Connection": "close"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                txt = json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"].strip()
                if len(txt) >= 25:
                    return f"{txt}, {NO_TEXT_STYLE}"
        except Exception as e:
            print(f"⚠️ Gemini image-prompt gen skipped: {e}")

    return f"Modern African business owner holding a sleek smartphone and laptop displaying a clean website layout in a bright contemporary office, {NO_TEXT_STYLE}"


def _extract_b64_image(data):
    """Extract base64 image string from NVIDIA NIM response JSON."""
    if not isinstance(data, dict):
        return None
    artifacts = data.get("artifacts")
    if isinstance(artifacts, list) and artifacts and isinstance(artifacts[0], dict):
        b64 = artifacts[0].get("base64")
        if b64:
            return b64
    if isinstance(data.get("image"), str) and data["image"]:
        return data["image"]
    items = data.get("data")
    if isinstance(items, list) and items and isinstance(items[0], dict):
        b64 = items[0].get("b64_json")
        if b64:
            return b64
    return None


def generate_post_image(image_prompt, seed_key="ab"):
    """Generate a high-quality related image and return (file_path, mime_type) or (None, None)."""
    seed = int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:8], 16) % 2147483647

    def save_verified(raw_bytes, source_name):
        ext, mime = detect_image_format(raw_bytes)
        if not ext:
            print(f"⚠️ {source_name} returned invalid/too-small image bytes ({len(raw_bytes)}B)")
            return None, None
        out_path = os.path.join(BASE_DIR, f"post_image_{seed_key[:8]}{ext}")
        with open(out_path, "wb") as f:
            f.write(raw_bytes)
        print(f"🎨 Image generated via {source_name} ({len(raw_bytes) // 1024} KB, {mime})")
        return out_path, mime

    if NVIDIA_API_KEY:
        nvidia_models = [
            (
                "NVIDIA FLUX.1-schnell",
                "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell",
                {"prompt": image_prompt, "width": 1024, "height": 1024, "steps": 4, "seed": seed, "cfg_scale": 0, "samples": 1},
            ),
            (
                "NVIDIA FLUX.1-dev",
                "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-dev",
                {"prompt": image_prompt, "mode": "base", "width": 1024, "height": 1024, "steps": 25, "cfg_scale": 3.5, "seed": seed},
            ),
            (
                "NVIDIA SD 3.5 Large",
                "https://ai.api.nvidia.com/v1/genai/stabilityai/stable-diffusion-3.5-large",
                {"prompt": image_prompt, "mode": "base", "aspect_ratio": "16:9", "seed": seed},
            ),
            (
                "NVIDIA SDXL",
                "https://ai.api.nvidia.com/v1/genai/stabilityai/stable-diffusion-xl",
                {"text_prompts": [{"text": image_prompt, "weight": 1}], "width": 1024, "height": 1024, "steps": 30, "cfg_scale": 7, "seed": seed},
            ),
        ]
        headers = {
            "Authorization": f"Bearer {NVIDIA_API_KEY}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Connection": "close",
        }
        for name, url, payload in nvidia_models:
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=75) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                b64 = _extract_b64_image(data)
                if not b64:
                    print(f"⚠️ {name}: no base64 image field in response keys={list(data.keys())}")
                    continue
                if "," in b64 and b64.strip().startswith("data:"):
                    b64 = b64.split(",", 1)[1]
                raw_bytes = base64.b64decode(b64)
                out_path, mime = save_verified(raw_bytes, name)
                if out_path:
                    return out_path, mime
            except urllib.error.HTTPError as e:
                err = e.read().decode("utf-8", errors="ignore")[:240]
                print(f"⚠️ {name} HTTP {e.code}: {err}")
            except Exception as e:
                print(f"⚠️ {name} failed: {e}")

    # Free backup fallback (no API key required)
    try:
        enc = urllib.parse.quote(image_prompt[:650])
        poll_url = f"https://image.pollinations.ai/prompt/{enc}?width=1024&height=768&nologo=true&seed={seed}"
        req = urllib.request.Request(poll_url, headers={"User-Agent": "Mozilla/5.0", "Connection": "close"})
        with urllib.request.urlopen(req, timeout=55) as resp:
            raw_bytes = resp.read()
        out_path, mime = save_verified(raw_bytes, "Pollinations.ai")
        if out_path:
            return out_path, mime
    except Exception as e:
        print(f"⚠️ Pollinations.ai fallback failed: {e}")

    return None, None


# --- OPTIONAL INFINITE AI POST GENERATOR (WHEN ALL 30 CURATED POSTS ARE USED) ---
def generate_fresh_ai_post(db):
    used_topics = set(db.get("used_ai_topics", []))
    topic = None
    for t in FRESH_AI_TOPICS:
        if t not in used_topics:
            topic = t
            break
    if not topic:
        topic = f"Fresh practical tip #{len(used_topics) + 1} for Ethiopian small businesses to grow sales with a modern website"

    prompt = (
        f"Write ONE short, engaging, educational Amharic Telegram channel post (max 420 characters, NO invented statistics, "
        f"NO hashtags, NO phone numbers, NO links) for 'AB Website Designing & Management' in Addis Ababa. "
        f"Topic: {topic}. Mention naturally that modern websites start from 10,500 ETB (10,500 ብር). "
        f"Include 1 fitting emoji in the headline. Output ONLY the Amharic post body."
    )

    if NVIDIA_API_KEY:
        try:
            payload = json.dumps({
                "model": "deepseek-ai/deepseek-v3",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "max_tokens": 350,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {NVIDIA_API_KEY}", "Connection": "close"},
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                txt = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()
                if len(txt) >= 60:
                    db.setdefault("used_ai_topics", []).append(topic)
                    return txt
        except Exception as e:
            print(f"⚠️ NVIDIA AI post gen skipped: {e}")

    if GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Connection": "close"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                txt = json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"].strip()
                if len(txt) >= 60:
                    db.setdefault("used_ai_topics", []).append(topic)
                    return txt
        except Exception as e:
            print(f"⚠️ Gemini AI post gen skipped: {e}")

    return None


def pick_unique_channel_post(db):
    """Guarantees ZERO repeated posts using SHA-256 hash tracking! Returns (body, hash, curated_idx)."""
    used = set(db.get("used_post_hashes", []))

    for idx, body in enumerate(EDUCATIONAL_POSTS):
        h = text_hash(body)
        if h not in used:
            return body, h, idx

    ai_body = generate_fresh_ai_post(db)
    if ai_body:
        h = text_hash(ai_body)
        if h not in used:
            return ai_body, h, None

    return None, None, None


# --- JOB 1: PDF LEAD REPORT (STRICT: PHONE FIRST, ELSE SOCIAL MEDIA ONLY!) ---
def collect_leads_for_niche(en, am, tag_filter, search_terms, leads_dict, today, dry_run=False):
    """Collect up to LEADS_PER_NICHE leads with strict priority:
       1) Valid phone + HOT_NO_WEBSITE
       2) Valid phone + WARM_REDESIGN
       3) Social media + HOT_NO_WEBSITE
       4) Social media + WARM_REDESIGN
       NEVER returns leads with neither phone nor social media!
    """
    selected = []
    phone_candidates = []
    social_candidates = []
    seen_this_run = set()

    for city_name, bbox, viewbox in SEARCH_REGIONS:
        if len(phone_candidates) >= LEADS_PER_NICHE:
            break
        # Don't hit extra cities once we already have enough Addis/earlier leads unless still short
        if city_name != "Addis Ababa" and (len(phone_candidates) + len(social_candidates)) >= LEADS_PER_NICHE:
            break

        elements = fetch_via_overpass_contacts(tag_filter, bbox)
        if not elements:
            elements = fetch_via_nominatim(search_terms, city_name, viewbox)

        for el in elements:
            oid = f"{el.get('type', 'n')}_{el.get('id')}"
            if oid in leads_dict or oid in seen_this_run:
                continue
            tags = el.get("tags", {})
            name = (tags.get("name") or "").strip()
            if not name:
                continue

            contacts = extract_contacts(tags)
            has_phone = contacts["phone"]["valid"]
            has_social = bool(contacts["socials"])

            # STRICT RULE: skip immediately if NO valid phone AND NO social media!
            if not has_phone and not has_social:
                continue

            seen_this_run.add(oid)
            item = {
                "oid": oid,
                "name": name,
                "city": city_name,
                "el": el,
                "tags": tags,
                "contacts": contacts,
            }
            if has_phone:
                phone_candidates.append(item)
            else:
                social_candidates.append(item)

        if len(phone_candidates) < LEADS_PER_NICHE:
            time.sleep(2.5)  # Polite pause before querying next city

    # Audit candidates in strict priority: phone leads first (no-website preferred), then social-only
    phone_no_web = [c for c in phone_candidates if not c["contacts"]["official_website"]]
    phone_with_web = [c for c in phone_candidates if c["contacts"]["official_website"]]
    soc_no_web = [c for c in social_candidates if not c["contacts"]["official_website"]]
    soc_with_web = [c for c in social_candidates if c["contacts"]["official_website"]]

    ordered = phone_no_web + phone_with_web + soc_no_web + soc_with_web

    for c in ordered:
        if len(selected) >= LEADS_PER_NICHE:
            break
        tags = c["tags"]
        el = c["el"]
        contacts = c["contacts"]
        official_web = contacts["official_website"]

        audit = audit_website(official_web)
        if not dry_run:
            leads_dict[c["oid"]] = {
                "name": c["name"],
                "niche": en,
                "city": c["city"],
                "date": today,
                "grade": audit["grade"],
                "has_phone": contacts["phone"]["valid"],
                "has_social": bool(contacts["socials"]),
            }
        if not audit["needs_help"]:
            continue

        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        maps_link = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat and lon else ""
        address = tags.get("addr:street") or tags.get("addr:suburb") or tags.get("addr:city") or c["city"]
        has_phone = contacts["phone"]["valid"]

        selected.append({
            "Date": today,
            "Name": c["name"],
            "Niche": en,
            "Niche_AM": am,
            "City": c["city"],
            "Has_Phone": has_phone,
            "Phone": contacts["phone"]["display"],
            "Phone_Tel": contacts["phone"]["tel"],
            "Socials": contacts["socials"],
            "Address": address,
            "OSM_Website": official_web or "የለም",
            "Lead_Grade": audit["grade"],
            "Badge": audit["badge"],
            "Audit_Summary": audit["summary"],
            "Maps_Link": maps_link,
            "Outreach_Message": build_message(c["name"], am, audit, has_phone=has_phone, socials=contacts["socials"]),
        })

    return selected


def run_pdf_leads_job(db, dry_run=False):
    today = now_eat().strftime("%Y-%m-%d")
    leads_dict = db.setdefault("leads", {})
    all_rows = []
    niche_summary = []

    for nk, (en, am, tag_filter, search_terms) in NICHE_QUERIES.items():
        print(f"🔎 [{nk}] {en}...")
        try:
            rows = collect_leads_for_niche(en, am, tag_filter, search_terms, leads_dict, today, dry_run=dry_run)
            all_rows.extend(rows)
            p_cnt = sum(1 for r in rows if r["Has_Phone"])
            s_cnt = sum(1 for r in rows if not r["Has_Phone"] and r["Socials"])
            niche_summary.append(f"{en}: {len(rows)} (📞{p_cnt}/💬{s_cnt})")
            print(f"   ✅ Selected {len(rows)} (phone={p_cnt}, social-only={s_cnt})")
        except Exception as e:
            print(f"   ⚠️ {en} error: {e}")
            niche_summary.append(f"{en}: 0")
        time.sleep(2.5)

    if not all_rows:
        print("ℹ️ No new phone/social leads found today.")
        return

    report_path, mime = generate_pdf_report(today, all_rows, niche_summary)
    phone_total = sum(1 for r in all_rows if r["Has_Phone"])
    soc_total = sum(1 for r in all_rows if not r["Has_Phone"] and r["Socials"])
    caption = (
        f"📄 AB የዕለቱ አዳዲስ ደንበኞች PDF ሪፖርት ({today})\n"
        f"ጠቅላላ፦ {len(all_rows)} (📞 ስልክ: {phone_total} | 💬 ሶሻል ሚዲያ ብቻ: {soc_total})\n"
        + " | ".join(niche_summary)
    )
    if dry_run:
        print(f"🧪 DRY RUN — Generated {report_path} ({mime}), total={len(all_rows)}, phone={phone_total}, social_only={soc_total}")
        return

    ok = send_telegram_document(AB_BOT_TOKEN, AB_CHAT_ID, report_path, mime, caption)
    print(f"📤 PDF ONLY sent to private Telegram: {'✅ YES' if ok else '❌ NO'}")
    if ok:
        db["last_pdf_date"] = today


# --- JOB 2: UNIQUE EDUCATIONAL CHANNEL POST WITH GENERATED RELATED PHOTO! ---
def run_channel_educational_post(db):
    if not AB_CHANNEL_ID:
        print("ℹ️ AB_CHANNEL_ID not set — skipping channel post.")
        return

    body, post_hash, curated_idx = pick_unique_channel_post(db)
    if not body:
        print("ℹ️ All 30 curated posts already published! Add NVIDIA_API_KEY or GEMINI_API_KEY secret for infinite fresh AI posts.")
        return

    full_post = (
        f"{body}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🌐 {AGENCY_INFO['website']}\n\n"
        f"📞 {AGENCY_INFO['phones']}\n"
        f"✈️ {AGENCY_INFO['telegram']}\n\n"
        f"#ABWebsiteDesigning #WebDesignEthiopia #AddisAbabaBusiness #አዲስአበባ"
    )

    image_prompt = build_image_prompt(body, post_idx=curated_idx)
    print(f"🖼️ Image prompt: {image_prompt[:140]}...")
    img_path, img_mime = generate_post_image(image_prompt, seed_key=post_hash)

    ok = False
    if img_path and img_mime:
        if len(full_post) <= 1020:
            ok = send_telegram_photo(AB_BOT_TOKEN, AB_CHANNEL_ID, img_path, img_mime, caption=full_post)
            print(f"📣 Channel photo+post ({post_hash}): {'✅ POSTED' if ok else '❌ FAILED'}")
        else:
            # Rare safety branch for unusually long AI-generated post
            ok_img = send_telegram_photo(AB_BOT_TOKEN, AB_CHANNEL_ID, img_path, img_mime, caption=body.splitlines()[0][:200])
            ok_txt = send_telegram_text(AB_BOT_TOKEN, AB_CHANNEL_ID, full_post)
            ok = ok_img and ok_txt
            print(f"📣 Channel photo + follow-up text ({post_hash}): {'✅ POSTED' if ok else '❌ FAILED'}")
        try:
            os.remove(img_path)
        except Exception:
            pass
    else:
        print("⚠️ All image generators unavailable — falling back to text-only post so daily schedule never misses.")
        ok = send_telegram_text(AB_BOT_TOKEN, AB_CHANNEL_ID, full_post)
        print(f"📣 Channel text-only fallback ({post_hash}): {'✅ POSTED' if ok else '❌ FAILED'}")

    if ok:
        db.setdefault("used_post_hashes", []).append(post_hash)
        db["post_index"] = len(db["used_post_hashes"])
        db["last_post_date"] = now_eat().strftime("%Y-%m-%d")


def main():
    dry_run = "--dry-run-leads" in sys.argv
    if not dry_run and (not AB_BOT_TOKEN or not AB_CHAT_ID):
        print("⚠️ AB_BOT_TOKEN and AB_CHAT_ID secrets are required!")
        sys.exit(1)

    db = load_db()
    print(f"🚀 AB Cloud Daily Engine v3.0 started ({now_eat().strftime('%Y-%m-%d %H:%M EAT')})")
    run_pdf_leads_job(db, dry_run=dry_run)
    if not dry_run:
        run_channel_educational_post(db)
        save_db(db)
    print("✅ Done!")


if __name__ == "__main__":
    main()
