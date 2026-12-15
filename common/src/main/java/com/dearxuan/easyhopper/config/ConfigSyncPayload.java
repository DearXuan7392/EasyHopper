package com.dearxuan.easyhopper.config;

import com.dearxuan.easyhopper.Constants;
import com.dearxuan.easyhopper.platform.Services;
import com.google.gson.Gson;
import net.minecraft.network.FriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

public record ConfigSyncPayload(String modVersion, String jsonConfig, boolean hasPermission) implements CustomPacketPayload {

    public static final Type<ConfigSyncPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath(Constants.MOD_ID, "config_sync"));
    private static final Gson GSON = new Gson();

    public static final StreamCodec<FriendlyByteBuf, ConfigSyncPayload> CODEC = CustomPacketPayload.codec(
            ConfigSyncPayload::write,
            ConfigSyncPayload::new
    );

    public ConfigSyncPayload(FriendlyByteBuf buf) {
        this(buf.readUtf(), buf.readUtf(), buf.readBoolean());
    }

    /**
     * C2S: 客户端推送配置到服务端, 权限由服务端判断
     */
    public ConfigSyncPayload(ModConfig config) {
        this(Services.PLATFORM.getModVersion(), GSON.toJson(config), false);
    }

    /**
     * S2C: 服务端同步配置到客户端, 附带该玩家的权限信息
     */
    public ConfigSyncPayload(ModConfig config, boolean hasPermission) {
        this(Services.PLATFORM.getModVersion(), GSON.toJson(config), hasPermission);
    }

    public void write(FriendlyByteBuf buf) {
        // 版本最先传输, 便于双端尽早发现版本不一致
        buf.writeUtf(this.modVersion);
        buf.writeUtf(this.jsonConfig);
        buf.writeBoolean(this.hasPermission);
    }

    public ModConfig toConfig() {
        try {
            return GSON.fromJson(this.jsonConfig, ModConfig.class);
        } catch (Exception e) {
            return new ModConfig();
        }
    }

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }
}
