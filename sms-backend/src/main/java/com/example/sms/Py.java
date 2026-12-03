package com.example.sms;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Python semantics the SMS model depends on, so the Java port gives the same answers as
 * sms_eval_final/sms_model.py.
 *
 * <p>Python 3 regexes are Unicode-aware: {@code \d} is any decimal digit, {@code \w} is any
 * letter/number or "_", {@code \s} is Python's whitespace set and {@code \b} is a boundary between
 * {@code \w} and non-{@code \w}. Java's defaults are ASCII, and its UNICODE_CHARACTER_CLASS flag
 * differs from Python on combining marks (Arabic diacritics), so {@link #re} rewrites those escapes
 * into explicit classes instead. {@code .} and {@code $} follow Python (only {@code \n} ends a line).
 */
final class Py {
    private Py() {}

    /** Python's str.isspace() set, as regex character-class contents. */
    static final String WS = "\\t\\n\\x0B\\f\\r\\x1C-\\x1F \\x85\\xA0\\u1680\\u2000-\\u200A\\u2028\\u2029\\u202F\\u205F\\u3000";
    private static final String W = "\\p{L}\\p{N}_";
    private static final String B = "(?:(?<=[" + W + "])(?![" + W + "])|(?<![" + W + "])(?=[" + W + "]))";

    /** Compile a Python regex with Python's Unicode semantics. */
    static Pattern re(String py) {
        return re(py, false);
    }

    /** Compile a Python regex; {@code ignoreCase} = Python's re.I. */
    static Pattern re(String py, boolean ignoreCase) {
        int flags = Pattern.UNIX_LINES;
        if (ignoreCase) flags |= Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE;
        return Pattern.compile(translate(py), flags);
    }

    static String translate(String p) {
        StringBuilder o = new StringBuilder(p.length() + 64);
        boolean inClass = false;
        for (int i = 0; i < p.length(); i++) {
            char c = p.charAt(i);
            if (c == '\\' && i + 1 < p.length()) {
                char e = p.charAt(++i);
                switch (e) {
                    case 'd' -> o.append("\\p{Nd}");
                    case 'D' -> o.append("\\P{Nd}");
                    case 'w' -> o.append(inClass ? W : "[" + W + "]");
                    case 's' -> o.append(inClass ? WS : "[" + WS + "]");
                    case 'W', 'S' -> {
                        if (inClass) throw new IllegalArgumentException("\\" + e + " inside [...] is not supported: " + p);
                        o.append(e == 'W' ? "[^" + W + "]" : "[^" + WS + "]");
                    }
                    case 'b' -> o.append(inClass ? "\\x08" : B);
                    default -> o.append('\\').append(e);
                }
                continue;
            }
            if (!inClass && c == '[') {
                inClass = true;
                o.append(c);
                // a ']' right after '[' or '[^' is a literal in Python
                if (i + 1 < p.length() && p.charAt(i + 1) == '^') { o.append('^'); i++; }
                if (i + 1 < p.length() && p.charAt(i + 1) == ']') { o.append("\\]"); i++; }
                continue;
            }
            if (inClass && c == ']') inClass = false;
            else if (inClass && c == '[') { o.append("\\["); continue; }
            else if (inClass && c == '&' && i + 1 < p.length() && p.charAt(i + 1) == '&') { o.append("\\&"); continue; }
            o.append(c);
        }
        return o.toString();
    }

    /** re.findall for a pattern without groups. */
    static List<String> findall(Pattern p, CharSequence s) {
        List<String> out = new ArrayList<>();
        Matcher m = p.matcher(s);
        while (m.find()) out.add(m.group());
        return out;
    }

    /** re.search(...) is not None */
    static boolean search(Pattern p, CharSequence s) {
        return p.matcher(s).find();
    }

    static boolean isSpace(char c) {
        return (c >= '\t' && c <= '\r') || (c >= 0x1C && c <= 0x20) || c == 0x85 || c == 0xA0 || c == 0x1680
                || (c >= 0x2000 && c <= 0x200A) || c == 0x2028 || c == 0x2029 || c == 0x202F || c == 0x205F
                || c == 0x3000;
    }

    /** str.strip() */
    static String strip(String s) {
        int a = 0, b = s.length();
        while (a < b && isSpace(s.charAt(a))) a++;
        while (b > a && isSpace(s.charAt(b - 1))) b--;
        return s.substring(a, b);
    }

    /** str.split() with no arguments */
    static List<String> split(String s) {
        List<String> out = new ArrayList<>();
        int i = 0, n = s.length();
        while (i < n) {
            while (i < n && isSpace(s.charAt(i))) i++;
            int j = i;
            while (j < n && !isSpace(s.charAt(j))) j++;
            if (j > i) out.add(s.substring(i, j));
            i = j;
        }
        return out;
    }

    static boolean isAlpha(char c) {
        return Character.isLetter(c);
    }

    static boolean isAlpha(String s) {
        if (s.isEmpty()) return false;
        for (int i = 0; i < s.length(); i++) if (!Character.isLetter(s.charAt(i))) return false;
        return true;
    }

    static boolean isDigit(char c) {
        int t = Character.getType(c);
        return t == Character.DECIMAL_DIGIT_NUMBER || (t == Character.OTHER_NUMBER && Character.digit(c, 10) >= 0)
                || "²³¹⁰⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉".indexOf(c) >= 0;
    }

    static boolean isDigit(String s) {
        if (s.isEmpty()) return false;
        for (int i = 0; i < s.length(); i++) if (!isDigit(s.charAt(i))) return false;
        return true;
    }

    static boolean isAlnum(char c) {
        int t = Character.getType(c);
        return Character.isLetter(c) || t == Character.DECIMAL_DIGIT_NUMBER || t == Character.LETTER_NUMBER
                || t == Character.OTHER_NUMBER;
    }

    private static boolean isCased(char c) {
        return Character.isUpperCase(c) || Character.isLowerCase(c) || Character.isTitleCase(c);
    }

    /** str.isupper(): at least one cased character and no lowercase/titlecase ones */
    static boolean isUpper(String s) {
        boolean cased = false;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (Character.isLowerCase(c) || Character.isTitleCase(c)) return false;
            if (isCased(c)) cased = true;
        }
        return cased;
    }

    static String lower(String s) {
        return s.toLowerCase(java.util.Locale.ROOT);
    }

    /** float(text) for a digit string that may hold non-ASCII decimal digits */
    static double toFloat(String s) {
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            int d = Character.digit(c, 10);
            b.append(d >= 0 && c > 127 ? (char) ('0' + d) : c);
        }
        return Double.parseDouble(b.toString());
    }

    static int toInt(String s) {
        return (int) toFloat(s);
    }

    /** Python's round(x, 3) */
    static double round3(double x) {
        return new java.math.BigDecimal(x).setScale(3, java.math.RoundingMode.HALF_EVEN).doubleValue();
    }
}
