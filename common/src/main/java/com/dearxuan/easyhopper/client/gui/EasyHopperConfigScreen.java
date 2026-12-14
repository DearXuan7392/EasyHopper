package com.dearxuan.easyhopper.client.gui;

import com.dearxuan.easyhopper.client.net.NetManager;
import com.dearxuan.easyhopper.config.ModConfig;
import com.dearxuan.easyhopper.config.retention.EasyConfig;
import com.dearxuan.easyhopper.config.retention.Value;
import com.dearxuan.easyhopper.platform.Services;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.components.CycleButton;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.components.Tooltip;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.network.chat.CommonComponents;
import net.minecraft.network.chat.Component;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * EasyHopper 原生配置界面.
 *
 * <p>顶部为模式提示与版本不一致警告, 下方按 ModConfig 注解反射生成配置行:
 * 描述在左, 开关按钮或数值输入框在右. 游戏内不可修改、无权限或尚未同步完成的
 * 配置禁用; 控件值相对打开界面时的快照被修改则文字变绿.
 * 页面内容超出可视区时自动出现滚动条.</p>
 */
public class EasyHopperConfigScreen extends Screen {

    private static final int WIDGET_HEIGHT = 20;
    private static final int ROW_ADVANCE = 30;
    private static final int LABEL_HEIGHT = 9;
    private static final int CONTROL_WIDTH = 120;
    /**
     * 控件值与打开界面时的快照不一致时的文字颜色 (绿) 与一致时的输入框默认颜色.
     */
    private static final int MODIFIED_COLOR = 0xFF55FF55;
    /**
     * 输入无效时的警示颜色 (红).
     */
    private static final int INVALID_COLOR = 0xFFFF5555;

    private final Screen parent;
    private ModConfig config;
    /**
     * 打开界面时的配置快照, 用于检测控件是否被修改 (修改过的控件文字变绿).
     */
    private Map<String, Object> snapshot;
    /**
     * 是否需要重新加载配置 (首次打开或同步完成后重建界面时).
     */
    private boolean needsLoad = true;

    private boolean waitingSync;
    private boolean hasPermission;

    private int contentWidth;
    private int left;
    private int right;
    private int viewTop;
    private int viewBottom;
    private int contentHeight;
    private int maxScroll;
    private double scrollAmount;
    private boolean draggingThumb;

    private final List<ScrollEntry> scrollWidgets = new ArrayList<>();
    private final List<RowLabel> rowLabels = new ArrayList<>();
    private final List<IntRow> intRows = new ArrayList<>();
    private final List<BoolRow> boolRows = new ArrayList<>();

    private Button saveButton;
    private Button resetButton;

    private record ScrollEntry(AbstractWidget widget, int baseY) {
    }

    private record RowLabel(Component text, int baseY) {
    }

    private record IntRow(Field field, EditBox box, int min, int max, boolean editable, int original, int baseY) {
    }

    private record BoolRow(Field field, CycleButton<Boolean> button, boolean editable) {
    }

    public EasyHopperConfigScreen(Screen parent) {
        super(Component.translatable("easyhopper.title"));
        this.parent = parent;
    }

    @Override
    protected void init() {
        if (needsLoad) {
            config = CommonConfigGUI.getConfig();
            snapshot = buildSnapshot(config);
            needsLoad = false;
        }
        waitingSync = CommonConfigGUI.isInWorld() && !NetManager.isSyncCompleted();
        hasPermission = CommonConfigGUI.hasPermission();

        contentWidth = Math.min(300, this.width - 20);
        left = this.width / 2 - contentWidth / 2;
        right = this.width / 2 + contentWidth / 2;

        int buttonsY = this.height - 26;
        viewTop = 44;
        viewBottom = buttonsY - 10;

        scrollWidgets.clear();
        rowLabels.clear();
        intRows.clear();
        boolRows.clear();
        saveButton = null;
        resetButton = null;

        buildConfigList();

        maxScroll = Math.max(0, contentHeight - (viewBottom - viewTop));
        clampScroll();
        applyScroll();

        int third = (contentWidth - 8) / 3;

        Button cancelButton = Button.builder(Component.translatable("easyhopper.gui.cancel"), button -> this.onClose())
                .bounds(left, buttonsY, third, WIDGET_HEIGHT).build();
        addRenderableWidget(cancelButton);

        resetButton = Button.builder(Component.translatable("easyhopper.gui.reset_defaults"), button -> resetToDefaults())
                .bounds(left + third + 4, buttonsY, third, WIDGET_HEIGHT).build();
        resetButton.active = !waitingSync;
        addRenderableWidget(resetButton);

        saveButton = Button.builder(Component.translatable("easyhopper.gui.save"), button -> applyAndSaveConfig())
                .bounds(right - third, buttonsY, third, WIDGET_HEIGHT).build();
        saveButton.active = !waitingSync;
        addRenderableWidget(saveButton);
    }

    /**
     * 按注解反射生成配置行: 顶部提示与版本警告为纯文本行, 其后每个配置项一行
     * (描述在左, 开关或数值输入框在右), 布局与注解声明的字段顺序一致.
     */
    private void buildConfigList() {
        int y = viewTop;

        Component notice;
        if (waitingSync) {
            notice = Component.translatable("easyhopper.gui.notice.syncing");
        } else if (CommonConfigGUI.isInMultiplayer()) {
            notice = Component.translatable(hasPermission
                    ? "easyhopper.gui.notice.server_editable" : "easyhopper.gui.notice.server_readonly");
        } else {
            notice = Component.translatable("easyhopper.gui.notice.local");
        }
        rowLabels.add(new RowLabel(notice, y));
        y += LABEL_HEIGHT + 6;

        // 服务端与本端 mod 版本不一致时的警告
        if (CommonConfigGUI.isInWorld() && NetManager.isVersionMismatch()) {
            rowLabels.add(new RowLabel(Component.translatable("easyhopper.gui.version_mismatch",
                    NetManager.getServerModVersion(), Services.PLATFORM.getModVersion()), y));
            y += LABEL_HEIGHT + 6;
        }

        ModConfig defaultConfig = new ModConfig();
        for (Field field : ModConfig.class.getDeclaredFields()) {
            if (!field.isAnnotationPresent(EasyConfig.class)) {
                continue;
            }
            field.setAccessible(true);
            EasyConfig easyConfig = field.getAnnotation(EasyConfig.class);

            String nameKey = "easyhopper." + field.getName();
            String tooltipKey = easyConfig.tooltip().equals("<modid>.<name>.tooltip")
                    ? nameKey + ".tooltip" : easyConfig.tooltip();
            Component tooltip = Component.translatable(tooltipKey);
            if (!easyConfig.canModifyInGame()) {
                tooltip = tooltip.copy().append("\n").append(Component.translatable("easyhopper.config.edit_in_config_only"));
            }

            rowLabels.add(new RowLabel(Component.translatable(nameKey), y + (WIDGET_HEIGHT - LABEL_HEIGHT) / 2 + 1));

            // 在未同步完成前, 强制只读禁用; 同步完成后恢复编辑权限
            boolean editable = !waitingSync && easyConfig.canModifyInGame() && hasPermission;

            Class<?> type = field.getType();
            if (type == int.class || type == Integer.class) {
                y = addIntRow(field, easyConfig, tooltip, editable, defaultConfig, y);
            } else if (type == boolean.class || type == Boolean.class) {
                y = addBoolRow(field, tooltip, editable, y);
            }
        }

        contentHeight = y - viewTop;
    }

    private int addIntRow(Field field, EasyConfig easyConfig, Component tooltip, boolean editable,
                          ModConfig defaultConfig, int y) {
        Value valueAnno = easyConfig.value();
        int min = valueAnno.defined() ? (int) valueAnno.min() : Integer.MIN_VALUE;
        int max = valueAnno.defined() ? (int) valueAnno.max() : Integer.MAX_VALUE;
        int original = getFieldValueInt(field, config, getFieldValueInt(field, defaultConfig, 0));

        EditBox box = new EditBox(this.font, right - CONTROL_WIDTH, y, CONTROL_WIDTH, WIDGET_HEIGHT,
                Component.translatable("easyhopper." + field.getName()));
        box.setMaxLength(11);
        box.setValue(String.valueOf(original));
        box.setEditable(editable);
        box.setTooltip(Tooltip.create(tooltip));
        // 只允许输入数字与开头的负号, 其余字符输入后立即被剔除
        box.setResponder(value -> {
            String filtered = filterNumeric(value);
            if (!filtered.equals(value)) {
                box.setValue(filtered);
            }
        });
        addScrollable(box, y);
        intRows.add(new IntRow(field, box, min, max, editable, original, y));
        return y + ROW_ADVANCE;
    }

    private int addBoolRow(Field field, Component tooltip, boolean editable, int y) {
        CycleButton<Boolean> button = CycleButton.builder(
                        value -> value ? CommonComponents.OPTION_ON : CommonComponents.OPTION_OFF,
                        getFieldValueBoolean(field, config, false))
                .withValues(List.of(true, false))
                .displayOnlyValue()
                .create(right - CONTROL_WIDTH, y, CONTROL_WIDTH, WIDGET_HEIGHT,
                        Component.translatable("easyhopper." + field.getName()), (b, v) -> {
                        });
        button.active = editable;
        button.setTooltip(Tooltip.create(tooltip));
        addScrollable(button, y);
        boolRows.add(new BoolRow(field, button, editable));
        return y + ROW_ADVANCE;
    }

    private void addScrollable(AbstractWidget widget, int baseY) {
        scrollWidgets.add(new ScrollEntry(widget, baseY));
        // 只注册事件监听, 渲染由 extractRenderState 在滚动区内用 scissor 裁剪绘制
        addWidget(widget);
    }

    private Map<String, Object> buildSnapshot(ModConfig config) {
        Map<String, Object> result = new HashMap<>();
        for (Field field : ModConfig.class.getDeclaredFields()) {
            if (!field.isAnnotationPresent(EasyConfig.class)) {
                continue;
            }
            field.setAccessible(true);
            try {
                result.put(field.getName(), field.get(config));
            } catch (Exception ignored) {
            }
        }
        return result;
    }

    /**
     * 保存当前控件值并关闭界面.
     */
    private void applyAndSaveConfig() {
        saveConfigFromFields();
        CommonConfigGUI.saveConfig(config);
        this.onClose();
    }

    /**
     * 从控件读取值写回配置: 数值非法则恢复打开时的值, 超出范围则收紧到边界;
     * 不可编辑的配置保持原值.
     */
    private void saveConfigFromFields() {
        for (IntRow row : intRows) {
            if (!row.editable()) {
                continue;
            }
            setFieldValue(row.field(), config, Math.clamp(parseRowValue(row), row.min(), row.max()));
        }
        for (BoolRow row : boolRows) {
            if (row.editable()) {
                setFieldValue(row.field(), config, row.button().getValue());
            }
        }
    }

    private static int parseRowValue(IntRow row) {
        Integer value = parseRowValueOrNull(row);
        return value == null ? row.original() : value;
    }

    private static Integer parseRowValueOrNull(IntRow row) {
        try {
            return Integer.parseInt(row.box().getValue());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /**
     * 输入值无法解析或超出注解允许的范围时视为无效.
     */
    private static boolean isRowInvalid(IntRow row) {
        Integer value = parseRowValueOrNull(row);
        return value == null || value < row.min() || value > row.max();
    }

    /**
     * 剔除非数字字符, 负号仅保留开头的第一个.
     */
    private static String filterNumeric(String value) {
        StringBuilder result = new StringBuilder(value.length());
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c >= '0' && c <= '9' || c == '-' && result.isEmpty()) {
                result.append(c);
            }
        }
        return result.toString();
    }

    /**
     * 全部恢复默认: 将可编辑控件的值重置为默认值 (仅写入缓冲, 点击保存后才生效).
     */
    private void resetToDefaults() {
        ModConfig defaults = new ModConfig();
        for (IntRow row : intRows) {
            if (row.editable()) {
                row.box().setValue(String.valueOf(getFieldValueInt(row.field(), defaults, 0)));
            }
        }
        for (BoolRow row : boolRows) {
            if (row.editable()) {
                row.button().setValue(getFieldValueBoolean(row.field(), defaults, false));
            }
        }
    }

    @Override
    public void tick() {
        super.tick();
        // 监听服务器数据包更新: 同步完成后重载配置并重建界面, 恢复控件编辑权限
        if (waitingSync && NetManager.isSyncCompleted()) {
            needsLoad = true;
            this.rebuildWidgets();
            return;
        }
        updateModifiedColors();
        if (saveButton != null) {
            // 存在无效输入时禁止保存
            saveButton.active = !waitingSync && !hasInvalidRows();
        }
    }

    private boolean hasInvalidRows() {
        for (IntRow row : intRows) {
            if (isRowInvalid(row)) {
                return true;
            }
        }
        return false;
    }

    /**
     * 刷新控件文字颜色: 无效输入标红; 有效但与打开界面时的快照不一致则变绿, 恢复一致后变回默认.
     */
    private void updateModifiedColors() {
        for (IntRow row : intRows) {
            int color;
            if (isRowInvalid(row)) {
                color = INVALID_COLOR;
            } else {
                boolean modified = parseRowValue(row) != intSnapshot(row.field());
                color = modified ? MODIFIED_COLOR : EditBox.DEFAULT_TEXT_COLOR;
            }
            row.box().setTextColor(color);
        }
        for (BoolRow row : boolRows) {
            boolean modified = row.button().getValue() != boolSnapshot(row.field());
            row.button().setMessage(colored(row.button().getValue()
                    ? CommonComponents.OPTION_ON : CommonComponents.OPTION_OFF, modified));
        }
    }

    private int intSnapshot(Field field) {
        Object value = snapshot.get(field.getName());
        return value instanceof Integer integer ? integer : 0;
    }

    private boolean boolSnapshot(Field field) {
        Object value = snapshot.get(field.getName());
        return value instanceof Boolean b && b;
    }

    private static Component colored(Component base, boolean dirty) {
        return dirty ? base.copy().withStyle(style -> style.withColor(MODIFIED_COLOR)) : base;
    }

    private void clampScroll() {
        scrollAmount = Math.clamp(scrollAmount, 0, maxScroll);
    }

    /**
     * 按滚动偏移更新每个控件的实际位置与可见性 (控件允许布置在可视区之外).
     */
    private void applyScroll() {
        int offset = (int) Math.round(scrollAmount);
        for (ScrollEntry entry : scrollWidgets) {
            int y = entry.baseY() - offset;
            entry.widget().setY(y);
            entry.widget().visible = y + entry.widget().getHeight() > viewTop && y < viewBottom;
        }
    }

    @Override
    public boolean mouseScrolled(double x, double y, double scrollX, double scrollY) {
        if (maxScroll > 0 && y >= viewTop && y <= viewBottom) {
            scrollAmount -= scrollY * WIDGET_HEIGHT;
            clampScroll();
            applyScroll();
            return true;
        }
        return super.mouseScrolled(x, y, scrollX, scrollY);
    }

    @Override
    public boolean mouseClicked(MouseButtonEvent event, boolean doubleClick) {
        if (maxScroll > 0 && event.x() >= right + 4 && event.x() <= right + 10
                && event.y() >= viewTop && event.y() <= viewBottom) {
            draggingThumb = true;
            scrollThumbTo(event.y());
            return true;
        }
        return super.mouseClicked(event, doubleClick);
    }

    @Override
    public boolean mouseDragged(MouseButtonEvent event, double dx, double dy) {
        if (draggingThumb) {
            scrollThumbTo(event.y());
            return true;
        }
        return super.mouseDragged(event, dx, dy);
    }

    @Override
    public boolean mouseReleased(MouseButtonEvent event) {
        draggingThumb = false;
        return super.mouseReleased(event);
    }

    private void scrollThumbTo(double y) {
        double fraction = (y - viewTop) / (double) (viewBottom - viewTop);
        scrollAmount = fraction * maxScroll;
        clampScroll();
        applyScroll();
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor graphics, int mouseX, int mouseY, float a) {
        super.extractRenderState(graphics, mouseX, mouseY, a);

        // 滚动内容 (行标签 + 控件) 用 scissor 裁剪, 部分进入底部控制区的控件不会被画出去
        graphics.enableScissor(0, viewTop, this.width, viewBottom);
        int offset = (int) Math.round(scrollAmount);
        for (RowLabel label : rowLabels) {
            int y = label.baseY() - offset;
            if (y + LABEL_HEIGHT > viewTop && y < viewBottom) {
                // 以纯文本绘制, 使 lang 中的 § 颜色代码生效
                graphics.text(this.font, clipText(label.text().getString()), left, y, -1);
            }
        }
        for (ScrollEntry entry : scrollWidgets) {
            if (entry.widget().visible) {
                entry.widget().extractRenderState(graphics, mouseX, mouseY, a);
            }
        }
        // 无效输入的警告绘制在输入框正下方, 随内容一起滚动
        for (IntRow row : intRows) {
            if (row.box().visible && isRowInvalid(row)) {
                int y = row.baseY() - offset + WIDGET_HEIGHT + 1;
                if (y + LABEL_HEIGHT > viewTop && y < viewBottom) {
                    Component warning = Component.translatable("easyhopper.gui.invalid_value", row.min(), row.max());
                    graphics.text(this.font, clipText(warning.getString()), right - CONTROL_WIDTH, y, INVALID_COLOR);
                }
            }
        }
        graphics.disableScissor();

        graphics.centeredText(this.font, this.title, this.width / 2, 12, -1);
        drawScrollbar(graphics);
    }

    /**
     * 行文本超出内容区宽度时截断并追加省略号.
     */
    private String clipText(String text) {
        if (this.font.width(text) <= contentWidth) {
            return text;
        }
        return this.font.plainSubstrByWidth(text, contentWidth - 8) + "...";
    }

    private void drawScrollbar(GuiGraphicsExtractor graphics) {
        if (maxScroll <= 0) {
            return;
        }
        int trackX = right + 4;
        graphics.fill(trackX, viewTop, trackX + 6, viewBottom, 0xFF151515);
        int viewHeight = viewBottom - viewTop;
        int thumbHeight = Math.max(16, viewHeight * viewHeight / contentHeight);
        double fraction = (double) scrollAmount / maxScroll;
        int thumbY = viewTop + (int) ((viewHeight - thumbHeight) * fraction);
        graphics.fill(trackX, thumbY, trackX + 6, thumbY + thumbHeight, draggingThumb ? 0xFFAAAAAA : 0xFF7A7A7A);
    }

    @Override
    protected void repositionElements() {
        saveConfigFromFields();
        super.repositionElements();
    }

    @Override
    public void onClose() {
        if (this.minecraft != null && parent != null) {
            this.minecraft.gui.setScreen(parent);
        } else {
            super.onClose();
        }
    }

    private static int getFieldValueInt(Field field, Object instance, int defaultValue) {
        try {
            return field.getInt(instance);
        } catch (Exception e) {
            return defaultValue;
        }
    }

    private static boolean getFieldValueBoolean(Field field, Object instance, boolean defaultValue) {
        try {
            return field.getBoolean(instance);
        } catch (Exception e) {
            return defaultValue;
        }
    }

    private static void setFieldValue(Field field, Object instance, Object value) {
        try {
            field.set(instance, value);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}
