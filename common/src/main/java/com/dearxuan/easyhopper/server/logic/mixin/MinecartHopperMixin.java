package com.dearxuan.easyhopper.server.logic.mixin;

import com.dearxuan.easyhopper.server.config.ServerConfig;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.vehicle.minecart.AbstractMinecartContainer;
import net.minecraft.world.entity.vehicle.minecart.MinecartHopper;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.Hopper;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(value = MinecartHopper.class, priority = 500)
public abstract class MinecartHopperMixin extends AbstractMinecartContainer implements Hopper {

    @Unique
    private int easyHopper$cooldown = 0;

    protected MinecartHopperMixin(EntityType<?> type, Level level) {
        super(type, level);
    }

    /**
     * Count ticks only, never cancel the tick itself:
     * vanilla tick() drives the minecart physics (movement, portal, etc.),
     * which must keep running while the hopper is throttled.
     *
     * @param ci the callback info
     */
    @Inject(
            method = "tick",
            at = @At("HEAD")
    )
    private void easyHopper$decrementCooldown(CallbackInfo ci) {
        --this.easyHopper$cooldown;
    }

    /**
     * Throttle item consumption only. tryConsumeItems is called both from tick()
     * and from makeStepAlongTrack(), so cancelling it here covers both call sites
     * and keeps the vanilla consumedItemThisFrame guard intact.
     *
     * @param ci the callback info
     */
    @Inject(
            method = "tryConsumeItems",
            at = @At("HEAD"),
            cancellable = true
    )
    private void easyHopper$throttleConsumeItems(CallbackInfo ci) {
        if (this.easyHopper$cooldown > 0) {
            ci.cancel();
        } else {
            this.easyHopper$cooldown = ServerConfig.INSTANCE.HOPPER_MINECART_TRANSFER_COOLDOWN;
        }
    }
}
