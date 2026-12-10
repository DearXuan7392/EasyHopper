package com.dearxuan.easyhopper.platform;

public class Services {

    public static final IPlatformHelper PLATFORM = loadPlatformHelper();

    private static IPlatformHelper loadPlatformHelper() {
        ClassLoader loader = Services.class.getClassLoader();
        String helperName = "com.dearxuan.easyhopper.platform.NeoForgePlatformHelper";
        try {
            Class.forName("net.fabricmc.loader.api.FabricLoader", false, loader);
            helperName = "com.dearxuan.easyhopper.platform.FabricPlatformHelper";
        } catch (ClassNotFoundException ignored) {
        }

        try {
            return (IPlatformHelper) Class.forName(helperName, true, loader)
                    .getDeclaredConstructor().newInstance();
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("Failed to load platform helper: " + helperName, e);
        }
    }
}
