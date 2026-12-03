package com.example.sms;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.Resource;
import org.springframework.stereotype.Service;

/**
 * Loads the SMS model once at startup (from app.sms.model, by default the copy bundled in the jar)
 * and parses messages with it. Thread-safe.
 */
@Service
public class SmsParser {
    private static final Logger log = LoggerFactory.getLogger(SmsParser.class);
    private final SmsModel model;

    public SmsParser(@Value("${app.sms.model:classpath:sms/sms_model.json.gz}") Resource modelFile) {
        long t0 = System.nanoTime();
        try (InputStream in = modelFile.getInputStream()) {
            model = SmsModel.load(in);
        } catch (IOException e) {
            throw new UncheckedIOException("cannot load the SMS model from " + modelFile, e);
        }
        log.info("SMS model loaded from {} in {} ms", modelFile, (System.nanoTime() - t0) / 1_000_000);
    }

    public SmsResult parse(String sms) {
        return model.predict(sms);
    }
}
