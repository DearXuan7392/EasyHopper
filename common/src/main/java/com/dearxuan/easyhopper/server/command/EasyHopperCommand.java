package com.dearxuan.easyhopper.server.command;

import com.dearxuan.easyhopper.Constants;
import com.dearxuan.easyhopper.config.ConfigManager;
import com.dearxuan.easyhopper.config.ModConfig;
import com.dearxuan.easyhopper.config.retention.EasyConfig;
import com.dearxuan.easyhopper.config.retention.Value;
import com.dearxuan.easyhopper.server.config.ServerConfig;
import com.dearxuan.easyhopper.utils.PlayerUtil;
import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.BoolArgumentType;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.mojang.brigadier.builder.RequiredArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.suggestion.SuggestionProvider;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;

/**
 * /easyhopper command: view and modify config values in game.
 * Reuses @EasyConfig annotations as the single source of truth for keys, ranges and in-game editability.
 * The command tree is built via reflection so new annotated config fields are picked up automatically.
 */
public class EasyHopperCommand {

    private static final ModConfig DEFAULTS = new ModConfig();

    private static final SuggestionProvider<CommandSourceStack> SUGGEST_KEYS = (context, builder) -> {
        for (Field field : configFields()) {
            builder.suggest(field.getName());
        }
        return builder.buildFuture();
    };

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        LiteralArgumentBuilder<CommandSourceStack> root = Commands.literal("easyhopper")
                .executes(context -> showAllConfig(context.getSource()))
                .then(Commands.literal("get")
                        .executes(context -> showAllConfig(context.getSource()))
                        .then(Commands.argument("key", StringArgumentType.word())
                                .suggests(SUGGEST_KEYS)
                                .executes(context -> showConfig(context.getSource(), StringArgumentType.getString(context, "key")))))
                .then(buildSetNode());
        dispatcher.register(root);
    }

    /**
     * Builds "set <key> <value>" per config field, so Brigadier validates
     * integer ranges and boolean format natively from the @Value annotation.
     * Also builds "set default" (reset all in-game editable entries) and
     * "set <key> default" (reset one entry); defaults come from the
     * ModConfig field initializers.
     */
    private static LiteralArgumentBuilder<CommandSourceStack> buildSetNode() {
        LiteralArgumentBuilder<CommandSourceStack> set = Commands.literal("set")
                .then(Commands.literal("default")
                        .executes(context -> resetAllConfigValues(context.getSource())));
        for (Field field : configFields()) {
            RequiredArgumentBuilder<CommandSourceStack, ?> value = field.getType() == boolean.class
                    ? Commands.argument("value", BoolArgumentType.bool())
                    : buildIntArgument(field);
            set.then(Commands.literal(field.getName())
                    .then(Commands.literal("default")
                            .executes(context -> resetConfigValue(context.getSource(), field)))
                    .then(value.executes(context -> applyConfigValue(context, field, context.getSource().getPlayer()))));
        }
        return set;
    }

    private static RequiredArgumentBuilder<CommandSourceStack, Integer> buildIntArgument(Field field) {
        Value value = field.getAnnotation(EasyConfig.class).value();
        return Commands.argument("value", IntegerArgumentType.integer((int) value.min(), (int) value.max()));
    }

    private static int showAllConfig(CommandSourceStack source) {
        ModConfig config = ServerConfig.INSTANCE;
        StringBuilder message = new StringBuilder(Component.translatable("easyhopper.command.get_header").getString());
        for (Field field : configFields()) {
            message.append("\n").append(field.getName()).append(" = ").append(readValue(field, config));
        }
        source.sendSuccess(() -> Component.literal(message.toString()), false);
        return configFields().size();
    }

    private static int showConfig(CommandSourceStack source, String key) {
        Field field = findField(key);
        if (field == null) {
            source.sendFailure(Component.translatable("easyhopper.command.unknown_key", key));
            return 0;
        }
        Object value = readValue(field, ServerConfig.INSTANCE);
        // Pass value as String: boolean args are mangled to 0/1 by network codec serialization
        source.sendSuccess(() -> Component.translatable(
                "easyhopper.command.get_value", field.getName(), String.valueOf(value)), false);
        return 1;
    }

    /**
     * Applies a validated config value, mirroring the config GUI path:
     * permission check -> editability check -> deep copy -> set field -> save.
     *
     * @return 1 on success, 0 on failure
     */
    private static int applyConfigValue(CommandContext<CommandSourceStack> context, Field field, ServerPlayer player) {
        CommandSourceStack source = context.getSource();
        if (!checkModifyPermission(source, player) || !checkEditable(source, field)) {
            return 0;
        }

        Object newValue = field.getType() == boolean.class
                ? BoolArgumentType.getBool(context, "value")
                : (Object) IntegerArgumentType.getInteger(context, "value");

        if (!writeConfig(source, field, player, newValue)) {
            return 0;
        }

        source.sendSuccess(() -> Component.translatable(
                "easyhopper.command.set_success", field.getName(), String.valueOf(newValue)), false);
        return 1;
    }

    /**
     * Console (player == null) is treated as a server-level authority.
     *
     * @return true if the player may modify the server config
     */
    private static boolean checkModifyPermission(CommandSourceStack source, ServerPlayer player) {
        if (player != null && !PlayerUtil.hasPermissionToPushConfig(player)) {
            source.sendFailure(Component.translatable("easyhopper.command.no_permission"));
            return false;
        }
        return true;
    }

    private static boolean checkEditable(CommandSourceStack source, Field field) {
        if (!field.getAnnotation(EasyConfig.class).canModifyInGame()) {
            source.sendFailure(Component.translatable("easyhopper.config.edit_in_config_only"));
            return false;
        }
        return true;
    }

    /**
     * Persists a config value via deep copy, mirroring the config GUI path.
     *
     * @return true on success
     */
    private static boolean writeConfig(CommandSourceStack source, Field field, ServerPlayer player, Object newValue) {
        try {
            ModConfig config = ServerConfig.deepCopy(ServerConfig.INSTANCE);
            field.setAccessible(true);
            if (field.getType() == boolean.class) {
                field.setBoolean(config, (boolean) newValue);
            } else {
                field.setInt(config, (int) newValue);
            }
            ServerConfig.INSTANCE = config;
            ConfigManager.save(config);
        } catch (Exception e) {
            Constants.LOG.error("Failed to modify config {} via command", field.getName(), e);
            source.sendFailure(Component.translatable("easyhopper.command.set_failed"));
            return false;
        }

        Constants.LOG.info(
                "Config modified via /easyhopper by {}: {} = {}",
                player != null ? player.getName().getString() : "console",
                field.getName(),
                newValue
        );
        return true;
    }

    /**
     * Resets one config entry to its default value, mirroring the config GUI path:
     * permission check -> editability check -> deep copy -> set field -> save.
     *
     * @return 1 on success, 0 on failure
     */
    private static int resetConfigValue(CommandSourceStack source, Field field) {
        ServerPlayer player = source.getPlayer();
        if (!checkModifyPermission(source, player) || !checkEditable(source, field)) {
            return 0;
        }

        Object defaultValue = defaultValueOf(field);
        if (!writeConfig(source, field, player, defaultValue)) {
            return 0;
        }

        source.sendSuccess(() -> Component.translatable(
                "easyhopper.command.set_default_one", field.getName(), String.valueOf(defaultValue)), false);
        return 1;
    }

    /**
     * Resets every in-game editable config entry to its default value.
     * Entries marked canModifyInGame = false are skipped, matching the
     * editability rules of "set <key> <value>".
     *
     * @return the number of reset entries on success, 0 on failure
     */
    private static int resetAllConfigValues(CommandSourceStack source) {
        ServerPlayer player = source.getPlayer();
        if (!checkModifyPermission(source, player)) {
            return 0;
        }

        int count = 0;
        try {
            ModConfig config = ServerConfig.deepCopy(ServerConfig.INSTANCE);
            for (Field field : configFields()) {
                if (!field.getAnnotation(EasyConfig.class).canModifyInGame()) {
                    continue;
                }
                field.setAccessible(true);
                if (field.getType() == boolean.class) {
                    field.setBoolean(config, field.getBoolean(DEFAULTS));
                } else {
                    field.setInt(config, field.getInt(DEFAULTS));
                }
                count++;
            }
            ServerConfig.INSTANCE = config;
            ConfigManager.save(config);
        } catch (Exception e) {
            Constants.LOG.error("Failed to reset config to defaults via command", e);
            source.sendFailure(Component.translatable("easyhopper.command.set_failed"));
            return 0;
        }

        final int resetCount = count;
        source.sendSuccess(() -> Component.translatable(
                "easyhopper.command.set_default_all", resetCount), false);
        Constants.LOG.info(
                "Config reset to defaults via /easyhopper by {} ({} entries)",
                player != null ? player.getName().getString() : "console",
                resetCount
        );
        return resetCount;
    }

    private static Object defaultValueOf(Field field) {
        try {
            field.setAccessible(true);
            return field.get(DEFAULTS);
        } catch (Exception e) {
            Constants.LOG.error("Failed to read default value of config {}", field.getName(), e);
            return null;
        }
    }

    private static Object readValue(Field field, ModConfig config) {
        try {
            field.setAccessible(true);
            return field.get(config);
        } catch (Exception e) {
            Constants.LOG.error("Failed to read config value {}", field.getName(), e);
            return "error";
        }
    }

    private static Field findField(String key) {
        for (Field field : configFields()) {
            if (field.getName().equalsIgnoreCase(key)) {
                return field;
            }
        }
        return null;
    }

    private static List<Field> configFields() {
        List<Field> fields = new ArrayList<>();
        for (Field field : ModConfig.class.getDeclaredFields()) {
            if (field.isAnnotationPresent(EasyConfig.class)) {
                fields.add(field);
            }
        }
        return fields;
    }
}
