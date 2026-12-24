package com.goodcontent.seasonalblooms;

/** Calendar units are Serene Seasons sub-seasons: spring 0..3, summer 3..6, fall 6..9. */
record BloomWindow(String form, int start, int end) {
    enum Stage { DORMANT, LEAFY, BUDDING, BLOOM, FADING }

    Stage stage(double phase, boolean picked) {
        if (phase >= 9 || phase < .25) return Stage.DORMANT;
        if (phase >= end + .5 || phase < start - .5) return Stage.LEAFY;
        if (phase >= end) return picked ? Stage.LEAFY : Stage.FADING;
        if (phase < start) return Stage.BUDDING;
        return picked ? Stage.LEAFY : Stage.BLOOM;
    }

    boolean canPick(double phase, long currentYear, long pickedYear) {
        return currentYear > pickedYear && stage(phase, false) == Stage.BLOOM;
    }
}
