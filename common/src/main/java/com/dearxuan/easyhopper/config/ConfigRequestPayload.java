package com.dearxuan.easyhopper.config;

import com.dearxuan.easyhopper.Constants;
import com.dearxuan.easyhopper.platform.Services;
import net.minecraft.network.FriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

import java.util.Objects;

/**
 * C2S: 客户端请求服务端同步配置和权限信息
 * 当玩家打开配置界面时发送, 服务端以 ConfigSyncPayload 响应
 */
public record ConfigRequestPayload(String modVersion) implements CustomPacketPayload {

    public static final Type<ConfigRequestPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath(Constants.MOD_ID, "config_request"));
    public static final StreamCodec<FriendlyByteBuf, ConfigRequestPayload> CODEC = CustomPacketPayload.codec(
            ConfigRequestPayload::write,
            ConfigRequestPayload::new
    );

    /**
     * 发送方构造, 自动携带当前端 mod 版本
     */
    public ConfigRequestPayload() {
        this(Services.PLATFORM.getModVersion());
    }

    public ConfigRequestPayload(FriendlyByteBuf buf) {
        this(buf.readUtf());
    }

    public void write(FriendlyByteBuf buf) {
        buf.writeUtf(this.modVersion);
    }

    /**
     * 对端携带的 mod 版本是否与当前端一致
     */
    public boolean versionMatches() {
        return Objects.equals(this.modVersion, Services.PLATFORM.getModVersion());
    }

    @Override
    public Type<? extends CustomPacketPayload> type() {
        return TYPE;
    }
}
