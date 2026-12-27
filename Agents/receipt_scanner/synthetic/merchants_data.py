"""Sample merchants, items and prices used to generate synthetic receipts.

``canonical`` is the name the merchant dictionary returns (see
``receipt_pipeline/parsing/merchant.py``). Merchants with ``canonical=None``
are deliberately NOT in the dictionary, to test the header-line heuristic.
Prices are realistic for Egypt in 2025-2026 (EGP) but only approximate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class MerchantProfile:
    name_en: str
    name_ar: str
    canonical: Optional[str]
    kind: str  # supermarket | pharmacy | restaurant | cafe | fuel | telecom | electronics
    branch_en: str
    branch_ar: str


@dataclass(frozen=True)
class ItemProfile:
    name_en: str
    name_ar: str
    price_min: float
    price_max: float
    unit: str = "piece"  # piece | kg | liter


KIND_TO_CATEGORY = {
    "supermarket": "Groceries",
    "pharmacy": "Health & Pharmacy",
    "restaurant": "Dining & Cafes",
    "cafe": "Dining & Cafes",
    "fuel": "Transport & Fuel",
    "telecom": "Utilities & Telecom",
    "electronics": "Shopping & Electronics",
}

MERCHANTS: list[MerchantProfile] = [
    MerchantProfile("Carrefour", "كارفور", "Carrefour", "supermarket", "City Centre Alexandria", "سيتي سنتر الإسكندرية"),
    MerchantProfile("Seoudi Market", "أسواق سعودي", "Seoudi", "supermarket", "Zamalek", "الزمالك"),
    MerchantProfile("Kazyon", "كازيون", "Kazyon", "supermarket", "Smouha", "سموحة"),
    MerchantProfile("Metro Market", "مترو ماركت", "Metro Market", "supermarket", "Nasr City", "مدينة نصر"),
    MerchantProfile("Al Nour Market", "سوبر ماركت النور", None, "supermarket", "Sidi Gaber", "سيدي جابر"),
    MerchantProfile("El Ezaby Pharmacy", "صيدليات العزبي", "El Ezaby Pharmacy", "pharmacy", "Roushdy", "رشدي"),
    MerchantProfile("Seif Pharmacies", "صيدليات سيف", "Seif Pharmacies", "pharmacy", "Maadi", "المعادي"),
    MerchantProfile("Dr. Hany Pharmacy", "صيدلية د. هاني", None, "pharmacy", "Miami", "ميامي"),
    MerchantProfile("Mo'men", "مؤمن", "Mo'men", "restaurant", "Heliopolis", "مصر الجديدة"),
    MerchantProfile("Cook Door", "كوك دور", "Cook Door", "restaurant", "Downtown", "وسط البلد"),
    MerchantProfile("KFC", "كنتاكي", "KFC", "restaurant", "San Stefano", "سان ستيفانو"),
    MerchantProfile("Bab El Bahr Grill", "مشويات باب البحر", None, "restaurant", "Anfoushi", "الأنفوشي"),
    MerchantProfile("Costa Coffee", "كوستا", "Costa Coffee", "cafe", "Gleem", "جليم"),
    MerchantProfile("Starbucks", "ستاربكس", "Starbucks", "cafe", "Cairo Festival City", "كايرو فستيفال"),
    MerchantProfile("Layali Cafe", "كافيه ليالي", None, "cafe", "Stanley", "ستانلي"),
    MerchantProfile("Shell", "شل", "Shell", "fuel", "Cairo-Alex Desert Road", "الطريق الصحراوي"),
    MerchantProfile("Misr Petroleum", "مصر للبترول", "Misr Petroleum", "fuel", "Moharam Bek", "محرم بك"),
    MerchantProfile("Vodafone", "فودافون", "Vodafone", "telecom", "Kafr Abdo", "كفر عبده"),
    MerchantProfile("Orange", "أورنج", "Orange", "telecom", "Mohandessin", "المهندسين"),
    MerchantProfile("B.TECH", "بي تك", "B.TECH", "electronics", "Fleming", "فليمنج"),
    MerchantProfile("Raya Shop", "راية شوب", "Raya", "electronics", "Sporting", "سبورتنج"),
    MerchantProfile("Smart Mobile Center", "سمارت موبايل سنتر", None, "electronics", "Ibrahimia", "الإبراهيمية"),
]

ITEMS: dict[str, list[ItemProfile]] = {
    "supermarket": [
        ItemProfile("Full Cream Milk", "لبن كامل الدسم", 32, 45),
        ItemProfile("Fino Bread", "عيش فينو", 5, 15),
        ItemProfile("Egyptian Rice", "أرز مصري", 30, 45),
        ItemProfile("White Sugar", "سكر أبيض", 30, 40),
        ItemProfile("Sunflower Oil", "زيت عباد الشمس", 70, 110),
        ItemProfile("White Cheese", "جبنة بيضاء", 120, 180, "kg"),
        ItemProfile("Eggs Tray", "كرتونة بيض", 140, 190),
        ItemProfile("Pasta", "مكرونة", 12, 25),
        ItemProfile("Black Tea", "شاي أسود", 40, 70),
        ItemProfile("Tomatoes", "طماطم", 15, 30, "kg"),
        ItemProfile("Potatoes", "بطاطس", 12, 25, "kg"),
        ItemProfile("Yogurt", "زبادي", 8, 15),
        ItemProfile("Mineral Water", "مياه معدنية", 7, 12),
        ItemProfile("Tuna Can", "علبة تونة", 45, 70),
        ItemProfile("Laundry Detergent", "مسحوق غسيل", 60, 140),
    ],
    "pharmacy": [
        ItemProfile("Panadol Extra", "بنادول اكسترا", 50, 80),
        ItemProfile("Vitamin C Tablets", "أقراص فيتامين سي", 60, 150),
        ItemProfile("Cough Syrup", "شراب كحة", 40, 80),
        ItemProfile("Face Masks", "كمامات طبية", 20, 50),
        ItemProfile("Brufen Tablets", "أقراص بروفين", 30, 60),
        ItemProfile("Antiseptic Cream", "مرهم مطهر", 25, 60),
        ItemProfile("Eye Drops", "قطرة عين", 35, 90),
    ],
    "restaurant": [
        ItemProfile("Chicken Shawarma", "شاورما فراخ", 60, 110),
        ItemProfile("Beef Burger", "برجر لحم", 90, 180),
        ItemProfile("French Fries", "بطاطس محمرة", 30, 60),
        ItemProfile("Koshary Box", "علبة كشري", 35, 70),
        ItemProfile("Pepsi Can", "بيبسي كانز", 15, 25),
        ItemProfile("Pizza Margherita", "بيتزا مارجريتا", 120, 220),
        ItemProfile("Green Salad", "سلطة خضراء", 30, 60),
    ],
    "cafe": [
        ItemProfile("Caffe Latte", "لاتيه", 60, 110),
        ItemProfile("Cappuccino", "كابتشينو", 55, 100),
        ItemProfile("Espresso", "اسبريسو", 40, 70),
        ItemProfile("Croissant", "كرواسون", 40, 80),
        ItemProfile("Chocolate Cake", "كيك شوكولاتة", 70, 130),
        ItemProfile("Fresh Orange Juice", "عصير برتقال فريش", 50, 90),
    ],
    "fuel": [
        ItemProfile("Benzine 92", "بنزين 92", 17.25, 19.25, "liter"),
        ItemProfile("Benzine 95", "بنزين 95", 19.00, 21.00, "liter"),
        ItemProfile("Car Wash", "غسيل سيارة", 100, 200),
        ItemProfile("Engine Oil", "زيت موتور", 400, 900),
    ],
    "telecom": [
        ItemProfile("Recharge Card", "كارت شحن", 50, 300),
        ItemProfile("Internet Bundle", "باقة إنترنت", 100, 400),
        ItemProfile("New SIM Card", "خط جديد", 30, 60),
        ItemProfile("Monthly Bill", "فاتورة شهرية", 150, 600),
    ],
    "electronics": [
        ItemProfile("USB-C Cable", "كابل شحن", 150, 400),
        ItemProfile("Phone Charger", "شاحن موبايل", 300, 900),
        ItemProfile("Bluetooth Earbuds", "سماعة بلوتوث", 600, 2500),
        ItemProfile("Power Bank", "باور بانك", 700, 1800),
        ItemProfile("Phone Case", "جراب موبايل", 100, 350),
    ],
}

CASHIER_NAMES = [("Ahmed", "أحمد"), ("Mona", "منى"), ("Karim", "كريم"), ("Sara", "سارة"), ("Youssef", "يوسف")]
