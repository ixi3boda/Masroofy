package com.masroofy.backend.voicemodel;

import java.util.List;

/**
 * What the voice model reads (the body of its POST /v1/expenses/parse-text, without the reference time).
 *
 * @param text             the sentence: typed, or the phone speech recognizer's best guess
 * @param speech           true when the phone's speech recognizer wrote {@code text} (the model's {@code source})
 * @param alternatives     speech only: the recognizer's other guesses, best first; empty when there are none
 * @param speechConfidence speech only: the recognizer's confidence in {@code text} (0 to 1), or null
 */
public record VoiceText(String text, boolean speech, List<String> alternatives, Double speechConfidence) {

    public VoiceText {
        alternatives = alternatives == null ? List.of() : List.copyOf(alternatives);
    }

    public static VoiceText typed(String text) {
        return new VoiceText(text, false, List.of(), null);
    }

    @Override
    public String toString() {
        // Never log what the user said.
        return "VoiceText[text=(" + (text == null ? 0 : text.length()) + " chars), speech=" + speech
                + ", alternatives=" + alternatives.size() + ", speechConfidence=" + speechConfidence + "]";
    }
}
