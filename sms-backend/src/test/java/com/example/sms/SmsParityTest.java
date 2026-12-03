package com.example.sms;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

/**
 * The Java port must give the same answer as the Python model (sms_eval_final/sms_model.py) on
 * every message of sms_parity_fixture.tsv, which make_parity_fixture.py writes from the Python model.
 * Regenerate both the model export and the fixture after retraining.
 */
class SmsParityTest {
    static SmsModel model;

    @BeforeAll
    static void load() throws Exception {
        try (InputStream in = SmsParityTest.class.getResourceAsStream("/sms/sms_model.json.gz")) {
            model = SmsModel.load(Objects.requireNonNull(in, "sms/sms_model.json.gz not on the classpath"));
        }
    }

    static String unesc(String s) {
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char e = s.charAt(++i);
                b.append(switch (e) { case 't' -> '\t'; case 'n' -> '\n'; case 'r' -> '\r'; default -> e; });
            } else b.append(c);
        }
        return b.toString();
    }

    static String str(String v) {
        return v.equals("null") ? null : v;
    }

    static boolean sameNum(String want, Double got) {
        if (want.equals("null")) return got == null;
        return got != null && Math.abs(Double.parseDouble(want) - got) < 1e-9;
    }

    @Test
    void javaMatchesPythonOnEveryFixtureMessage() throws Exception {
        List<String> diffs = new ArrayList<>();
        int rows = 0;
        try (InputStream in = getClass().getResourceAsStream("/sms/parity_fixture.tsv");
             BufferedReader r = new BufferedReader(new InputStreamReader(Objects.requireNonNull(in), StandardCharsets.UTF_8))) {
            String line;
            while ((line = r.readLine()) != null) {
                if (line.startsWith("#") || line.isBlank()) continue;
                String[] f = line.split("\t", -1);
                for (int i = 0; i < f.length; i++) f[i] = unesc(f[i]);
                rows++;
                SmsResult p = model.predict(f[1]);
                List<String> bad = new ArrayList<>();
                if (p.isTransaction() != Boolean.parseBoolean(f[2])) bad.add("is_transaction " + f[2] + " vs " + p.isTransaction());
                if (!Objects.equals(str(f[3]), p.type())) bad.add("type " + f[3] + " vs " + p.type());
                if (!sameNum(f[4], p.amount())) bad.add("amount " + f[4] + " vs " + p.amount());
                if (!Objects.equals(str(f[5]), p.currency())) bad.add("currency " + f[5] + " vs " + p.currency());
                if (!sameNum(f[6], p.fee())) bad.add("fee " + f[6] + " vs " + p.fee());
                if (!sameNum(f[7], p.balanceAfter())) bad.add("balance " + f[7] + " vs " + p.balanceAfter());
                if (!Objects.equals(str(f[8]), p.merchant())) bad.add("merchant " + f[8] + " vs " + p.merchant());
                if (!Objects.equals(str(f[9]), p.channel())) bad.add("channel " + f[9] + " vs " + p.channel());
                if (!Objects.equals(str(f[10]), p.datetime())) bad.add("datetime " + f[10] + " vs " + p.datetime());
                if (!Objects.equals(str(f[11]), p.accountLast4())) bad.add("last4 " + f[11] + " vs " + p.accountLast4());
                // rounding to 3 decimals can flip on the last bit of a probability
                if (Math.abs(Double.parseDouble(f[12]) - p.confidence()) > 0.0011) bad.add("confidence " + f[12] + " vs " + p.confidence());
                if (!bad.isEmpty()) diffs.add("id " + f[0] + ": " + bad + "  | " + f[1].replace("\n", " "));
            }
        }
        assertThat(rows).isGreaterThan(2000);
        assertThat(diffs).as("%d of %d messages differ from Python:%n%s", diffs.size(), rows,
                String.join("\n", diffs.subList(0, Math.min(30, diffs.size())))).isEmpty();
    }

    @Test
    void pythonRegexSemantics() {
        // \w, \b and \d follow Python: Arabic letters are word characters, Arabic-Indic digits are digits
        assertThat(Py.search(Py.re("\\bATM"), "فيATM")).isFalse();
        assertThat(Py.search(Py.re("\\bATM"), "في ATM")).isTrue();
        assertThat(Py.search(Py.re("^\\d+$"), "٣٤٥")).isTrue();
        assertThat(Py.strip("  x \n")).isEqualTo("x");
        assertThat(Py.round3(0.0005)).isEqualTo(0.001);    // 0.0005 is stored a little above 0.0005
        assertThat(Py.round3(0.0125)).isEqualTo(0.013);
    }
}
