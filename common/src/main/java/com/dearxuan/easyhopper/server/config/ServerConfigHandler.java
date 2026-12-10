package com.dearxuan.easyhopper.server.config;

import com.dearxuan.easyhopper.Constants;
import com.dearxuan.easyhopper.config.ConfigManager;
import com.dearxuan.easyhopper.config.ConfigSyncPayload;
import com.dearxuan.easyhopper.config.ModConfig;
import com.dearxuan.easyhopper.platform.Services;
import com.dearxuan.easyhopper.utils.PlayerUtil;
import net.minecraft.server.level.ServerPlayer;

import java.util.Objects;

/**
 * 服务端配置处理器, 处理客户端推送的配置修改
 * 仅依赖服务端安全的类, 避免引入客户端类导致加载异常
 */
public class ServerConfigHandler {

    /**
     * 对比对端与本端的 mod 版本, 不一致时打印日志警告
     * 服务端无设置界面, 因此仅日志警告
     *
     * @param remoteSide   对端类型描述, 如 "client"
     * @param remoteVersion 对端携带的 mod 版本
     */
    public static void warnVersionMismatch(String remoteSide, String remoteVersion) {
        String localVersion = Services.PLATFORM.getModVersion();
        if (!Objects.equals(remoteVersion, localVersion)) {
            Constants.LOG.warn(
                    "EasyHopper version mismatch: {} version {}, local version {}. Some features may not work correctly.",
                    remoteSide, remoteVersion, localVersion
            );
        }
    }

    /**
     * 处理客户端推送的配置修改 (C2S)
     * 检查版本一致性, 检查权限, 应用配置, 打印日志
     *
     * @param player  发起修改的玩家
     * @param payload 携带新配置的数据包
     * @return 权限不足时返回 false, 成功应用配置返回 true
     */
    public static boolean applyConfigFromPlayer(ServerPlayer player, ConfigSyncPayload payload) {
        warnVersionMismatch("client", payload.modVersion());
        if (!PlayerUtil.hasPermissionToPushConfig(player)) {
            Constants.LOG.warn(
                    "Player {} attempted to modify config without permission",
                    player.getName().getString()
            );
            return false;
        }
        ModConfig config = payload.toConfig();
        ServerConfig.INSTANCE = config;
        ConfigManager.save(config);

        Constants.LOG.info(
                "Config modified by player {} ({}). New values: transferCooldown={}, inputCount={}, outputCount={}, filtering={}, extractCooldown={}, minecartCooldown={}, allowOpModify={}",
                player.getName().getString(),
                player.getUUID(),
                config.HOPPER_TRANSFER_COOLDOWN,
                config.HOPPER_INPUT_COUNT,
                config.HOPPER_OUTPUT_COUNT,
                config.HOPPER_FILTERING,
                config.HOPPER_EXTRACT_COOLDOWN,
                config.HOPPER_MINECART_TRANSFER_COOLDOWN,
                config.ALLOW_OP_MODIFY
        );
        return true;
    }
}