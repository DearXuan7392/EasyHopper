package com.dearxuan.easyhopper.server.logic.mixin;

import com.dearxuan.easyhopper.server.config.ServerConfig;
import com.dearxuan.easyhopper.server.logic.impl.IHopperBlockEntityImpl;
import com.llamalad7.mixinextras.injector.ModifyExpressionValue;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.NonNullList;
import net.minecraft.world.Container;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.HopperBlock;
import net.minecraft.world.level.block.entity.BlockEntityTypes;
import net.minecraft.world.level.block.entity.Hopper;
import net.minecraft.world.level.block.entity.HopperBlockEntity;
import net.minecraft.world.level.block.entity.RandomizableContainerBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.jetbrains.annotations.NotNull;
import org.spongepowered.asm.mixin.Implements;
import org.spongepowered.asm.mixin.Interface;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.ModifyVariable;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.function.BooleanSupplier;

@Mixin(value = HopperBlockEntity.class, priority = 500)
@Implements(@Interface(iface = IHopperBlockEntityImpl.class, prefix = "impl$"))
public abstract class HopperBlockEntityMixin extends RandomizableContainerBlockEntity implements Hopper, IHopperBlockEntityImpl {

    @Shadow
    private int cooldownTime;
    @Shadow
    private Direction facing;
    @Shadow
    private NonNullList<ItemStack> items;

    protected HopperBlockEntityMixin(BlockPos worldPosition, BlockState blockState) {
        super(BlockEntityTypes.HOPPER, worldPosition, blockState);
        this.items = NonNullList.withSize(5, ItemStack.EMPTY);
        this.cooldownTime = -1;
        this.facing = (Direction)blockState.getValue(HopperBlock.FACING);
    }

    @Shadow
    private static boolean ejectItems(Level level, BlockPos pos, HopperBlockEntity blockEntity) {
        return false;
    }

    /**
     * inject to the setCooldown method,
     * modify the cooldown time of the transfer
     *
     * @param value the cooldown time to set
     * @return the cooldown time after modification
     */
    @ModifyVariable(
            method = "setCooldown",
            at = @At(value = "HEAD", ordinal = 0),
            argsOnly = true
    )
    private int modifySetCooldown(int value) {
        if (value > 0) {
            return value - HopperBlockEntity.MOVE_ITEM_SPEED + ServerConfig.INSTANCE.HOPPER_TRANSFER_COOLDOWN;
        } else {
            return 0;
        }
    }

    /**
     * inject to the tryMoveItems method,
     * to transfer more items at once
     *
     * Both loops stop at the first failure: within the same tick the hopper and
     * the neighbour containers cannot change, so retrying a failed transfer can
     * never succeed and would only repeat container/entity lookups.
     *
     * @param level       the world
     * @param pos         the position of the hopper
     * @param state       the state of the hopper
     * @param entity the hopper block entity
     * @param action   the validator to check if the transfer is valid
     * @param cir         the callback info returnable
     */
    @Inject(
            method = "tryMoveItems",
            at = @At(value = "HEAD"),
            cancellable = true
    )
    private static void injectTryMoveItems(
            Level level,
            BlockPos pos,
            BlockState state,
            HopperBlockEntity entity,
            BooleanSupplier action,
            CallbackInfoReturnable<Boolean> cir
    ) {
        if (level.isClientSide()) {
            cir.setReturnValue(false);
            return;
        } else {
            IHopperBlockEntityMixin iHopperBlockEntity = (IHopperBlockEntityMixin) entity;
            if (!iHopperBlockEntity.invokeIsOnCooldown() && (Boolean)state.getValue(HopperBlock.ENABLED)) {
                boolean changed = false;
                int inputTimes = 0, outputTimes = 0;
                while (outputTimes++ < ServerConfig.INSTANCE.HOPPER_OUTPUT_COUNT && !entity.isEmpty()) {
                    boolean ejected = ejectItems(level, pos, entity);
                    changed |= ejected;
                    if (!ejected) {
                        break;
                    }
                }

                while (inputTimes++ < ServerConfig.INSTANCE.HOPPER_INPUT_COUNT && !iHopperBlockEntity.invokeInventoryFull()) {
                    boolean sucked = action.getAsBoolean();
                    changed |= sucked;
                    if (!sucked) {
                        break;
                    }
                }

                if (changed || ServerConfig.INSTANCE.HOPPER_EXTRACT_COOLDOWN) {
                    iHopperBlockEntity.invokeSetCooldown(8);
                    if (changed) {
                        setChanged(level, pos, state);
                    }
                    cir.setReturnValue(true);
                    return;
                }
            }
            cir.setReturnValue(false);
            return;
        }
    }

    /**
     * Modify the item read from the source container when taking items in,
     * to make the last slot of another hopper treated as empty while filtering
     */
    @ModifyExpressionValue(
            method = "tryTakeInItemFromSlot",
            at = @At(value = "INVOKE", target = "Lnet/minecraft/world/Container;getItem(I)Lnet/minecraft/world/item/ItemStack;")
    )
    private static ItemStack modifyGetItemFromSlot(
            ItemStack original,
            @Local(argsOnly = true) Container container,
            @Local(argsOnly = true) int slot
    ) {
        if (ServerConfig.INSTANCE.HOPPER_FILTERING && container instanceof HopperBlockEntity && slot == 4) {
            return ItemStack.EMPTY;
        }
        return original;
    }

    /**
     * Modify the container size when ejecting items,
     * to make the hopper only eject first 4 items while filtering
     */
    @ModifyExpressionValue(
            method = "ejectItems",
            at = @At(value = "INVOKE", target = "Lnet/minecraft/world/level/block/entity/HopperBlockEntity;getContainerSize()I")
    )
    private static int modifyEjectContainerSize(
            int original,
            @Local(argsOnly = true) HopperBlockEntity self
    ) {
        return ((IHopperBlockEntityImpl) self).getContainerSizeAfterClassification();
    }

    /**
     * Modify the container size when items are put into a hopper,
     * to make the hopper only accept first 4 items while filtering
     */
    @ModifyExpressionValue(
            method = "addItem(Lnet/minecraft/world/Container;Lnet/minecraft/world/Container;Lnet/minecraft/world/item/ItemStack;Lnet/minecraft/core/Direction;)Lnet/minecraft/world/item/ItemStack;",
            at = @At(value = "INVOKE", target = "Lnet/minecraft/world/Container;getContainerSize()I")
    )
    private static int modifyAddItemContainerSize(
            int original,
            // addItem has two Container params (from, container), so pick the second one
            @Local(argsOnly = true, ordinal = 1) Container container
    ) {
        if (container instanceof HopperBlockEntity) {
            return ((IHopperBlockEntityImpl) container).getContainerSizeAfterClassification();
        }
        return original;
    }

    /**
     * Modify the isEmpty check when ejecting items,
     * if an item differs from the classified item,
     * it is treated as empty to avoid being transferred
     */
    @WrapOperation(
            method = "ejectItems",
            at = @At(value = "INVOKE", target = "Lnet/minecraft/world/item/ItemStack;isEmpty()Z")
    )
    private static boolean wrapEjectIsEmpty(
            ItemStack instance,
            Operation<Boolean> original,
            @Local(argsOnly = true) HopperBlockEntity self
    ) {
        return original.call(instance) || !((IHopperBlockEntityImpl) self).canTransferItem(instance);
    }

    /**
     * Check if the item can be placed in the slot
     *
     * @param slot  the slot to check
     * @param stack the item stack to check
     * @return `true` if the item can be placed in the slot else `false`
     */
    public boolean canPlaceItem(
            int slot,
            @NotNull ItemStack stack
    ) {
        if (ServerConfig.INSTANCE.HOPPER_FILTERING) {
            int lastSlot = this.getContainerSize() - 1;
            if (slot == lastSlot) {
                return false;
            }

            return this.canTransferItem(stack);
        }
        return true;
    }

    /**
     * Rewrite isEmpty() in RandomizableContainerBlockEntity
     *
     * @return `true` if the hopper is empty else `false`
     */
    public boolean isEmpty() {
        this.unpackLootTable(null);
        int maxSlot = this.getContainerSize();
        if (ServerConfig.INSTANCE.HOPPER_FILTERING) {
            --maxSlot;
        }

        for (int i = 0; i < maxSlot; ++i) {
            if (!this.getItem(i).isEmpty()) {
                return false;
            }
        }
        return true;
    }

    /**
     * Inject the inventoryFull method,
     * to make the hopper only accept first 4 items
     *
     * @param cir the callback info returnable
     */
    @Inject(
            method = "inventoryFull",
            at = @At("HEAD"),
            cancellable = true
    )
    public void injectInventoryFull(CallbackInfoReturnable<Boolean> cir) {
        int maxSlot = this.getContainerSize();
        if (ServerConfig.INSTANCE.HOPPER_FILTERING) {
            --maxSlot;
        }

        for (int i = 0; i < maxSlot; ++i) {
            ItemStack itemStack = this.getItem(i);
            if (itemStack.isEmpty() || itemStack.getCount() != itemStack.getMaxStackSize()) {
                cir.setReturnValue(false);
                return;
            }
        }
        cir.setReturnValue(true);
    }

    @NotNull
    public ItemStack impl$getClassifiedItemStack() {
        if (ServerConfig.INSTANCE.HOPPER_FILTERING) {
            return this.getItem(this.getContainerSize() - 1);
        }
        return ItemStack.EMPTY;
    }

    public boolean impl$canTransferItem(ItemStack itemStack) {
        ItemStack classifiedItemStack = this.getClassifiedItemStack();
        return classifiedItemStack.isEmpty() || ItemStack.isSameItem(classifiedItemStack, itemStack);
    }

    public int impl$getContainerSizeAfterClassification() {
        if (ServerConfig.INSTANCE.HOPPER_FILTERING) {
            return this.getContainerSize() - 1;
        }
        return this.getContainerSize();
    }
}
