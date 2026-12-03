package com.example.sms;

import java.time.DateTimeException;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.Function;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Rules and feature extraction of the SMS model: a line-by-line port of sms_eval_final/sms_model.py
 * (v3). Keep the two in step: SmsParityTest compares this code against the Python output for every
 * message of the training set.
 */
final class SmsFeatures {
    private SmsFeatures() {}

    record Span(int s, int e) {}
    record DateHit(int s, int e, LocalDate date) {}
    record TimeHit(int s, int e, LocalTime time) {}
    record Cand(int s, int e, String txt, double val) {}
    record Tok(int s, int e, String w) {}

    // ------------------------------------------------------------------ normalization
    private static final String AR_DIGITS = "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫";
    private static final String TO_DIGITS = "0123456789" + "0123456789" + ",.";

    /** Characters outside the BMP (emoji) become U+FFFD, so offsets match Python's code points. */
    static String bmp(String s) {
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); ) {
            int cp = s.codePointAt(i);
            b.append(cp > 0xFFFF ? '\uFFFD' : (char) cp);
            i += Character.charCount(cp);
        }
        return b.toString();
    }

    /** Arabic-Indic digits and separators to ASCII, one char for one char. */
    static String normalize(String s) {
        char[] c = bmp(s).toCharArray();
        for (int i = 0; i < c.length; i++) {
            int k = AR_DIGITS.indexOf(c[i]);
            if (k >= 0) c[i] = TO_DIGITS.charAt(k);
        }
        return new String(c);
    }

    static String slice(String s, int a, int b) {
        a = Math.max(0, Math.min(a, s.length()));
        b = Math.max(a, Math.min(b, s.length()));
        return s.substring(a, b);
    }

    // ------------------------------------------------------------------ dates, times, currency
    private static final Map<String, Integer> MON = new HashMap<>();
    private static final Map<String, Integer> MON_AR = new LinkedHashMap<>();
    static {
        String[] en = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
        for (int i = 0; i < en.length; i++) MON.put(en[i], i + 1);
        String[] ar = {"يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر",
                "نوفمبر", "ديسمبر"};
        for (int i = 0; i < ar.length; i++) MON_AR.put(ar[i], i + 1);
        MON_AR.put("ابريل", 4);
        MON_AR.put("اكتوبر", 10);
        MON_AR.put("اغسطس", 8);
    }
    private static final String AR_MON;
    static {
        List<String> names = new ArrayList<>(MON_AR.keySet());
        names.sort(Comparator.comparingInt(String::length).reversed());     // stable, like Python's sorted
        AR_MON = String.join("|", names);
    }
    static final Pattern RE_DMY = Py.re("(?<![\\d.,/\\-])(\\d{1,4})([/.\\-])(\\d{1,2})\\2(\\d{1,4})(?![\\d/])");
    static final Pattern RE_DMON = Py.re("(?<![A-Za-z\\d])(\\d{1,2})(?:\\s+|-)?(" + AR_MON
            + "|[A-Za-z]{3,9})(?:,?\\s+|-)?(\\d{4}|\\d{2})(?![A-Za-z\\d])");
    static final Pattern RE_MOND = Py.re("(?<![A-Za-z\\d])(" + AR_MON + "|[A-Za-z]{3,9})\\s+(\\d{1,2}),?\\s+(\\d{4})(?!\\d)");
    static final Pattern RE_DM = Py.re("(?<![\\d.,/\\-])(\\d{1,2})([/\\-])(\\d{1,2})(?![\\d/\\-])");
    static final Pattern RE_TIME = Py.re(
            "(?<![\\d:.])([01]?\\d|2[0-3]):([0-5]\\d)(?::[0-5]\\d)?(?:\\s*(AM|PM|am|pm|ص|م)(?![\\w]))?(?![\\d])");
    private static final String[][] CURRENCY = {{"L.E", "EGP"}, {"ج.م", "EGP"}, {"EGP", "EGP"}, {"USD", "USD"},
            {"EUR", "EUR"}, {"GBP", "GBP"}, {"SAR", "SAR"}, {"AED", "AED"}, {"جنيه", "EGP"}, {"جنية", "EGP"},
            {"LE", "EGP"}, {"جم", "EGP"}, {"ج", "EGP"}};
    private static final Map<String, String> CUR_CODE = new HashMap<>();
    private static final Pattern RE_CUR;
    static {
        List<String> alts = new ArrayList<>();
        for (String[] c : CURRENCY) {
            alts.add(Pattern.quote(c[0]));
            CUR_CODE.put(c[0], c[1]);
        }
        RE_CUR = Pattern.compile(String.join("|", alts));
    }
    static final Pattern NO_FEE = Py.re(
            "بدون (?:مصاريف|رسوم)|مفيش رسوم|no fees?|free of charge|fees?:?\\s*0(?:\\.0+)?\\b", true);
    private static final Pattern AR_LETTER = Py.re("[ء-غف-ي]");
    private static final Pattern LATIN = Py.re("[A-Za-z]");

    static int refYear() {
        return LocalDate.now().getYear();
    }

    private static LocalDate mk(int y, int m, int d) {
        try {
            return LocalDate.of(y, m, d);
        } catch (DateTimeException ex) {
            return null;
        }
    }

    private static int y2(int y) {
        return y < 100 ? y + 2000 : y;
    }

    /** Valid readings of a three-part numeric date, keyed dmy / mdy / ymd (in that order). */
    static Map<String, LocalDate> dateReadings(int a, int b, int c) {
        Map<String, LocalDate> out = new LinkedHashMap<>();
        if (c >= 1000 || c < 100) {
            out.put("dmy", mk(y2(c), b, a));
            out.put("mdy", mk(y2(c), a, b));
        }
        if (a >= 1000 || a < 100) out.put("ymd", mk(y2(a), b, c));
        out.values().removeIf(v -> v == null);
        return out;
    }

    static Map<String, Double> dateOrderFeats(String n, int s, String sep, String c) {
        List<String> all = Py.findall(TOK, slice(n, s - 30, s));
        List<String> L = all.subList(Math.max(0, all.size() - 3), all.size());
        Map<String, Double> f = new LinkedHashMap<>();
        f.put("sep=" + sep, 1.0);
        f.put("ylen=" + c.length(), 1.0);
        f.put("bias", 1.0);
        for (int i = 0; i < L.size(); i++) f.put("L" + i + "=" + Py.lower(L.get(L.size() - 1 - i)), 1.0);
        return f;
    }

    /** Dates in the normalized text; orderModel picks dmy/mdy for dates that read validly both ways. */
    static List<DateHit> findDates(String n, Function<Map<String, Double>, String> orderModel) {
        List<DateHit> out = new ArrayList<>();
        int ry = refYear();
        Matcher m = RE_DMY.matcher(n);
        while (m.find()) {
            Map<String, LocalDate> r = dateReadings(Py.toInt(m.group(1)), Py.toInt(m.group(3)), Py.toInt(m.group(4)));
            if (r.isEmpty()) continue;
            List<String> pref = List.of("dmy", "mdy", "ymd");
            if (r.containsKey("dmy") && r.containsKey("mdy") && !r.get("dmy").equals(r.get("mdy")) && orderModel != null
                    && "mdy".equals(orderModel.apply(dateOrderFeats(n, m.start(), m.group(2), m.group(4)))))
                pref = List.of("mdy", "dmy", "ymd");
            String best = null;
            int bd = 0, bp = 0;
            for (Map.Entry<String, LocalDate> e : r.entrySet()) {
                int d = Math.abs(e.getValue().getYear() - ry), p = pref.indexOf(e.getKey());
                if (best == null || d < bd || (d == bd && p < bp)) { best = e.getKey(); bd = d; bp = p; }
            }
            out.add(new DateHit(m.start(), m.end(), r.get(best)));
        }
        Object[][] rxs = {{RE_DMON, new int[]{1, 2, 3}}, {RE_MOND, new int[]{2, 1, 3}}};
        for (Object[] rx : rxs) {
            int[] g = (int[]) rx[1];
            Matcher mm = ((Pattern) rx[0]).matcher(n);
            while (mm.find()) {
                String name = mm.group(g[1]);
                Integer mo = MON_AR.get(name);
                if (mo == null) mo = MON.get(Py.lower(name.substring(0, Math.min(3, name.length()))));
                if (mo != null) {
                    int y = Py.toInt(mm.group(g[2]));
                    LocalDate d = mk(y2(y), mo, Py.toInt(mm.group(g[0])));
                    if (d != null) out.add(new DateHit(mm.start(), mm.end(), d));
                }
            }
        }
        out.sort(Comparator.comparingInt(DateHit::s).thenComparingInt(DateHit::e).thenComparing(DateHit::date));
        List<DateHit> res = new ArrayList<>();
        for (DateHit x : out) if (res.isEmpty() || x.s() >= res.getLast().e()) res.add(x);
        return res;
    }

    static List<Span> findPartialDates(String n) {
        List<DateHit> full = findDates(n, null);
        List<Span> out = new ArrayList<>();
        Matcher m = RE_DM.matcher(n);
        while (m.find()) {
            int s = m.start();
            if (full.stream().noneMatch(d -> d.s() <= s && s < d.e())) out.add(new Span(m.start(), m.end()));
        }
        return out;
    }

    static List<TimeHit> findTimes(String n) {
        List<TimeHit> out = new ArrayList<>();
        Matcher m = RE_TIME.matcher(n);
        while (m.find()) {
            int h = Py.toInt(m.group(1)), mi = Py.toInt(m.group(2));
            String ap = m.group(3);
            if (ap != null && !ap.isEmpty()) {
                boolean pm = Py.lower(ap).equals("pm") || ap.equals("م");
                if (h == 12) h = 0;
                if (pm) h += 12;
            }
            if (h > 23) continue;
            out.add(new TimeHit(m.start(), m.end(), LocalTime.of(h, mi)));
        }
        return out;
    }

    private static String charAt(String n, int i) {
        return i >= 0 && i < n.length() ? String.valueOf(n.charAt(i)) : " ";
    }

    record CurTok(int s, int e, String code) {}

    static List<CurTok> currencyTokens(String n) {
        List<CurTok> out = new ArrayList<>();
        Matcher m = RE_CUR.matcher(n);
        while (m.find()) {
            String t = m.group();
            String b = m.start() > 0 ? charAt(n, m.start() - 1) : " ", a = charAt(n, m.end());
            if (t.equals("ج") || t.equals("جم") || t.equals("جنيه") || t.equals("جنية")) {
                if (AR_LETTER.matcher(b).lookingAt() || AR_LETTER.matcher(a).lookingAt()) continue;
            } else if (LATIN.matcher(b).lookingAt() || LATIN.matcher(a).lookingAt()) {
                continue;
            }
            out.add(new CurTok(m.start(), m.end(), CUR_CODE.get(t)));
        }
        return out;
    }

    static String currencyNear(String n, int s, int e) {
        String best = null;
        int bd = 4;
        for (CurTok c : currencyTokens(n)) {
            int d = c.e() <= s ? s - c.e() : c.s() >= e ? c.s() - e : 0;
            if (d >= 0 && d < bd) { best = c.code(); bd = d; }
        }
        return best;
    }

    // ------------------------------------------------------------------ number candidates
    static final Pattern RE_NUM = Py.re("(?<![\\d.,])(\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|\\d+(?:\\.\\d+)?|\\.\\d{1,2})(?![\\d])");
    static final Pattern RE_XX = Py.re("(?<![A-Za-z])[xX*]{1,4}(\\d{3,4})(?!\\d)");

    static List<Cand> candidates(String n) {
        List<Span> masked = new ArrayList<>();
        for (DateHit d : findDates(n, null)) masked.add(new Span(d.s(), d.e()));
        for (TimeHit t : findTimes(n)) masked.add(new Span(t.s(), t.e()));
        masked.addAll(findPartialDates(n));
        Map<Span, Cand> out = new LinkedHashMap<>();
        Matcher m = RE_XX.matcher(n);
        while (m.find()) out.put(new Span(m.start(1), m.end(1)),
                new Cand(m.start(1), m.end(1), m.group(1), Py.toFloat(m.group(1))));
        m = RE_NUM.matcher(n);
        while (m.find()) {
            int s = m.start(1), e = m.end(1);
            if (masked.stream().anyMatch(x -> x.s() <= s && s < x.e()) || out.containsKey(new Span(s, e))) continue;
            String txt = m.group(1);
            if (txt.startsWith(".") && !(s >= 2 && n.charAt(s - 1) == ' ')) continue;
            double val;
            try {
                val = Py.toFloat(txt.replace(",", ""));
            } catch (NumberFormatException ex) {
                continue;
            }
            out.put(new Span(s, e), new Cand(s, e, txt, val));
            if (Py.isDigit(txt) && txt.length() >= 10) {
                String last = txt.substring(txt.length() - 4);
                out.put(new Span(e - 4, e), new Cand(e - 4, e, last, Py.toFloat(last)));
            }
        }
        List<Cand> res = new ArrayList<>(out.values());
        res.sort(Comparator.comparingInt(Cand::s).thenComparingInt(Cand::e).thenComparing(Cand::txt)
                .thenComparingDouble(Cand::val));
        return res;
    }

    static final Pattern TOK = Py.re("[A-Za-z؀-ۿ]+|\\d+|[^\\s\\w]");

    /** lowercased (left: last 4, right: first 3) tokens around a span */
    static List<List<String>> ctxTokens(String n, int s, int e) {
        List<String> l = Py.findall(TOK, slice(n, s - 40, s)), r = Py.findall(TOK, slice(n, e, e + 30));
        List<String> left = new ArrayList<>(), right = new ArrayList<>();
        for (String t : l.subList(Math.max(0, l.size() - 4), l.size())) left.add(Py.lower(t));
        for (String t : r.subList(0, Math.min(3, r.size()))) right.add(Py.lower(t));
        return List.of(left, right);
    }

    private static final Map<String, Pattern> CUE_RE = new LinkedHashMap<>();
    static {
        CUE_RE.put("bal", Py.re("رصيد|رصيك|الرصبد|balance|balnce|\\bbal\\b|avl|الباقي|المتاح|المتبقي", true));
        CUE_RE.put("fee", Py.re("رسوم|رسزم|مصاريف|عمولة|\\bfees?\\b|charges?\\b|service fee", true));
        CUE_RE.put("amt", Py.re("مبلغ|مبلع|بقيمة|amount|purchase|charged for|debited|credited|withdrawal|withdrawn|sent|received|paid|"
                + "refund|deposit|تحويل|تحوبل|خصم|إيداع|ايداع|سحب|سحبت|استلام|وصلك|دفع|دفعت|بعت|استلمت|اتحولوا|رد|استرداد|شحن", true));
        CUE_RE.put("ref", Py.re("رقم العملي|المرجع|\\bref|reference|txn|transaction id|رقم الحركة", true));
        CUE_RE.put("card", Py.re("\\*|#|\\bxx|ending|المنتهي|card|كارت|بطاق|a/c|حساب", true));
        CUE_RE.put("limit", Py.re("limit|الحد|minimum|القسط|installment|monthly|قسط", true));
        CUE_RE.put("pct", Py.re("%|٪", true));
    }

    private record Cue(String name, int dist) {}

    private static Cue nearestCue(String window, boolean left) {
        String best = null;
        int bd = 1_000_000;
        for (Map.Entry<String, Pattern> k : CUE_RE.entrySet()) {
            Matcher m = k.getValue().matcher(window);
            while (m.find()) {
                int d = left ? window.length() - m.end() : m.start();
                if (d < bd) { best = k.getKey(); bd = d; }
            }
        }
        return new Cue(best, bd);
    }

    static final Pattern MASKED_RE = Py.re(
            "(?:[*#]-?|\\b[xX]{1,4}|ending(?: with)?|المنتهية بـ?|المنتهي بـ?|تنتهى برقم|تنتهي برقم)\\s*$");
    static final Pattern ACCT_RE = Py.re(
            "(?:حساب\\w*|بطاق\\w*|كارت|card|account|a/c|محفظ\\w*)\\s*(?:رقم|no\\.?|number|#)?\\s*$", true);
    static final Pattern CC_RE = Py.re("ائتمان|credit card|بطاقة الائتمان|الائتمانية", true);
    private static final Pattern DEC2 = Py.re("\\.\\d\\d$");

    private static double b(boolean v) {
        return v ? 1.0 : 0.0;
    }

    static Map<String, Double> numFeats(String n, List<Cand> cands, int k) {
        Cand c = cands.get(k);
        int s = c.s(), e = c.e();
        String txt = c.txt();
        double val = c.val();
        List<List<String>> ctx = ctxTokens(n, s, e);
        List<String> L = ctx.get(0), Rt = ctx.get(1);
        double max = Double.NEGATIVE_INFINITY, min = Double.POSITIVE_INFINITY;
        for (Cand x : cands) { max = Math.max(max, x.val()); min = Math.min(min, x.val()); }
        Map<String, Double> f = new LinkedHashMap<>();
        f.put("bias", 1.0);
        f.put("digits=" + Math.min(txt.replace(",", "").split("\\.", -1)[0].length(), 7), 1.0);
        f.put("has_dec", b(txt.contains(".")));
        f.put("has_comma", b(txt.contains(",")));
        f.put("dec2", b(Py.search(DEC2, txt)));
        f.put("len4_int", b(txt.length() == 4 && Py.isDigit(txt)));
        f.put("lead0", b(txt.startsWith("0") && txt.length() > 1));
        f.put("rank=" + Math.min(k, 5), 1.0);
        f.put("rev_rank=" + Math.min(cands.size() - 1 - k, 5), 1.0);
        f.put("is_max", b(val == max));
        f.put("is_min", b(val == min));
        f.put("prev_char=" + (s > 0 ? String.valueOf(n.charAt(s - 1)) : "^"), 1.0);
        f.put("next_char=" + (e < n.length() ? String.valueOf(n.charAt(e)) : "$"), 1.0);
        f.put("cur_near", b(currencyNear(n, s, e) != null));
        f.put("masked", b(Py.search(MASKED_RE, slice(n, s - 22, s))));
        f.put("acct_no", b(Py.search(ACCT_RE, slice(n, s - 25, s))));
        f.put("suffix4", b(s > 0 && Py.isDigit(n.charAt(s - 1))));
        f.put("glued_alpha_L", b(s > 0 && Py.isAlpha(n.charAt(s - 1))));
        f.put("glued_alpha_R", b(e < n.length() && Py.isAlpha(n.charAt(e))));
        int cc = Py.search(CC_RE, n) ? 1 : 0;
        Cue lc = nearestCue(slice(n, s - 35, s), true), rc = nearestCue(slice(n, e, e + 12), false);
        if (lc.name() != null) {
            f.put("Lcue=" + lc.name(), 1.0);
            f.put("Lcue=" + lc.name() + "|d" + Math.min(lc.dist() / 8, 3), 1.0);
            f.put("cc=" + cc + "|Lcue=" + lc.name(), 1.0);
        }
        if (rc.name() != null) f.put("Rcue=" + rc.name(), 1.0);
        for (int i = 0; i < L.size(); i++) f.put("L" + i + "=" + L.get(L.size() - 1 - i), 1.0);
        for (int i = 0; i < Rt.size(); i++) f.put("R" + i + "=" + Rt.get(i), 1.0);
        if (L.size() >= 2) f.put("L10=" + L.get(L.size() - 2) + "|" + L.getLast(), 1.0);
        for (String t : L) f.put("Lbag=" + t, 1.0);
        for (String t : Rt) f.put("Rbag=" + t, 1.0);
        return f;
    }

    // ------------------------------------------------------------------ merchant tagger
    private static final String ARL = "\u0621-\u063A\u0640-\u065F\u0671-\u06D3";
    static final Pattern WTOK = Py.re("(?:[A-Za-z0-9]+(?:[.'&*_@\\-][A-Za-z0-9]+)*|[" + ARL + "]+)\\**|[^\\s]");

    static List<Tok> wtokens(String text) {
        List<Tok> out = new ArrayList<>();
        Matcher m = WTOK.matcher(text);
        while (m.find()) out.add(new Tok(m.start(), m.end(), m.group()));
        return out;
    }

    private static final Pattern DIGITS = Py.re("\\d+");
    private static final Pattern ARABIC = Py.re("[؀-ۿ]+");

    static String shape(String w) {
        if (DIGITS.matcher(w).matches()) return w.length() < 8 ? "D" : "DLONG";
        if (ARABIC.matcher(w).matches()) return "AR";
        if (Py.isUpper(w) && Py.isAlpha(w)) return "UP";
        if (!w.isEmpty() && Py.isUpper(w.substring(0, 1))) return "Title";
        if (Py.isAlpha(w)) return "low";
        return w.length() == 1 ? "P:" + w : "mix";
    }

    private static final String[][] TCLASS = {
            {"PREP", "لـ|ل|إلى|الى|من|لدى|لدي|في|عند|at|to|from|in|for"},
            {"DATEKW", "بتاريخ|يوم|on|date|الساعة|الساعه|بالـ|via"},
            {"SYS", "محفظ\\w*|حساب\\w*|بطاق\\w*|كارت|الكارت|wallet|account|card|atm|ماكينة|instapay|انستاباي|ipn|qr"},
            {"CUR", "egp|le|جنيه|جنية|ج|م|usd|eur|gbp|sar|aed"},
            {"AMTKW", "مبلغ|بمبلغ|بقيمة|amount|purchase|of"},
            {"BALKW", "رصيد\\w*|رصيك|balance|bal|avl|available"},
            {"FEEKW", "رسوم|مصاريف|fee|fees"}};
    private static final List<Map.Entry<String, Pattern>> TCLASS_RE = new ArrayList<>();
    static {
        for (String[] t : TCLASS) TCLASS_RE.add(Map.entry(t[0], Py.re("(?:" + t[1] + ")", true)));
    }

    static String tclass(String w) {
        if (DIGITS.matcher(w).matches()) return "NUM";
        for (Map.Entry<String, Pattern> k : TCLASS_RE) if (k.getValue().matcher(w).matches()) return k.getKey();
        if (w.length() == 1 && !Py.isAlnum(w.charAt(0))) return "PUNCT";
        return "WORD";
    }

    static final Set<String> ANCHORS = Set.of("at", "to", "from", "لدى", "لدي", "إلى", "الى", "من", "لـ", "ل", "في",
            "فاتورة", "عداد", "salary", "for", "-", "paid", "transfer", "in", "عند", "باسم", "بإسم", "بأسم", "لرقم",
            "بـ", "with", "by");

    static Map<String, Double> tokFeats(List<Tok> toks, int i) {
        int n = toks.size();
        Function<Integer, String> w = j -> 0 <= j && j < n ? Py.lower(toks.get(j).w()) : (j < 0 ? "<s>" : "</s>");
        Function<Integer, String> sh = j -> 0 <= j && j < n ? shape(toks.get(j).w()) : "PAD";
        Function<Integer, String> tc = j -> 0 <= j && j < n ? tclass(toks.get(j).w()) : "PAD";
        Map<String, Double> f = new LinkedHashMap<>();
        f.put("bias", 1.0);
        f.put("w=" + w.apply(i), 1.0);
        f.put("sh=" + sh.apply(i), 1.0);
        f.put("w-1=" + w.apply(i - 1), 1.0);
        f.put("w-2=" + w.apply(i - 2), 1.0);
        f.put("w+1=" + w.apply(i + 1), 1.0);
        f.put("w+2=" + w.apply(i + 2), 1.0);
        f.put("sh-1=" + sh.apply(i - 1), 1.0);
        f.put("sh+1=" + sh.apply(i + 1), 1.0);
        f.put("w-1|w=" + w.apply(i - 1) + "|" + w.apply(i), 1.0);
        f.put("sh-1|sh|sh+1=" + sh.apply(i - 1) + "|" + sh.apply(i) + "|" + sh.apply(i + 1), 1.0);
        f.put("pos=" + Math.min(i, 12) / 3, 1.0);
        for (int d = -2; d <= 2; d++) f.put("c" + d + "=" + tc.apply(i + d), 1.0);
        f.put("c-1|c0|c+1=" + tc.apply(i - 1) + "|" + tc.apply(i) + "|" + tc.apply(i + 1), 1.0);
        f.put("c-2|c-1=" + tc.apply(i - 2) + "|" + tc.apply(i - 1), 1.0);
        f.put("c0|c+1|c+2=" + tc.apply(i) + "|" + tc.apply(i + 1) + "|" + tc.apply(i + 2), 1.0);
        for (int k = 1; k <= 5; k++) {
            if (i - k >= 0 && ANCHORS.contains(Py.lower(toks.get(i - k).w()))) {
                f.put("anchor=" + Py.lower(toks.get(i - k).w()), 1.0);
                f.put("anchor_dist=" + k, 1.0);
                break;
            }
        }
        return f;
    }

    // ------------------------------------------------------------------ lexicon
    static final Map<String, Pattern> LEX_RE = new LinkedHashMap<>();
    static {
        String[][] lex = {
                {"out", "خصم|سحب|شراء|دفع|دفعت|سداد|إرسال|ارسال|بعت|اتحول|تم تحويل|استخدام|debited|debit|charged|purchase|spent|used|paid|sent|withdraw|transferred to|payment of|you paid|deducted"},
                {"in", "إيداع|ايداع|استلام|استلمت|وصلك|إضافة|اضافة|رد |استرداد|استرجاع|عكس|credited|received|refund|reversal|reversed|deposit|returned"},
                {"refund", "رد |استرداد|استرجاع|عكس|إلغاء|refund|reversal|reversed|returned|cancel"},
                {"salary", "راتب|مرتب|salary|payroll|حوالة واردة|incoming transfer"},
                {"atm", "\\bATM|صراف|ماكينة|[اآ]لة رقم|سحب نقدي|cash withdrawal|withdrawn|سحبت"},
                {"bill", "فاتور|عداد|bill|biller|subscriber"},
                {"card", "بطاق|كارت|card|POS|visa|mastercard|meeza|ميزة|\\*{2,}\\d|with#"},
                {"instapay", "انستا ?باي|instapay|IPN|تحويل لحظي|@instapay|instant transfer"},
                {"wallet", "محفظ|wallet|QR|كاش|top-?up|شحن"},
                {"bank", "حساب|A/C|account|فرع|branch"},
                {"fail", "رفض|تعذر|فشل|مكملتش|اترفض|declined|failed|could not|not approved|unsuccessful|لم يتم الخصم|no amount"},
                {"otp", "OTP|رمز التحقق|كود (?:ال)?(?:تحقق|تأكيد|تفعيل|دفع|دخول)|كود التأكيد|verification code|login code|payment code|كلمة السر|password|one-time|لا تشارك|متديهوش|don't share|never share"},
                {"promo", "عرض|قرض|اشحن|ادفع أي|حوّل لأي|فعّل|قسّط|كاش باك|cashback|offer|loan|pre-approved|eligible|installments for|reward|اشترك|مبروك|congratulations|won"},
                {"due", "مستحق|استحقاق|تذكير|due|reminder|minimum"},
                {"balance_only", "^(?!.*(خصم|إيداع|تحويل|debited|credited|purchase)).*(رصيد|balance|limit)"},
                {"link", "\\.example|https?://|www\\.|\\b[a-z0-9-]+\\.(?:com|net|eg|xyz|info)\\b"},
                {"security", "جهاز جديد|new device|تغيير|changed|blocked|suspicious|login|تسجيل دخول"},
                {"to_me", "[إا]لى حساب(?:ك|كم)|لحساب(?:ك|كم)|[إا]لى بطاقت|لبطاقت|[إا]لى محفظت|لمحفظت|على رقم محفظت|to your|into your|credited to"},
                {"from_me", "من حساب(?:ك|كم)|من بطاقت|من محفظت|from your|debited from"},
                {"request", "طلب|requested|request|للتأكيد|to confirm|اطلب|في انتظار|pending"},
                {"insufficient", "لا يوجد رصيد|رصيد غير كا|غير كافي|insufficient|not enough|exceed|تجاوز"},
                {"statement", "كشف حساب|statement|amt due|amount due|الحد الأدنى|المبلغ المستحق|min\\.? (?:amt|amount)"},
                {"future", "سيتم|سوف|will be|يرجى إجراء|برجاء"},
                {"credit_card", "ائتمان|credit card"},
                {"cash_out", "سحب|withdraw|cash ?out|كاش اوت"},
                {"recharge", "شحن رصيد|تم شحن|recharge|كارت شحن|باقة|باقتك"}};
        for (String[] l : lex) LEX_RE.put(l[0], Py.re(l[1], true));
    }
    private static final Pattern HEAD_SPLIT = Py.re("[\\n]|(?<=[.!])\\s");

    static Map<String, Double> lexFeats(String n) {
        Map<String, Double> f = new LinkedHashMap<>();
        String stripped = Py.strip(n);
        Matcher hm = HEAD_SPLIT.matcher(stripped);
        String head = hm.find() ? stripped.substring(0, hm.start()) : stripped;
        head = head.substring(0, Math.min(200, head.length()));
        for (Map.Entry<String, Pattern> k : LEX_RE.entrySet()) {
            if (Py.search(k.getValue(), n)) f.put("lex=" + k.getKey(), 1.0);
            if (Py.search(k.getValue(), head)) f.put("head=" + k.getKey(), 1.0);
        }
        if (candidates(n).isEmpty()) f.put("no_number", 1.0);
        return f;
    }

    static Map<String, Double> anchorFeats(String n, Span mer, Span amt) {
        Map<String, Double> f = new TreeMap<>();
        if (mer != null) {
            List<String> all = Py.findall(TOK, slice(n, mer.s() - 25, mer.s()));
            List<String> L = all.subList(Math.max(0, all.size() - 2), all.size());
            for (int i = 0; i < L.size(); i++) f.put("mL" + i + "=" + Py.lower(L.get(L.size() - 1 - i)), 1.0);
            if (L.isEmpty()) f.put("mL0=^", 1.0);
        } else {
            f.put("no_mer", 1.0);
        }
        if (amt != null) {
            List<List<String>> ctx = ctxTokens(n, amt.s(), amt.e());
            List<String> L = ctx.get(0), R = ctx.get(1);
            List<String> l3 = L.subList(Math.max(0, L.size() - 3), L.size());
            for (int i = 0; i < l3.size(); i++) f.put("aL" + i + "=" + l3.get(l3.size() - 1 - i), 1.0);
            if (!R.isEmpty()) f.put("aR0=" + R.getFirst(), 1.0);
        }
        return f;
    }
}
