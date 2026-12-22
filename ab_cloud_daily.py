import os
import sys
import json
import html
import time
import ssl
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
# AB WEBSITE DESIGNING & MANAGEMENT — CLOUD DAILY ENGINE v2.0
# Features:
#   - Clean footer spacing (Website | Phone+Telegram | Hashtags)
#   - Starting price updated everywhere to 10,500 ETB (10,500 / 15,000 / 20,000)
#   - 30 unique educational posts + SHA-256 anti-duplicate lock (NEVER repeats!)
#   - Optional infinite fresh posts via free NVIDIA_API_KEY or GEMINI_API_KEY
#   - Sends ONLY 1 clean Amharic PDF lead report to your private chat (no spam!)
#   - Exact Telegram HTTP error logging for fast debugging
# Zero external pip packages! Secrets strictly from GitHub Secrets / Env Vars.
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
NVIDIA_API_KEY = os.environ.get("NVIDIA_API_KEY", "").strip()   # Optional (free from build.nvidia.com)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()   # Optional
LEADS_PER_NICHE = int(os.environ.get("LEADS_PER_NICHE", "3"))

ADDIS_OVERPASS_BBOX = "8.90,38.68,9.08,38.87"
ADDIS_NOMINATIM_VIEWBOX = "38.68,8.90,38.87,9.08"
APP_UA = "ABWebDailyEngine/2.0 (+https://ab-website-designing.netlify.app/)"

OVERPASS_ENDPOINTS = [
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

NICHE_QUERIES = {
    "1": ("Clinics & Dental", "ክሊኒኮችና የጥርስ ህክምና", '["amenity"~"clinic|dentist|hospital|doctors"]', ["clinic Addis Ababa", "dental Addis Ababa"]),
    "2": ("Hotels & Guest Houses", "ሆቴሎችና ጌስት ሃውሶች", '["tourism"~"hotel|guest_house|apartment"]', ["hotel Addis Ababa", "guest house Addis Ababa"]),
    "3": ("Cafes & Restaurants", "ካፌዎችና ሬስቶራንቶች", '["amenity"~"cafe|restaurant"]', ["restaurant Addis Ababa", "cafe Addis Ababa"]),
    "4": ("Car Rental", "የመኪና ኪራይ", '["amenity"="car_rental"]', ["car rental Addis Ababa"]),
    "5": ("Shops & Hardware", "ሱቆችና ማከፋፈያዎች", '["shop"~"clothes|shoes|electronics|furniture|hardware|cosmetics|beauty"]', ["boutique Addis Ababa", "electronics Addis Ababa"]),
    "6": ("Schools & Training", "ትምህርት ቤቶችና ማሰልጠኛዎች", '["amenity"~"school|college|language_school"]', ["school Addis Ababa", "college Addis Ababa"]),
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


# --- OSM LEAD COLLECTION ---
def fetch_via_overpass(tag_filter):
    query = (
        f"[out:json][timeout:25];"
        f"(node{tag_filter}[\"name\"]({ADDIS_OVERPASS_BBOX});"
        f"way{tag_filter}[\"name\"]({ADDIS_OVERPASS_BBOX}););"
        f"out center 80;"
    )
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
            with urllib.request.urlopen(req, timeout=22) as resp:
                raw = resp.read().decode("utf-8", errors="ignore").strip()
                if not raw.startswith("{"):
                    continue
                return json.loads(raw).get("elements", [])
        except Exception as e:
            print(f"⚠️ Overpass skipped ({endpoint}): {e}")
    return []


def fetch_via_nominatim(search_terms):
    headers = {"User-Agent": APP_UA, "Accept": "application/json", "Connection": "close"}
    normalized = []
    seen = set()
    for term in search_terms:
        params = urllib.parse.urlencode({
            "q": term, "format": "json", "limit": "40", "countrycodes": "et",
            "viewbox": ADDIS_NOMINATIM_VIEWBOX, "bounded": "1",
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
                    normalized.append({
                        "type": it.get("osm_type", "n"),
                        "id": it.get("osm_id", it.get("place_id")),
                        "lat": float(it["lat"]) if it.get("lat") else None,
                        "lon": float(it["lon"]) if it.get("lon") else None,
                        "tags": {
                            "name": it.get("name") or it.get("display_name", "").split(",")[0].strip(),
                            "phone": ext.get("phone") or ext.get("contact:phone") or ext.get("mobile") or "",
                            "website": ext.get("website") or ext.get("contact:website") or ext.get("url") or "",
                            "addr:suburb": addr.get("suburb") or addr.get("neighbourhood") or addr.get("road") or "Addis Ababa",
                        },
                    })
        except Exception as e:
            print(f"⚠️ Nominatim skipped ({term}): {e}")
        time.sleep(1.5)
    return normalized


def fetch_businesses(tag_filter, search_terms):
    els = fetch_via_overpass(tag_filter)
    return els if els else fetch_via_nominatim(search_terms)


def normalize_url(raw_url):
    u = raw_url.strip()
    if not u:
        return ""
    return u if u.startswith(("http://", "https://")) else "https://" + u


def audit_website(raw_url):
    if not raw_url:
        return {
            "grade": "HOT_NO_WEBSITE",
            "badge": "🔥 HOT — ዌብሳይት የለም",
            "summary": "OpenStreetMap ላይ ዌብሳይት የለም (ከመደወልዎ በፊት Google ላይ በ5 ሰከንድ ያረጋግጡ)",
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


def build_message(name, niche_am, audit):
    sp = AGENCY_INFO["start_price"]
    if audit["grade"] == "HOT_NO_WEBSITE":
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
    pills = "".join(f'<span class="pill">{html.escape(s)}</span>' for s in niche_summary)

    cards = []
    for idx, r in enumerate(rows, 1):
        badge_cls = "badge-hot" if r["Lead_Grade"] == "HOT_NO_WEBSITE" else "badge-warm"
        raw_phone = r["Phone"]
        clean_tel = "".join(ch for ch in raw_phone if ch.isdigit() or ch == "+")
        phone_html = f'<a href="tel:{html.escape(clean_tel)}">{html.escape(raw_phone)}</a>' if len(clean_tel) >= 9 else html.escape(raw_phone)
        maps_html = f'<a href="{html.escape(r["Maps_Link"])}" target="_blank">🗺️ Google Maps ክፈት</a>' if r["Maps_Link"] else "—"
        web_html = f'<a href="{html.escape(normalize_url(r["OSM_Website"]))}" target="_blank">{html.escape(r["OSM_Website"])}</a>' if r["OSM_Website"] != "የለም" else "የለም"
        msg_html = html.escape(r["Outreach_Message"]).replace("\n", "<br>")

        cards.append(f"""
        <div class="lead-card">
          <div class="card-top">
            <div class="lead-title">
              <span class="num">#{idx}</span>
              <div>
                <div class="name">{html.escape(r['Name'])}</div>
                <div class="niche">{html.escape(r['Niche_AM'])} • {html.escape(r['Niche'])}</div>
              </div>
            </div>
            <span class="badge {badge_cls}">{html.escape(r['Badge'])}</span>
          </div>
          <div class="meta-grid">
            <div><strong>📞 ስልክ፦</strong> {phone_html}</div>
            <div><strong>📍 አድራሻ፦</strong> {html.escape(r['Address'])}</div>
            <div><strong>🌐 ዌብሳይት፦</strong> {web_html}</div>
            <div><strong>🗺️ ካርታ፦</strong> {maps_html}</div>
          </div>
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
    .stats {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .stat-box {{ background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.18); border-radius: 8px; padding: 6px 12px; font-size: 11.5px; }}
    .stat-box b {{ color: #fbbf24; font-size: 13.5px; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }}
    .pill {{ background: #e2e8f0; color: #1e293b; padding: 3px 9px; border-radius: 16px; font-size: 10px; font-weight: 600; }}
    .note {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 7px 11px; border-radius: 6px; font-size: 10.5px; margin-bottom: 12px; color: #78350f; }}
    .lead-card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; page-break-inside: avoid; break-inside: avoid; }}
    .card-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; border-bottom: 1px solid #e2e8f0; padding-bottom: 7px; margin-bottom: 8px; }}
    .lead-title {{ display: flex; align-items: center; gap: 9px; }}
    .num {{ background: #0f172a; color: #fbbf24; font-weight: bold; padding: 3px 8px; border-radius: 6px; font-size: 11.5px; }}
    .name {{ font-size: 13.5px; font-weight: 700; }}
    .niche {{ font-size: 10px; color: #475569; }}
    .badge {{ padding: 3px 9px; border-radius: 16px; font-size: 9.8px; font-weight: 700; white-space: nowrap; }}
    .badge-hot {{ background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }}
    .badge-warm {{ background: #ffedd5; color: #9a3412; border: 1px solid #fdba74; }}
    .meta-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 5px 12px; font-size: 10.8px; margin-bottom: 7px; }}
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
    <div class="sub">ቀን፦ {html.escape(today)} | አዲስ አበባ | መነሻ ዋጋ፦ {AGENCY_INFO['start_price']} ብር | {html.escape(AGENCY_INFO['phones'])}</div>
    <div class="stats">
      <div class="stat-box">ጠቅላላ አዳዲስ፦ <b>{len(rows)}</b></div>
      <div class="stat-box">🔥 ዌብሳይት የሌላቸው (HOT)፦ <b>{hot_count}</b></div>
      <div class="stat-box">🛠️ እድሳት የሚፈልጉ (WARM)፦ <b>{warm_count}</b></div>
    </div>
  </div>
  <div class="pills">{pills}</div>
  <div class="note"><strong>💡 የ5 ሰከንድ ማረጋገጫ፦</strong> ከመደወልዎ በፊት የድርጅቱን ስም Google ላይ ፈትሸው ዌብሳይት አለመኖሩን ያረጋግጡ።</div>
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
    """Guarantees ZERO repeated posts using SHA-256 hash tracking!"""
    used = set(db.get("used_post_hashes", []))

    # 1. Pick the next never-used post from the 30 curated posts
    for body in EDUCATIONAL_POSTS:
        h = text_hash(body)
        if h not in used:
            return body, h

    # 2. All 30 curated posts used -> generate a brand-new unique post via free AI API if configured!
    ai_body = generate_fresh_ai_post(db)
    if ai_body:
        h = text_hash(ai_body)
        if h not in used:
            return ai_body, h

    return None, None


# --- JOB 1: PDF LEAD REPORT ONLY (ZERO CLUTTER!) ---
def run_pdf_leads_job(db):
    today = now_eat().strftime("%Y-%m-%d")
    leads_dict = db.setdefault("leads", {})
    all_rows = []
    niche_summary = []

    for nk, (en, am, tag_filter, search_terms) in NICHE_QUERIES.items():
        print(f"🔎 [{nk}] {en}...")
        try:
            elements = fetch_businesses(tag_filter, search_terms)
            added = 0
            for require_contact in (True, False):
                if added >= LEADS_PER_NICHE:
                    break
                for el in elements:
                    if added >= LEADS_PER_NICHE:
                        break
                    oid = f"{el.get('type', 'n')}_{el.get('id')}"
                    if oid in leads_dict:
                        continue
                    tags = el.get("tags", {})
                    name = (tags.get("name") or "").strip()
                    if not name:
                        continue
                    phone = (tags.get("phone") or tags.get("contact:phone") or tags.get("mobile") or "").strip()
                    raw_web = (tags.get("website") or tags.get("contact:website") or tags.get("url") or "").strip()
                    if require_contact and not phone and not raw_web:
                        continue
                    lat = el.get("lat") or el.get("center", {}).get("lat")
                    lon = el.get("lon") or el.get("center", {}).get("lon")
                    maps_link = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat and lon else ""
                    address = tags.get("addr:street") or tags.get("addr:suburb") or tags.get("addr:city") or "Addis Ababa"

                    audit = audit_website(raw_web)
                    leads_dict[oid] = {"name": name, "niche": en, "date": today, "grade": audit["grade"]}
                    if not audit["needs_help"]:
                        continue
                    all_rows.append({
                        "Date": today, "Name": name, "Niche": en, "Niche_AM": am,
                        "Phone": phone or "Google Maps ላይ ይዩ", "Address": address,
                        "OSM_Website": raw_web or "የለም", "Lead_Grade": audit["grade"],
                        "Badge": audit["badge"], "Audit_Summary": audit["summary"],
                        "Maps_Link": maps_link, "Outreach_Message": build_message(name, am, audit),
                    })
                    added += 1
            niche_summary.append(f"{en}: {added}")
        except Exception as e:
            print(f"   ⚠️ {en} error: {e}")
            niche_summary.append(f"{en}: 0")
        time.sleep(1.5)

    if not all_rows:
        print("ℹ️ No new leads found today.")
        return

    report_path, mime = generate_pdf_report(today, all_rows, niche_summary)
    caption = (
        f"📄 AB የዕለቱ አዳዲስ ደንበኞች PDF ሪፖርት ({today})\n"
        f"ጠቅላላ አዳዲስ፦ {len(all_rows)}\n"
        + " | ".join(niche_summary)
    )
    ok = send_telegram_document(AB_BOT_TOKEN, AB_CHAT_ID, report_path, mime, caption)
    print(f"📤 PDF ONLY sent to private Telegram: {'✅ YES' if ok else '❌ NO'}")
    if ok:
        db["last_pdf_date"] = today


# --- JOB 2: UNIQUE EDUCATIONAL CHANNEL POST (EXACT CLEAN SPACING!) ---
def run_channel_educational_post(db):
    if not AB_CHANNEL_ID:
        print("ℹ️ AB_CHANNEL_ID not set — skipping channel post.")
        return

    body, post_hash = pick_unique_channel_post(db)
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
    ok = send_telegram_text(AB_BOT_TOKEN, AB_CHANNEL_ID, full_post)
    print(f"📣 Channel unique post ({post_hash}): {'✅ POSTED' if ok else '❌ FAILED'}")
    if ok:
        db.setdefault("used_post_hashes", []).append(post_hash)
        db["post_index"] = len(db["used_post_hashes"])
        db["last_post_date"] = now_eat().strftime("%Y-%m-%d")


def main():
    if not AB_BOT_TOKEN or not AB_CHAT_ID:
        print("⚠️ AB_BOT_TOKEN and AB_CHAT_ID secrets are required!")
        sys.exit(1)

    db = load_db()
    print(f"🚀 AB Cloud Daily Engine v2.0 started ({now_eat().strftime('%Y-%m-%d %H:%M EAT')})")
    run_pdf_leads_job(db)
    run_channel_educational_post(db)
    save_db(db)
    print("✅ Done!")


if __name__ == "__main__":
    main()
