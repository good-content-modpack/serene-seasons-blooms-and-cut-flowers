package com.goodcontent.seasonalblooms;

import java.util.List;
import java.util.function.Supplier;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.RandomSource;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.block.*;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.IntegerProperty;
import net.minecraft.world.level.material.PushReaction;
import net.minecraft.world.level.storage.loot.LootParams;
import net.minecraft.world.level.storage.loot.parameters.LootContextParams;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.VoxelShape;

class Plant extends BushBlock {
    private static final String YEAR = "LastFlowerYear";
    private static final IntegerProperty STAGE = IntegerProperty.create("stage", 0, 4);
    final boolean floating;
    private final BloomWindow window;
    private final Supplier<Item> cut;
    private final Supplier<Picked> picked;
    private final VoxelShape outline;

    Plant(BloomWindow window, Supplier<Item> cut, Supplier<Picked> picked) {
        super(Properties.of().noCollission().instabreak().sound(SoundType.GRASS).randomTicks()
                .pushReaction(PushReaction.DESTROY));
        this.window = window;
        this.cut = cut;
        this.picked = picked;
        floating = window.form().equals("aquatic");
        outline = switch (window.form()) {
            case "ground", "aquatic" -> box(1, 0, 1, 15, 5, 15);
            case "shrub" -> box(1, 0, 1, 15, 13, 15);
            case "tall" -> box(4, 0, 4, 12, 16, 12);
            case "wildflower" -> box(4, 0, 4, 12, 11, 12);
            default -> throw new IllegalArgumentException(window.form());
        };
    }

    @Override protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> builder) {
        builder.add(STAGE);
    }
    @Override public VoxelShape getShape(BlockState state, BlockGetter level, BlockPos pos, CollisionContext ctx) {
        return outline;
    }
    @Override public boolean canSurvive(BlockState state, LevelReader level, BlockPos pos) {
        var floor = level.getBlockState(pos.below());
        return floating ? floor.is(Blocks.WATER) && floor.getFluidState().isSource()
                && floor.getFluidState().is(FluidTags.WATER) : floor.is(BlockTags.DIRT) || floor.is(Blocks.FARMLAND);
    }
    BlockState at(double phase, boolean spent) {
        return defaultBlockState().setValue(STAGE, window.stage(phase, spent).ordinal());
    }
    @Override public BlockState getStateForPlacement(BlockPlaceContext context) {
        var stack = context.getItemInHand();
        boolean stamped = stack.hasTag() && stack.getTag().contains(YEAR);
        if (!(context.getLevel() instanceof ServerLevel level)) return (stamped ? picked.get() : this).defaultBlockState();
        var clock = FlowerYear.get(level);
        boolean spent = stamped && stack.getTag().getLong(YEAR) >= clock.year();
        return (spent ? picked.get() : this).at(clock.phase(), spent);
    }
    @Override public void randomTick(BlockState state, ServerLevel level, BlockPos pos, RandomSource rng) {
        var clock = FlowerYear.get(level);
        if (!clock.available()) return;
        boolean spent = lastPick(level, pos, clock) >= clock.year();
        Plant owner = spent ? this : unpicked();
        BlockState next = owner.at(clock.phase(), spent);
        if (state != next) level.setBlock(pos, next, UPDATE_CLIENTS);
    }
    Plant unpicked() { return this; }
    long lastPick(ServerLevel level, BlockPos pos, FlowerYear clock) { return -1; }

    @Override public InteractionResult use(BlockState state, Level level, BlockPos pos, Player player,
                                           InteractionHand hand, BlockHitResult hit) {
        if (!player.getItemInHand(hand).isEmpty() || !player.mayBuild() || hand != InteractionHand.MAIN_HAND
                || level.dimension() != Level.OVERWORLD) return InteractionResult.PASS;
        if (!(level instanceof ServerLevel server)) {
            // Serene Seasons supplies the synced client phase. There is no client-side
            // flower-year ledger, so a picked specimen never consumes a predicted click.
            return !(this instanceof Picked) && window.canPick(FlowerYear.livePhase(level), 0, -1)
                    ? InteractionResult.SUCCESS : InteractionResult.PASS;
        }
        var clock = FlowerYear.get(server);
        if (!clock.available() || !window.canPick(clock.phase(), clock.year(), lastPick(server, pos, clock))) return InteractionResult.PASS;
        // A previous year's picked block may not have received its next random tick yet.
        // With an offhand item, leave that use alone until the server restores the normal block.
        if (this instanceof Picked && !player.getOffhandItem().isEmpty()) return InteractionResult.PASS;
        // Consume the harvest on the server before granting the non-plantable item.
        var next = unpicked().picked.get().at(clock.phase(), true);
        // An unloaded specimen can still be in last year's identical picked state.
        if ((state != next && !level.setBlock(pos, next, UPDATE_ALL))
                || !(level.getBlockEntity(pos) instanceof Harvest record))
            return InteractionResult.FAIL;
        record.stamp(clock.year());
        var flower = new ItemStack(cut.get());
        if (!player.addItem(flower)) player.drop(flower, false);
        return InteractionResult.CONSUME;
    }

    @Override public List<ItemStack> getDrops(BlockState state, LootParams.Builder loot) {
        var stack = new ItemStack(unpicked());
        if (this instanceof Picked) {
            var data = loot.getOptionalParameter(LootContextParams.BLOCK_ENTITY);
            long year = data instanceof Harvest h && h.year >= 0 ? h.year : FlowerYear.get(loot.getLevel()).year();
            stack.getOrCreateTag().putLong(YEAR, year);
        }
        return List.of(stack);
    }

    /** Only a harvested plant needs storage. No ticking entity for wild patches. */
    static final class Picked extends Plant implements EntityBlock {
        private final Supplier<Plant> normal;
        Picked(BloomWindow window, Supplier<Item> cut, Supplier<Plant> normal) {
            super(window, cut, null);
            this.normal = normal;
        }
        @Override Plant unpicked() { return normal.get(); }
        @Override public ItemStack getCloneItemStack(BlockGetter level, BlockPos pos, BlockState state) {
            return new ItemStack(unpicked());
        }
        @Override public BlockEntity newBlockEntity(BlockPos pos, BlockState state) { return new Harvest(pos, state); }
        @Override public void setPlacedBy(Level level, BlockPos pos, BlockState state, LivingEntity placer, ItemStack stack) {
            if (level instanceof ServerLevel server && level.getBlockEntity(pos) instanceof Harvest data)
                data.stamp(FlowerYear.get(server).year());
        }
        @Override long lastPick(ServerLevel level, BlockPos pos, FlowerYear clock) {
            if (!(level.getBlockEntity(pos) instanceof Harvest h)) return clock.year();
            // Old and command-placed picked states may not yet own an epoch. Stamp
            // exactly once so they can regrow on the next real annual rollover.
            if (h.year < 0 && clock.available()) h.stamp(clock.year());
            return h.year < 0 ? clock.year() : h.year;
        }
    }

    static final class Harvest extends BlockEntity {
        private long year = -1;
        Harvest(BlockPos pos, BlockState state) { super(SeasonalFlora.HARVEST.get(), pos, state); }
        void stamp(long current) { year = current; setChanged(); }
        @Override public void load(CompoundTag tag) { super.load(tag); year = tag.contains(YEAR) ? tag.getLong(YEAR) : -1; }
        @Override protected void saveAdditional(CompoundTag tag) { super.saveAdditional(tag); tag.putLong(YEAR, year); }
    }
}
