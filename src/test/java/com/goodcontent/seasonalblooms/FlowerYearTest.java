package com.goodcontent.seasonalblooms;

import com.google.gson.JsonParser;
import net.minecraft.nbt.CompoundTag;
import org.junit.jupiter.api.Test;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.EnumSet;
import static org.junit.jupiter.api.Assertions.*;

class FlowerYearTest {
    @Test void everyCatalogueWindowHasFiveStagesAndOneHarvest() throws Exception {
        try (var reader = new InputStreamReader(getClass().getResourceAsStream("/flora_catalogue.json"), StandardCharsets.UTF_8)) {
            var catalogue = JsonParser.parseReader(reader).getAsJsonObject();
            assertEquals(46, catalogue.size());
            for (var row : catalogue.entrySet()) {
                var j = row.getValue().getAsJsonObject();
                var window = new BloomWindow(j.get("form").getAsString(), j.get("start").getAsInt(), j.get("end").getAsInt());
                var stages = EnumSet.noneOf(BloomWindow.Stage.class);
                for (double phase = 0; phase < 12; phase += .125) {
                    stages.add(window.stage(phase, false));
                    assertEquals(phase >= window.start() && phase < window.end(), window.canPick(phase, 0, -1), row.getKey());
                    assertEquals(window.canPick(phase, 0, -1), window.canPick(phase, 2, 1));
                    assertFalse(window.canPick(phase, 1, 1));
                    assertNotEquals(BloomWindow.Stage.BLOOM, window.stage(phase, true));
                }
                assertEquals(EnumSet.allOf(BloomWindow.Stage.class), stages, row.getKey());
            }
        }
    }

    @Test void winterRolloverSurvivesSaveAndDoesNotCountTwice() {
        var year = new FlowerYear();
        year.observe(3.5);
        long lastHarvest = year.year();
        year.observe(4);
        year.observe(2);
        assertEquals(lastHarvest, year.year());
        year.setDirty(false);
        year.observe(11.9);
        assertTrue(year.isDirty(), "winter rollover marker must reach the SavedData writer");
        var restored = FlowerYear.load(year.save(new CompoundTag()));
        assertFalse(restored.available(), "stored phase is not a live observation after restart");
        restored.setDirty(false);
        restored.observe(0);
        assertTrue(restored.isDirty(), "incremented harvest year must reach the SavedData writer");
        restored.observe(.1);
        restored.observe(1);
        assertEquals(lastHarvest + 1, restored.year());
        assertEquals(restored.year(), FlowerYear.load(restored.save(new CompoundTag())).year());
    }

    @Test void unavailableCalendarImmediatelyClosesHarvestWithoutChangingEpoch() {
        var year = new FlowerYear();
        var window = new BloomWindow("wildflower", 4, 5);
        assertFalse(window.canPick(year.phase(), year.year(), -1));
        year.observe(4.2);
        assertTrue(window.canPick(year.phase(), year.year(), -1));
        var saved = year.save(new CompoundTag());
        year.setDirty(false);
        year.observe(FlowerYear.UNAVAILABLE);
        assertFalse(year.available());
        assertFalse(window.canPick(year.phase(), year.year(), -1));
        assertFalse(year.isDirty(), "transient invalidity must not overwrite the stored rollover marker");
        assertEquals(saved, year.save(new CompoundTag()));
        var loaded = FlowerYear.load(saved);
        assertFalse(window.canPick(loaded.phase(), loaded.year(), -1));
        loaded.observe(4.2);
        assertTrue(window.canPick(loaded.phase(), loaded.year(), -1));
    }
}
