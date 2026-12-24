package com.goodcontent.seasonalbloomsfixture;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraftforge.common.MinecraftForge;
import net.minecraftforge.common.util.FakePlayerFactory;
import net.minecraftforge.event.TickEvent;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.registries.ForgeRegistries;
import sereneseasons.api.season.SeasonHelper;
import sereneseasons.season.SeasonHandler;

/** Test-only mod. Two runs in the same disposable world exercise serialization across JVMs. */
@Mod("flora_fixture")
public class HarvestFixture {
    private final String mode = System.getProperty("flora.disposableFixture", "");
    private int tick;

    public HarvestFixture() {
        if (!mode.equals("first") && !mode.equals("restart")) throw new IllegalStateException("Fixture mode required");
        MinecraftForge.EVENT_BUS.addListener(this::onTick);
    }

    private void onTick(TickEvent.LevelTickEvent event) {
        if (event.phase != TickEvent.Phase.START || !(event.level instanceof ServerLevel level)
                || level.dimension() != Level.OVERWORLD || tick > 14) return;
        tick++;
        var pos = level.getSharedSpawnPos().atY(280);
        boolean first = mode.equals("first");
        if (tick == 5 || tick == 9 || tick == 11 || tick == 13) {
            if (first && tick != 5) return;
            var clock = SeasonHandler.getSeasonSavedData(level);
            int duration = SeasonHelper.getSeasonState(level).getSubSeasonDuration();
            clock.seasonCycleTicks = (tick == 9 ? 11 : tick == 11 ? 0 : 4) * duration;
            clock.setDirty();
        }
        if (tick != 7 && (first || tick != 14)) return;
        var normal = ForgeRegistries.BLOCKS.getValue(id("cinder_poppy"));
        var picked = ForgeRegistries.BLOCKS.getValue(id("picked_cinder_poppy"));
        var cut = ForgeRegistries.ITEMS.getValue(id("cut_cinder_poppy"));
        var player = FakePlayerFactory.getMinecraft(level);
        player.getInventory().clearContent();
        var hand = InteractionHand.MAIN_HAND;
        var plant = pos.east();
        if (first) {
            level.setBlockAndUpdate(pos.below(), Blocks.DIRT.defaultBlockState());
            level.setBlockAndUpdate(plant.below(), Blocks.DIRT.defaultBlockState());
            level.setBlockAndUpdate(pos, normal.defaultBlockState());
            level.getBlockState(pos).randomTick(level,pos,level.random);
            level.getBlockState(pos).use(level,player,hand,hit(pos));
            require(level.getBlockState(pos).is(picked) && player.getInventory().countItem(cut) == 1 && !(cut instanceof BlockItem), "cut");
            player.getInventory().clearContent();
            var drops = Block.getDrops(level.getBlockState(pos), level, pos, level.getBlockEntity(pos));
            require(drops.size() == 1 && drops.get(0).is(normal.asItem()) && drops.get(0).hasTag(), "stamped drop");
            level.removeBlock(pos, false);
            var stack = drops.get(0);
            player.setItemInHand(hand,stack);
            ((BlockItem)stack.getItem()).place(new BlockPlaceContext(player,hand,stack,hit(plant.below())));
            player.setItemInHand(hand,ItemStack.EMPTY);
        }
        require(level.getBlockState(plant).is(picked) && level.getBlockEntity(plant) != null, "picked state");
        level.getBlockState(plant).use(level,player,hand,hit(plant));
        require(player.getInventory().countItem(cut) == (tick == 14 ? 1 : 0), "annual lock");
        if (first || tick == 14) System.out.println("FLORA_FIXTURE_OK " + mode);
    }
    private static BlockHitResult hit(BlockPos pos) {
        return new BlockHitResult(Vec3.atCenterOf(pos),Direction.UP,pos,false);
    }
    private static ResourceLocation id(String name) { return new ResourceLocation("seasonal_blooms", name); }
    private static void require(boolean value, String step) {
        if (!value) throw new AssertionError("FLORA_FIXTURE_FAILED: " + step);
    }
}
