package com.masroofy.backend.smsmodel;

/**
 * The SMS model service (Agents/sms). Implementations turn every failure into an
 * {@link com.masroofy.backend.exception.ApiException}, so callers never see HTTP details.
 */
public interface SmsModelClient {

    SmsPrediction parse(String sms);
}
