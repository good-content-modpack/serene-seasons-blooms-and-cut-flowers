package com.goodcontent.seasonalblooms;

import com.google.gson.JsonParser;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.Supplier;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.PlaceOnWaterBlockItem;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.FeaturePlaceContext;
import net.minecraft.world.level.levelgen.feature.configurations.SimpleBlockConfiguration;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.event.BuildCreativeModeTabContentsEvent;
import net.minecraftforge.event.TickEvent;
import net.minecraftforge.event.level.LevelEvent;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext;
import net.minecraftforge.registries.DeferredRegister;
import net.minecraftforge.registries.ForgeRegistries;
import net.minecraftforge.registries.RegistryObject;

@Mod(SeasonalFlora.ID)
public final class SeasonalFlora {
    static final String ID = "seasonal_blooms";
    private static final DeferredRegister<Block> BLOCKS = DeferredRegister.create(ForgeRegistries.BLOCKS, ID);
    private static final DeferredRegister<Item> ITEMS = DeferredRegister.create(ForgeRegistries.ITEMS, ID);
    private static final DeferredRegister<BlockEntityType<?>> ENTITIES = DeferredRegister.create(ForgeRegistries.BLOCK_ENTITY_TYPES, ID);
    private static final DeferredRegister<Feature<?>> FEATURES = DeferredRegister.create(ForgeRegistries.FEATURES, ID);
    private static final List<Supplier<Plant.Picked>> PICKED = new ArrayList<>();
    static final RegistryObject<BlockEntityType<Plant.Harvest>> HARVEST = ENTITIES.register("harvest", () ->
            BlockEntityType.Builder.of(Plant.Harvest::new, PICKED.stream().map(Supplier::get).toArray(Block[]::new)).build(null));
    // Workers may read this snapshot but never access SavedData or the Serene Seasons provider.
    private static volatile double generationPhase = FlowerYear.UNAVAILABLE;

    public SeasonalFlora(FMLJavaModLoadingContext context) throws java.io.IOException {
        var bus = context.getModEventBus();
        try (var reader = new InputStreamReader(Objects.requireNonNull(SeasonalFlora.class.getResourceAsStream(
                "/flora_catalogue.json")), StandardCharsets.UTF_8)) {
            JsonParser.parseReader(reader).getAsJsonObject().entrySet().forEach(entry -> {
                var obj = entry.getValue().getAsJsonObject();
                register(entry.getKey(), new BloomWindow(obj.get("form").getAsString(),
                        obj.get("start").getAsInt(), obj.get("end").getAsInt()));
            });
        }
        FEATURES.register("patch", Patch::new);
        BLOCKS.register(bus);
        ITEMS.register(bus);
        ENTITIES.register(bus);
        FEATURES.register(bus);
        bus.addListener(this::tab);
        MinecraftForge.EVENT_BUS.addListener(this::tick);
        MinecraftForge.EVENT_BUS.addListener(this::load);
        MinecraftForge.EVENT_BUS.addListener(this::unload);
    }

    private static void register(String name, BloomWindow window) {
        var cut = ITEMS.register("cut_" + name, () -> new Item(new Item.Properties()));
        var picked = BLOCKS.register("picked_" + name, () -> new Plant.Picked(window, cut,
                () -> (Plant) ForgeRegistries.BLOCKS.getValue(new net.minecraft.resources.ResourceLocation(ID, name))));
        PICKED.add(picked);
        var plant = BLOCKS.register(name, () -> new Plant(window, cut, picked));
        ITEMS.register(name, () -> window.form().equals("aquatic")
                ? new PlaceOnWaterBlockItem(plant.get(), new Item.Properties())
                : new BlockItem(plant.get(), new Item.Properties()));
    }

    private void tab(BuildCreativeModeTabContentsEvent event) {
        if (event.getTabKey() == CreativeModeTabs.NATURAL_BLOCKS) ITEMS.getEntries().forEach(e -> event.accept(e.get()));
    }

    private void tick(TickEvent.LevelTickEvent event) {
        if (event.phase == TickEvent.Phase.END && event.level instanceof ServerLevel level
                && level.dimension() == Level.OVERWORLD) sync(level);
    }

    private void load(LevelEvent.Load event) {
        if (event.getLevel() instanceof ServerLevel level && level.dimension() == Level.OVERWORLD) sync(level);
    }

    private void unload(LevelEvent.Unload event) {
        if (event.getLevel() instanceof ServerLevel level && level.dimension() == Level.OVERWORLD)
            generationPhase = FlowerYear.UNAVAILABLE;
    }

    private static void sync(ServerLevel level) {
        var clock = FlowerYear.get(level);
        clock.update(level);
        generationPhase = clock.phase();
    }

    private static final class Patch extends Feature<SimpleBlockConfiguration> {
        Patch() { super(SimpleBlockConfiguration.CODEC); }
        @Override public boolean place(FeaturePlaceContext<SimpleBlockConfiguration> ctx) {
            var world = ctx.level();
            if (world.getLevel().dimension() != Level.OVERWORLD) return false;
            var rng = ctx.random();
            var block = ctx.config().toPlace().getState(rng, ctx.origin()).getBlock();
            if (!(block instanceof Plant plant) || plant instanceof Plant.Picked) return false;
            var state = plant.at(generationPhase, false);
            int placed = 0;
            for (int i = 0; i < 8; i++) {
                BlockPos column = ctx.origin().offset(rng.nextInt(7) - 3, 0, rng.nextInt(7) - 3);
                var pos = world.getHeightmapPos(Heightmap.Types.WORLD_SURFACE_WG, column);
                if (world.isEmptyBlock(pos) && state.canSurvive(world, pos) && world.setBlock(pos, state, 2)) placed++;
            }
            return placed > 0;
        }
    }
}
