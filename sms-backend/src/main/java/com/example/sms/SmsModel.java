package com.example.sms;

import com.example.sms.SmsFeatures.Cand;
import com.example.sms.SmsFeatures.DateHit;
import com.example.sms.SmsFeatures.Span;
import com.example.sms.SmsFeatures.TimeHit;
import com.example.sms.SmsFeatures.Tok;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.zip.GZIPInputStream;
import tools.jackson.databind.json.JsonMapper;

/**
 * The SMS transaction model (v3) in plain Java: TF-IDF + logistic regressions + rules, with the
 * weights trained in Python (sms_eval_final/sms_model.py) and exported by export_java.py.
 * Thread-safe once loaded.
 */
public final class SmsModel {

    // ------------------------------------------------------------------ exported weights (JSON)
    record Linear(List<String> classes, double[] intercept, double[][] coef) {}
    record Named(List<String> features, List<String> classes, double[] intercept, double[][] coef,
                 @JsonProperty("const") String constant) {}
    record Terms(List<String> terms, double[] idf) {}
    record Params(@JsonProperty("lex_w") double lexW, @JsonProperty("anc_w") double ancW,
                  @JsonProperty("ens_w") double ensW, double thr, @JsonProperty("thr_last4") double thrLast4) {}
    record Export(int format, Params params, Terms word, @JsonProperty("char") Terms chr, List<String> lex,
                  Linear type, Linear chan, List<String> anc, Linear type2, Named num, Named tok, Named date) {}

    // ------------------------------------------------------------------ sparse vectors and linear models
    /** A sparse row: feature index -> value (sorted by index, like scipy's CSR). */
    static final class Vec {
        final TreeMap<Integer, Double> v = new TreeMap<>();
        void add(int i, double x) { v.merge(i, x, Double::sum); }
    }

    static final class Clf {
        final String[] classes;
        final double[] b;
        final double[][] w;

        Clf(List<String> classes, double[] intercept, double[][] coef) {
            this.classes = classes.toArray(String[]::new);
            this.b = intercept;
            this.w = coef;
        }

        double[] decision(Vec x) {
            double[] d = new double[w.length];
            for (int c = 0; c < w.length; c++) {
                double s = 0;
                for (Map.Entry<Integer, Double> e : x.v.entrySet()) s += e.getValue() * w[c][e.getKey()];
                d[c] = s + b[c];
            }
            return d;
        }

        /** sklearn predict_proba: softmax for 3+ classes, logistic for 2 */
        double[] proba(Vec x) {
            double[] d = decision(x);
            if (classes.length == 2) {
                double p = 1.0 / (1.0 + Math.exp(-d[0]));
                return new double[]{1 - p, p};
            }
            double max = Double.NEGATIVE_INFINITY, sum = 0;
            for (double v : d) max = Math.max(max, v);
            for (int i = 0; i < d.length; i++) { d[i] = Math.exp(d[i] - max); sum += d[i]; }
            for (int i = 0; i < d.length; i++) d[i] /= sum;
            return d;
        }

        String predict(Vec x) {
            double[] d = decision(x);
            if (classes.length == 2) return d[0] > 0 ? classes[1] : classes[0];
            return classes[argmax(d)];
        }
    }

    private static int argmax(double[] a) {
        int k = 0;
        for (int i = 1; i < a.length; i++) if (a[i] > a[k]) k = i;
        return k;
    }

    private static Map<String, Integer> index(List<String> names) {
        Map<String, Integer> m = new HashMap<>(names.size() * 2);
        for (int i = 0; i < names.size(); i++) m.put(names.get(i), i);
        return m;
    }

    /** DictVectorizer.transform into vec, starting at column `offset`, values times `scale`. */
    private static void dict(Vec vec, Map<String, Integer> idx, Map<String, Double> f, int offset, double scale) {
        for (Map.Entry<String, Double> e : f.entrySet()) {
            Integer i = idx.get(e.getKey());
            if (i != null && e.getValue() != 0.0) vec.add(offset + i, e.getValue() * scale);
        }
    }

    // ------------------------------------------------------------------ TF-IDF (sklearn TfidfVectorizer)
    private static final java.util.regex.Pattern WORD_TOKEN = Py.re("[A-Za-z؀-ۿ]+");

    private static final class Tfidf {
        final Map<String, Integer> vocab;
        final double[] idf;

        Tfidf(Terms t) {
            vocab = index(t.terms());
            idf = t.idf();
        }

        /** analyzer="char_wb", ngram_range=(2, 5) */
        static List<String> charWb(String doc) {
            List<String> out = new ArrayList<>();
            for (String word : Py.split(Py.lower(doc))) {
                String w = " " + word + " ";
                int len = w.length();
                for (int n = 2; n <= 5; n++) {
                    int offset = 0;
                    out.add(w.substring(offset, Math.min(len, offset + n)));
                    while (offset + n < len) {
                        offset++;
                        out.add(w.substring(offset, offset + n));
                    }
                    if (offset == 0) break;
                }
            }
            return out;
        }

        /** analyzer="word", token_pattern=[A-Za-z؀-ۿ]+, ngram_range=(1, 2) */
        static List<String> words(String doc) {
            List<String> toks = Py.findall(WORD_TOKEN, Py.lower(doc));
            List<String> out = new ArrayList<>(toks);
            for (int i = 0; i + 1 < toks.size(); i++) out.add(toks.get(i) + " " + toks.get(i + 1));
            return out;
        }

        /** sublinear tf * idf, L2-normalised, added to vec at `offset` */
        void transform(List<String> grams, Vec vec, int offset) {
            TreeMap<Integer, Integer> counts = new TreeMap<>();
            for (String g : grams) {
                Integer i = vocab.get(g);
                if (i != null) counts.merge(i, 1, Integer::sum);
            }
            double[] vals = new double[counts.size()];
            int k = 0;
            double ss = 0;
            for (Map.Entry<Integer, Integer> e : counts.entrySet()) {
                double v = (Math.log(e.getValue()) + 1) * idf[e.getKey()];
                vals[k++] = v;
                ss += v * v;
            }
            double norm = Math.sqrt(ss);
            k = 0;
            for (Map.Entry<Integer, Integer> e : counts.entrySet()) {
                double v = vals[k++];
                vec.add(offset + e.getKey(), norm > 0 ? v / norm : v);
            }
        }
    }

    // ------------------------------------------------------------------ the model
    private final Params params;
    private final Tfidf chr, word;
    private final Map<String, Integer> lexIdx, ancIdx, numIdx, tokIdx, dateIdx;
    private final int width;
    private final Clf type, chan, type2, num, tok, date;
    private final String dateConst;

    private SmsModel(Export x) {
        if (x.format() != 1) throw new IllegalArgumentException("unknown SMS model format " + x.format());
        params = x.params();
        chr = new Tfidf(x.chr());
        word = new Tfidf(x.word());
        lexIdx = index(x.lex());
        width = x.chr().terms().size() + x.word().terms().size() + x.lex().size();
        type = new Clf(x.type().classes(), x.type().intercept(), x.type().coef());
        chan = new Clf(x.chan().classes(), x.chan().intercept(), x.chan().coef());
        ancIdx = index(x.anc());
        type2 = new Clf(x.type2().classes(), x.type2().intercept(), x.type2().coef());
        numIdx = index(x.num().features());
        num = new Clf(x.num().classes(), x.num().intercept(), x.num().coef());
        tokIdx = index(x.tok().features());
        tok = new Clf(x.tok().classes(), x.tok().intercept(), x.tok().coef());
        dateConst = x.date().constant();
        if (dateConst == null) {
            dateIdx = index(x.date().features());
            date = new Clf(x.date().classes(), x.date().intercept(), x.date().coef());
        } else {
            dateIdx = null;
            date = null;
        }
    }

    /** Load a model exported by sms_eval_final/export_java.py (gzipped JSON). */
    public static SmsModel load(InputStream gz) throws IOException {
        try (InputStream in = new GZIPInputStream(gz, 1 << 16)) {
            return new SmsModel(JsonMapper.builder().build().readValue(in, Export.class));
        }
    }

    private String dateOrder(Map<String, Double> f) {
        if (dateConst != null) return dateConst;
        Vec v = new Vec();
        dict(v, dateIdx, f, 0, 1.0);
        return date.predict(v);
    }

    private Vec text(String n) {
        Vec v = new Vec();
        chr.transform(Tfidf.charWb(n), v, 0);
        word.transform(Tfidf.words(n), v, chr.idf.length);
        dict(v, lexIdx, SmsFeatures.lexFeats(n), chr.idf.length + word.idf.length, params.lexW());
        return v;
    }

    private static int indexOf(String[] a, String s) {
        for (int i = 0; i < a.length; i++) if (a[i].equals(s)) return i;
        return -1;
    }

    /** Parse one SMS. Never throws on odd input; non-transactions come back with isTransaction=false. */
    public SmsResult predict(String raw) {
        String sms = SmsFeatures.bmp(raw == null ? "" : raw), n = SmsFeatures.normalize(sms);
        Vec X = text(n);
        double[] p = type.proba(X);
        int ti = argmax(p);
        String typ = type.classes[ti];
        double confidence = Py.round3(p[ti]);
        if (typ.equals("none")) return SmsResult.notTransaction(confidence, null);

        List<Cand> cands = new ArrayList<>();
        for (Cand c : SmsFeatures.candidates(n)) if (c.val() > 0) cands.add(c);
        if (cands.isEmpty()) return SmsResult.notTransaction(confidence, "no amount found");

        String channel = chan.predict(X);

        // number roles: amount (best candidate), then fee, balance, last 4 digits above their thresholds
        double[][] P = new double[cands.size()][];
        for (int k = 0; k < cands.size(); k++) {
            Vec v = new Vec();
            dict(v, numIdx, SmsFeatures.numFeats(n, cands, k), 0, 1.0);
            P[k] = num.proba(v);
        }
        boolean[] taken = new boolean[cands.size()];
        Integer ka = pick(P, taken, "amount", 0.0);
        Cand a = cands.get(ka);
        Double amount = a.val();
        String currency = SmsFeatures.currencyNear(n, a.s(), a.e());
        Span amtSpan = new Span(a.s(), a.e());
        Integer kf = pick(P, taken, "fee", params.thr());
        Integer kb = pick(P, taken, "balance", params.thr());
        Integer kl = pick(P, taken, "last4", params.thrLast4());
        Double fee = null;                     // (no ?: here: a primitive branch would unbox the null)
        if (kf != null) fee = cands.get(kf).val();
        else if (Py.search(SmsFeatures.NO_FEE, n)) fee = 0.0;
        Double balance = null;
        if (kb != null) balance = cands.get(kb).val();
        String last4 = kl != null ? cands.get(kl).txt() : null;

        // datetime: first date in the message, plus the first time if there is one
        String datetime = null;
        List<DateHit> ds = SmsFeatures.findDates(n, this::dateOrder);
        List<TimeHit> ts = SmsFeatures.findTimes(n);
        if (!ds.isEmpty()) {
            var d = ds.getFirst().date();
            datetime = ts.isEmpty() ? d.toString() : String.format("%04d-%02d-%02dT%02d:%02d:00", d.getYear(),
                    d.getMonthValue(), d.getDayOfMonth(), ts.getFirst().time().getHour(), ts.getFirst().time().getMinute());
        }

        // merchant / counterparty: best B token, extended over following I tokens
        String merchant = null;
        Span merSpan = null;
        List<Tok> toks = SmsFeatures.wtokens(sms);
        if (!toks.isEmpty()) {
            int B = indexOf(tok.classes, "B"), I = indexOf(tok.classes, "I");
            double[][] PT = new double[toks.size()][];
            for (int j = 0; j < toks.size(); j++) {
                Vec v = new Vec();
                dict(v, tokIdx, SmsFeatures.tokFeats(toks, j), 0, 1.0);
                PT[j] = tok.proba(v);
            }
            int j = 0;
            for (int q = 1; q < toks.size(); q++) if (PT[q][B] > PT[j][B]) j = q;
            if (PT[j][B] >= 0.35) {
                int k = j;
                while (k + 1 < toks.size() && PT[k + 1][I] >= 0.3 && PT[k + 1][I] >= PT[k + 1][B]) k++;
                merchant = sms.substring(toks.get(j).s(), toks.get(k).e());
                if (!merchant.isEmpty()) merSpan = new Span(toks.get(j).s(), toks.get(k).e());
                else merchant = null;
            }
        }

        // type: blend the text model (renormalised over transaction types) with the anchor model
        Vec Xa = new Vec();
        Xa.v.putAll(X.v);
        dict(Xa, ancIdx, SmsFeatures.anchorFeats(n, merSpan, amtSpan), width, params.ancW());
        double[] p2 = type2.proba(Xa);
        double[] p1 = new double[type2.classes.length];
        double sum = 0;
        for (int c = 0; c < p1.length; c++) {
            int i = indexOf(type.classes, type2.classes[c]);
            p1[c] = i >= 0 ? p[i] : 0.0;
            sum += p1[c];
        }
        double w = params.ensW(), denom = Math.max(sum, 1e-9);
        double[] mix = new double[p1.length];
        for (int c = 0; c < p1.length; c++) mix[c] = (1 - w) * (p1[c] / denom) + w * p2[c];
        String finalType = type2.classes[argmax(mix)];

        return new SmsResult(true, finalType, amount, currency, fee, balance, merchant, channel, datetime, last4,
                confidence, null);
    }

    private Integer pick(double[][] P, boolean[] taken, String role, double thr) {
        int r = indexOf(num.classes, role);
        if (r < 0) return null;
        Integer[] order = new Integer[P.length];
        for (int i = 0; i < order.length; i++) order[i] = i;
        java.util.Arrays.sort(order, (x, y) -> Double.compare(P[y][r], P[x][r]));   // stable, descending
        for (int k : order) {
            if (!taken[k] && P[k][r] >= thr) {
                taken[k] = true;
                return k;
            }
        }
        return null;
    }
}
