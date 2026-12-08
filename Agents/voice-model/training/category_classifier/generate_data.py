"""Generate synthetic training sentences for an expense-category classifier.

EXPERIMENT ONLY. Every sentence is built from hand-written item lists and templates, so the classifier learns
this file's phrasing, not real users'. fresh_test.tsv was written and hashed BEFORE this file.

    python generate_data.py [--strict] [--n 3000] [--seed 7] > train.tsv

--strict drops every item that appears word-for-word in fresh_test.tsv, so the test only measures items the
classifier never saw (a pessimistic bound; the default is an optimistic one).
"""
from __future__ import annotations

import argparse
import random
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- items per category
# ar: Egyptian Arabic, en: English, fr: Franco-Arabic (Arabic in Latin letters)
ITEMS: dict[str, dict[str, list[str]]] = {
    "food_dining": {
        "ar": ["كبدة", "سجق", "حواوشي", "فطير", "فطير مشلتت", "كفتة", "ريش", "مشويات", "حمام محشي", "ممبار",
               "طاجن", "فتة", "سوشي", "كريب", "وافل", "بسبوسة", "كنافة", "قطايف", "سحلب", "رز بلبن", "ام علي",
               "فرخة مشوية", "سمك مشوي من المطعم", "بيتزا", "شاورما", "كشري", "فول وطعمية", "ساندوتشات", "وجبة",
               "قهوة", "نسكافيه", "شاي بلبن", "عصير قصب", "سموذي", "دونتس", "حاجة ساقعة", "سحور بره", "سحور",
               "اكلة بره", "عشا بره", "غدا مع الشغل", "فطار عربية فول", "كبدة اسكندراني", "برياني", "نودلز",
               "تشيكن رانش", "ستيك", "مكرونة بشاميل من المحل", "طلب دليفري", "اوردر اكل"],
        "en": ["sushi", "biryani", "steak", "noodles", "tacos", "a quick bite", "takeout", "street food",
               "kebab", "grilled chicken", "pasta at a restaurant", "brunch", "a latte", "an iced coffee",
               "smoothie", "waffles", "crepes", "donuts", "ice cream", "dinner out", "lunch with colleagues",
               "breakfast sandwich", "pizza delivery", "food delivery", "a burger meal", "shawarma wrap",
               "hot chocolate", "fried chicken", "seafood dinner", "a dessert"],
        "fr": ["kebda", "sogo2", "7awawshy", "fetir", "kofta", "koshary", "ta3meya", "shawerma", "sushi",
               "crepe", "ahwa", "sa7lab", "basbousa", "konafa", "ghada bara", "3asha bara", "so7oor"],
    },
    "groceries": {
        "ar": ["موز", "برتقال", "تفاح", "عنب", "بطيخ", "خيار", "بطاطس", "بصل", "توم", "فلفل", "ليمون",
               "زبادي", "زبدة", "سمنة", "جبنة رومي", "بيض", "عيش", "لبن", "رز", "مكرونة", "سكر", "شاي العروسة",
               "زيت", "عدس", "فول ناشف", "فاصوليا", "تونة", "سردين", "مسحوق غسيل", "صابون", "كلور", "منظف",
               "مناديل", "ورق تواليت", "مية معدنية", "كرتونة مية", "فراخ", "لحمة", "سمك من السوق", "جمبري نيء",
               "خضار", "فاكهة", "طلبات البيت", "حاجات البيت", "بقالة", "عطارة", "توابل", "دقيق", "عسل", "مربى",
               "جبنة قريش", "لانشون", "حفاضات", "سائل اطباق"],
        "en": ["bananas", "oranges", "apples", "potatoes", "onions", "tomatoes", "yogurt", "butter", "eggs",
               "bread", "milk", "rice", "pasta", "flour", "sugar", "cooking oil", "lentils", "tuna cans",
               "detergent", "dish soap", "toilet paper", "tissues", "bottled water", "chicken breasts",
               "minced meat", "fresh fish", "vegetables", "fruit", "groceries for the house", "weekly groceries",
               "cleaning supplies", "diapers", "spices", "honey", "cheese"],
        "fr": ["moz", "bortoan", "tofa7", "batates", "basal", "zabady", "zebda", "beid", "3esh", "laban",
               "roz", "makarona", "zeit", "3ads", "tuna", "mas7oo2 ghasil", "saboon", "mayya ma3daneya",
               "khodar", "fakha", "ferakh", "la7ma", "samak"],
    },
    "transport": {
        "ar": ["تاكسي", "اوبر", "مواصلات", "ميكروباص", "توكتوك", "اتوبيس", "مترو", "سرفيس", "الكمسري",
               "كارتة الطريق", "رسوم الكوبري", "الكارتة", "المعدية", "حنطور", "سكوتر", "عجلة ايجار", "ركنة",
               "باركينج", "السواق", "مشوار", "توصيلة", "الاجرة", "تذكرة المونوريل", "اتوبيس النقل العام",
               "كريم", "الطريق الدائري", "ونش للعربية", "غسيل العربية", "تغيير زيت العربية", "كاوتش العربية"],
        "en": ["taxi", "an uber", "a careem ride", "the bus", "the metro", "a microbus", "a tuk tuk",
               "the ferry", "a toll", "the toll road", "parking", "the driver", "a ride to work", "a scooter",
               "bike rental", "the monorail", "train ticket to work", "car wash", "oil change", "new tires",
               "a tow truck"],
        "fr": ["taxi", "mwaslat", "microbas", "toktok", "otobis", "metro", "servis", "moshwar", "careem",
               "uber", "karta", "el ma3deya"],
    },
    "fuel": {
        "ar": ["بنزين", "بنزين ٩٢", "بنزين ٩٥", "بنزين ٨٠", "سولار", "تفويل العربية", "التانك", "لتر بنزين",
               "بنزين للموتوسيكل", "المحطة", "محطة البنزين", "غاز للعربية", "بنزين العربية", "تفويلة"],
        "en": ["gas for the car", "petrol", "diesel", "a full tank", "fuel", "95 octane", "92 octane",
               "liters of petrol", "the gas station", "gas for the motorbike", "filling up"],
        "fr": ["banzeen", "benzine 92", "benzin", "solar", "tank", "el ma7atta"],
    },
    "shopping": {
        "ar": ["بلوفر", "جاكيت", "بنطلون", "قميص", "تيشيرت", "جزمة", "شبشب", "كوتشي", "شنطة", "محفظة",
               "حزام", "نضارة شمس", "ساعة يد", "شراب", "كوفية", "طاقية", "فستان", "عباية", "بيجامة", "هدوم",
               "طقم سرير", "ملايات", "فوط", "ستاير", "سجادة", "حلل", "طقم اطباق", "كوبايات", "ادوات مطبخ",
               "لعب", "اكسسوارات", "سلسلة", "خاتم", "هدوم العيد", "شنطة سفر", "مخدات"],
        "en": ["a sweater", "a jacket", "jeans", "a shirt", "sneakers", "slippers", "a wallet", "a belt",
               "sunglasses", "a watch", "socks", "a scarf", "a dress", "pajamas", "clothes", "bed sheets",
               "towels", "curtains", "a rug", "pots and pans", "a dinner set", "kitchen tools", "a backpack",
               "jewelry", "a suitcase", "pillows"],
        "fr": ["hdoom", "lebs", "gazma", "shebsheb", "shanta", "bantalon", "amees", "t-shirt", "kotshy"],
    },
    "electronics": {
        "ar": ["فلاشة", "هارد", "هارد خارجي", "ريموت", "مروحة", "غسالة", "تلاجة", "ميكروويف", "خلاط", "مكواة",
               "سخان كهربا", "تكييف", "شاشة", "موبايل", "شاحن", "سماعات", "سماعات بلوتوث", "لابتوب", "ماوس",
               "كيبورد", "باور بانك", "كابل", "جراب موبايل", "اسكرينة", "ساعة سمارت", "تابلت", "بطاريات",
               "لمبة", "طابعة", "مكنسة كهربا", "بوتاجاز", "دفاية"],
        "en": ["a flash drive", "an external hard drive", "a remote", "a fan", "a washing machine", "a fridge",
               "a microwave", "a blender", "an iron", "a heater", "an air conditioner", "a TV", "a phone",
               "a charger", "earbuds", "bluetooth headphones", "a laptop", "a mouse", "a keyboard",
               "a power bank", "a phone case", "a screen protector", "a smartwatch", "a tablet", "batteries",
               "a printer", "a vacuum cleaner"],
        "fr": ["flasha", "hard", "remote", "marwa7a", "ghassala", "tallaga", "sha7en", "sama3at", "labtop",
               "mobile"],
    },
    "bills_utilities": {
        "ar": ["فاتورة الكهربا", "فاتورة المية", "فاتورة الغاز", "حساب المية", "النور", "الكهربا", "عداد الكهربا",
               "كارت الكهربا", "الزبالة", "رسوم النظافة", "الصرف الصحي", "قسط الغاز", "عداد الغاز",
               "قراية العداد", "عداد المية", "شحن الكهربا"],
        "en": ["the electricity bill", "the water bill", "the gas bill", "electricity", "the power bill",
               "garbage collection", "the sewage fee", "the gas meter", "the water meter",
               "the electricity meter", "utilities"],
        "fr": ["kahraba", "fatoret el mayya", "fatoret el ghaz", "el nour", "el zebala", "3addad el kahraba"],
    },
    "mobile_internet": {
        "ar": ["كارت شحن", "رصيد", "باقة النت", "الباقة", "خط جديد", "شريحة", "الادسل", "النت", "الراوتر",
               "فاتورة الموبايل", "دقايق", "ميجات", "باقة فودافون", "باقة اورانج", "الفايبر", "نت البيت",
               "تجديد الباقة", "فكة"],
        "en": ["mobile credit", "top up", "a data bundle", "a 4G bundle", "a new SIM", "my line",
               "home internet", "the ADSL", "the router", "the phone bill", "minutes", "the fiber line",
               "internet package", "the mobile bill"],
        "fr": ["rased", "kart sha7n", "ba2a", "net", "khat gedid", "el adsl", "do2ayeq"],
    },
    "health": {
        "ar": ["دكتور", "كشف", "دوا", "روشتة", "صيدلية", "تحاليل", "صورة دم", "اشعة", "سونار", "رنين",
               "جلسة علاج طبيعي", "علاج طبيعي", "بنادول", "مضاد حيوي", "فيتامينات", "قطرة", "نضارة نظر",
               "عدسات", "تطعيم", "حقنة", "محلول", "الممرضة", "المعمل", "دكتور سنان", "حشو ضرس", "تنضيف سنان",
               "عملية", "المستشفى", "جبيرة", "سماعة طبية"],
        "en": ["the doctor", "a checkup", "medicine", "the pharmacy", "blood tests", "an x-ray",
               "an ultrasound", "an MRI", "physiotherapy", "painkillers", "antibiotics", "vitamins",
               "eye drops", "prescription glasses", "contact lenses", "a vaccine", "a nurse", "the lab",
               "the dentist", "a teeth cleaning", "a filling", "surgery", "the hospital", "the eye doctor"],
        "fr": ["doktor", "kashf", "dawa", "saydaleya", "ta7alil", "ash3a", "sonar", "nadara nazar"],
    },
    "education": {
        "ar": ["المدرس الخصوصي", "درس خصوصي", "دروس", "السنتر", "ملازم", "مذكرات", "كتب", "كشاكيل",
               "ادوات مدرسية", "مصاريف المدرسة", "مصاريف الجامعة", "رسوم الكلية", "الحضانة", "مجموعة تقوية",
               "امتحان", "امتحان التوفل", "كورس انجليزي", "كورس اونلاين", "شهادة", "اقلام والوان", "زي المدرسة",
               "باص المدرسة", "رسوم التقديم"],
        "en": ["a private tutor", "tutoring", "lessons", "textbooks", "notebooks", "school supplies",
               "school fees", "university fees", "tuition", "nursery fees", "an exam fee", "exam registration",
               "the IELTS", "an online course", "an English course", "pens and pencils", "a certification",
               "kindergarten", "the school bus"],
        "fr": ["dars", "doroos", "el center", "mozakrat", "kotob", "masareef el madrasa", "kors"],
    },
    "entertainment": {
        "ar": ["سينما", "فيلم", "ملاهي", "بلياردو", "بولينج", "كارتينج", "بلايستيشن", "ماتش", "حفلة",
               "مسرح", "سيرك", "حديقة الحيوان", "متحف", "ملعب كورة", "خروجة", "رحلة نيلية", "اسكيب روم",
               "جيمز", "شيشة", "كافيه العاب", "تذكرة حفلة", "اكوا بارك", "بينتبول"],
        "en": ["the cinema", "a movie", "an amusement park", "billiards", "bowling", "karting",
               "playstation", "a football match", "a concert", "the theater", "the circus", "the zoo",
               "a museum", "a football pitch", "an escape room", "a game", "an aqua park", "paintball",
               "an outing with friends"],
        "fr": ["cinema", "film", "malahy", "playstation", "match", "5aroga", "bowling"],
    },
    "subscriptions": {
        "ar": ["نتفليكس", "شاهد", "اشتراك", "اشتراك شهري", "اشتراك سنوي", "تجديد الاشتراك", "سبوتيفاي",
               "انغامي", "يوتيوب بريميوم", "اشتراك المجلة", "الانتي فيروس", "اشتراك التطبيق", "اي كلاود",
               "مساحة جوجل", "شات جي بي تي", "اشتراك الجريدة"],
        "en": ["netflix", "spotify", "a subscription", "the monthly plan", "the yearly plan", "a renewal",
               "icloud", "google one", "apple music", "youtube premium", "canva pro", "microsoft 365",
               "an app subscription", "chatgpt plus", "a magazine subscription", "antivirus renewal",
               "the vpn", "xbox game pass", "adobe"],
        "fr": ["eshterak", "netflix", "shahid", "spotify", "tagdeed el eshterak"],
    },
    "housing": {
        "ar": ["الايجار", "ايجار الشقة", "مقدم الشقة", "النجار", "السباك", "الكهربائي", "النقاش", "دهان الشقة",
               "سيراميك", "تصليح الحنفية", "صيانة التكييف", "صيانة", "مصاريف العمارة", "البواب", "اثاث",
               "كنبة", "سرير", "دولاب", "ترابيزة", "تصليح السخان", "الاسانسير", "تشطيب", "الحداد",
               "زجاج الشباك", "قفل الباب"],
        "en": ["the rent", "the landlord", "a plumber", "an electrician", "a carpenter", "painting the flat",
               "tiles", "fixing the tap", "maintenance", "building fees", "the doorman", "furniture", "a sofa",
               "a bed", "a wardrobe", "a table", "fixing the water heater", "the elevator", "renovation",
               "a new lock"],
        "fr": ["igar", "el sha2a", "sabbak", "na22ash", "naggar", "sayana", "el bawab"],
    },
    "personal_care": {
        "ar": ["حلاقة", "الحلاق", "حلقت", "قص شعر", "كوافير", "مانيكير", "باديكير", "حواجب", "بروتين للشعر",
               "صبغة شعر", "ساونا", "جاكوزي", "مساج", "سبا", "مزيل عرق", "برفان", "كريم", "شامبو",
               "معجون سنان", "فرشة سنان", "واقي شمس", "ميكب", "موس حلاقة", "سكين كير", "بلسم", "جيم"],
        "en": ["a haircut", "the barber", "a manicure", "a pedicure", "eyebrows", "hair dye",
               "a keratin treatment", "a sauna", "a massage", "the spa", "deodorant", "perfume", "lotion",
               "shampoo", "toothpaste", "a toothbrush", "sunscreen", "makeup", "razors", "skincare",
               "conditioner", "the gym"],
        "fr": ["7ela2a", "el 7alla2", "kwafeer", "parfan", "shampoo", "manicure"],
    },
    "gifts_donations": {
        "ar": ["هدية", "عيدية", "نقطة الفرح", "تبرع", "صدقة", "زكاة", "ورد", "بوكيه ورد", "هدية عيد ميلاد",
               "الجامع", "الكنيسة", "دار الايتام", "جمعية خيرية", "شحات", "افطار صايم", "كرتونة رمضان",
               "هدية جواز", "هدية نجاح", "لعبة هدية", "مستشفى ٥٧٣٥٧", "بنك الطعام"],
        "en": ["a gift", "a present", "a donation", "charity", "zakat", "flowers", "a birthday gift",
               "a wedding gift", "the mosque", "the church", "the orphanage", "a beggar", "a graduation gift",
               "a toy as a gift", "the food bank"],
        "fr": ["hedeya", "3edeya", "no2ta", "tabaro3", "sada2a", "ward"],
    },
    "travel": {
        "ar": ["تذكرة طيارة", "طيران", "فندق", "شاليه", "حجز الفندق", "رحلة", "رحلة الغردقة", "الساحل",
               "شرم", "دهب", "العين السخنة", "اسوان", "الاقصر", "سيوة", "الفيوم", "فيزا السفارة", "تأشيرة",
               "باسبور", "تأمين سفر", "مرشد سياحي", "كروز نيلي", "تذكرة القطر لاسوان", "اتوبيس سفر",
               "مصيف", "كامب"],
        "en": ["a flight", "a plane ticket", "a hotel", "a chalet", "a trip", "a beach trip", "the visa",
               "a passport", "travel insurance", "a tour guide", "a nile cruise", "a train to Aswan",
               "a resort", "camping", "a vacation", "an airbnb", "a booking in Luxor", "the embassy fees"],
        "fr": ["safar", "tayara", "fondo2", "rehla", "el sa7el", "chalet"],
    },
    "income": {
        "ar": ["المرتب", "مرتب الشهر", "مكافأة", "بونص", "عمولة", "الشغل الاضافي", "شغل فريلانس", "العميل",
               "بيعة", "بيع التليفون القديم", "ايجار الشقة اللي مأجرها", "مصروف من بابا", "المسابقة",
               "الجمعية", "ارباح", "تحويل من الشغل", "اوفر تايم"],
        "en": ["my salary", "a bonus", "a commission", "overtime", "freelance work", "a client",
               "selling my old phone", "rental income", "pocket money", "a prize", "dividends",
               "a side job", "a refund"],
        "fr": ["mortab", "bonus", "3omola", "freelance", "el gam3eya"],
    },
    "other": {
        "ar": ["غرامة", "غرامة مرور", "سلفة", "مصاريف متفرقة", "حاجات", "حاجة", "مخالفة", "رسوم بنك",
               "مصاريف تحويل", "قسط", "دين", "توثيق ورق", "استخراج بطاقة"],
        "en": ["a fine", "a traffic ticket", "a loan to a friend", "misc stuff", "random things",
               "bank fees", "transfer fees", "a debt", "paperwork", "an ID renewal"],
        "fr": ["7agat", "masarif", "gharama", "solfa"],
    },
}

# ---------------------------------------------------------------- templates
AR_BUY = ["جبت", "اشتريت", "خدت", "اخدت"]
AR_PAY = ["دفعت", "ادفعت", "صرفت", "حاسبت"]
AR_DATE = ["", "", "", "النهارده", "امبارح", "الصبح", "بالليل", "اول امبارح", "يوم الخميس", "من شوية"]
AR_FILL = ["", "", "", "يا عم", "والله", "بس", "تقريبا"]
EN_DATE = ["", "", "", "today", "yesterday", "this morning", "last night", "on Friday"]
FR_DATE = ["", "", "", "el naharda", "embare7", "el sob7"]
AR_CUR = ["جنيه", "جنية", "ج", "", "", "EGP"]
EN_CUR = ["pounds", "EGP", "LE", "", ""]

AR_TEMPLATES = [
    "{verb} {item} ب{amt}", "{verb} {item} ب{amt} {cur}", "{pay} {amt} {cur} {item}", "{pay} {amt} {cur} على {item}",
    "{pay} {amt} {cur} في {item}", "{pay} {amt} {cur} لل{item_bare}", "{item} {amt} {cur}", "{item} ب{amt}",
    "{date} {verb} {item} ب{amt}", "{pay} تمن {item} {amt}", "{item} كلفني {amt} {cur}", "صرفت على {item} {amt}",
    "{fill} {verb} {item} {date} ب{amt} {cur}", "{pay} {amt} عشان {item}",
]
EN_TEMPLATES = [
    "paid {amt} {cur} for {item}", "bought {item} for {amt}", "{item} {amt}", "{item} {amt} {cur}",
    "spent {amt} on {item}", "{date} {item} cost me {amt}", "got {item} {date} for {amt} {cur}",
    "{amt} {cur} on {item}", "paid for {item} {amt}", "{item} was {amt} {cur} {date}",
]
FR_TEMPLATES = ["dafa3t {amt} {item}", "gebt {item} b {amt}", "{item} {amt} geneh", "{date} dafa3t {amt} 3ala {item}"]
INCOME_AR = ["قبضت {amt} {item}", "جالي {amt} {cur} من {item}", "اخدت {amt} من {item}", "{item} {amt} {cur}",
             "دخلي {amt} من {item}", "حولولي {amt} {item}", "كسبت {amt} من {item}"]
INCOME_EN = ["got {amt} from {item}", "received {amt} {cur} for {item}", "{item} paid me {amt}",
             "earned {amt} from {item}", "{item} {amt} {cur} came in"]

AR_WORDS = ["خمسة", "عشرة", "عشرين", "خمسين", "مية", "ميتين", "تلتمية", "خمسمية", "الف", "الفين",
            "مية وخمسين", "تلاتين", "اربعين", "ستين", "سبعين"]
_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def amount(rng: random.Random, arabic: bool) -> str:
    n = rng.choice([rng.randint(5, 99), rng.randint(100, 999), rng.randint(1000, 20000)])
    n = n if rng.random() < 0.6 else round(n, -1) or 10
    if arabic and rng.random() < 0.25:
        return rng.choice(AR_WORDS)
    s = str(n)
    return s.translate(_INDIC) if arabic and rng.random() < 0.4 else s


# Speech-recognizer style noise on Arabic letters.
_NOISE = [("ة", "ه"), ("أ", "ا"), ("إ", "ا"), ("ى", "ي"), ("ض", "د"), ("ظ", "ز")]


def noisy(s: str, rng: random.Random) -> str:
    for a, b in _NOISE:
        if a in s and rng.random() < 0.3:
            s = s.replace(a, b)
    return s


def sentence(cat: str, rng: random.Random, items: dict[str, list[str]]) -> str:
    lang = rng.choices(["ar", "en", "fr", "mix"], weights=[55, 30, 7, 8])[0]
    if lang == "fr" and not items.get("fr"):
        lang = "ar"
    if lang == "mix":  # Arabic sentence with an English item ("دفعت 200 على sushi")
        item = rng.choice(items["en"])
        item = re.sub(r"^(a|an|the|my) ", "", item)
        lang = "ar"
    else:
        item = rng.choice(items[lang])
    if lang == "ar":
        tpl = rng.choice(INCOME_AR if cat == "income" else AR_TEMPLATES)
        bare = item[2:] if item.startswith("ال") else item
        s = tpl.format(verb=rng.choice(AR_BUY), pay=rng.choice(AR_PAY), item=item, item_bare=bare,
                       amt=amount(rng, True), cur=rng.choice(AR_CUR), date=rng.choice(AR_DATE),
                       fill=rng.choice(AR_FILL))
        s = noisy(s, rng)
    elif lang == "en":
        tpl = rng.choice(INCOME_EN if cat == "income" else EN_TEMPLATES)
        s = tpl.format(item=item, amt=amount(rng, False), cur=rng.choice(EN_CUR), date=rng.choice(EN_DATE))
        if rng.random() < 0.5:
            s = s.lower()
    else:
        s = rng.choice(FR_TEMPLATES).format(item=item, amt=amount(rng, False), date=rng.choice(FR_DATE))
    return " ".join(s.split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000, help="sentences in total (spread evenly over categories)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--strict", action="store_true", help="drop items that appear in fresh_test.tsv")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    items = ITEMS
    if args.strict:
        test = Path(__file__).with_name("fresh_test.tsv").read_text(encoding="utf-8").lower()
        items = {c: {k: [i for i in v if i.lower() not in test] for k, v in d.items()} for c, d in ITEMS.items()}
        dropped = sum(len(v) for d in ITEMS.values() for v in d.values()) - sum(
            len(v) for d in items.values() for v in d.values())
        print(f"strict: dropped {dropped} items that appear in fresh_test.tsv", file=sys.stderr)
    per = args.n // len(items)
    seen: set[str] = set()
    for cat, d in items.items():
        made, tries = 0, 0
        while made < per and tries < per * 20:
            tries += 1
            s = sentence(cat, rng, d)
            if s not in seen:
                seen.add(s)
                made += 1
                print(f"{cat}\t{s}")


if __name__ == "__main__":
    main()
