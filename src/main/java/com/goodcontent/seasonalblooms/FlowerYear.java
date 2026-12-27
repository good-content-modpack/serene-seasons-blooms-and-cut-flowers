package com.goodcontent.seasonalblooms;

import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.Tag;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.saveddata.SavedData;
import sereneseasons.api.season.SeasonHelper;

/** A single saved epoch for all specimens, including plants in storage or unloaded chunks. */
final class FlowerYear extends SavedData {
    static final double UNAVAILABLE = -1;
    private long year;
    private int last = -1;
    private double phase = UNAVAILABLE;

    static FlowerYear get(ServerLevel level) {
        return level.getServer().overworld().getDataStorage().computeIfAbsent(FlowerYear::load,
                FlowerYear::new, "seasonal_blooms_year");
    }

    void update(ServerLevel level) { observe(livePhase(level)); }

    static double livePhase(Level level) {
        var now = SeasonHelper.getSeasonState(level);
        if (now == null || now.getCycleDuration() <= 0) return UNAVAILABLE;
        int cycle = now.getCycleDuration();
        return 12.0 * Math.floorMod(now.getSeasonCycleTicks(), cycle) / cycle;
    }

    void observe(double next) {
        if (!(next >= 0 && next < 12)) {
            phase = UNAVAILABLE;
            return;
        }
        phase = next;
        if ((int) next == last) return;
        // Only a winter -> spring rollover opens a new harvest, not a same-season clock adjustment.
        if (last >= 9 && next < 3) year++;
        last = (int) next;
        setDirty();
    }

    boolean available() { return phase != UNAVAILABLE; }
    double phase() { return phase; }
    long year() { return year; }

    static FlowerYear load(CompoundTag tag) {
        var clock = new FlowerYear();
        clock.year = tag.getLong("Year");
        if (tag.contains("Last", Tag.TAG_INT)) clock.last = tag.getInt("Last");
        // Last is only a persisted rollover marker, not a live observation.
        return clock;
    }

    @Override public CompoundTag save(CompoundTag tag) {
        tag.putLong("Year", year);
        tag.putInt("Last", last);
        return tag;
    }
}
