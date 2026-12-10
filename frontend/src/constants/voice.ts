/**
 * Shop and service names the speech recognizer is told to expect, so it writes "Carrefour" rather than
 * "care four" (iOS `contextualStrings`, Android 13+ biasing strings; browsers ignore them). The most common ones
 * from the voice model's gazetteer (Agents/voice-model/voice_expense/data/merchants.json), each in English and
 * in Arabic. Apple advises at most 100 hints, so Arabic recording (which gets both lists) stays under that.
 */
export const VOICE_MERCHANT_HINTS = {
  en: [
    'Uber', 'Careem', 'inDrive', 'Swvl', 'Talabat', 'Breadfast', 'elmenus', 'Carrefour', 'Spinneys', 'Seoudi',
    'Gourmet Egypt', 'Kheir Zaman', 'Hyper One', 'Metro Market', 'Kazyon', 'BIM', 'Instashop', 'Rabbit', 'B.Tech',
    'Noon', 'Amazon', 'Jumia', 'Starbucks', 'Costa Coffee', 'Cilantro', 'Cinnabon', "McDonald's", 'KFC',
    "Hardee's", 'Buffalo Burger', 'Burger King', 'Pizza Hut', "Domino's Pizza", 'Cook Door', "Mo'men", 'Zooba',
    'Vodafone', 'Orange', 'Etisalat', 'WE', 'Netflix', 'Spotify', 'Shahid', 'Anghami', 'El Ezaby Pharmacy',
    'Seif Pharmacy', 'Fawry', 'Zara', 'IKEA', 'Decathlon',
  ],
  ar: [
    'اوبر', 'كريم', 'اندرايف', 'سويفل', 'طلبات', 'بريدفاست', 'المنيوز', 'كارفور', 'سبينيس', 'سعودي ماركت',
    'جورميه', 'خير زمان', 'هايبر وان', 'مترو ماركت', 'كازيون', 'بيم', 'انستاشوب', 'رابيت', 'بي تك', 'نون',
    'امازون', 'جوميا', 'ستاربكس', 'كوستا', 'سيلانترو', 'سينابون', 'ماكدونالدز', 'كنتاكي', 'هارديز', 'بافلو',
    'برجر كينج', 'بيتزا هت', 'دومينوز', 'كوك دور', 'مؤمن', 'زووبا', 'فودافون', 'اورانج', 'اتصالات', 'وي',
    'نتفليكس', 'سبوتيفاي', 'شاهد', 'انغامي', 'العزبي', 'صيدليات سيف', 'فوري', 'زارا', 'ايكيا', 'ديكاتلون',
  ],
};
