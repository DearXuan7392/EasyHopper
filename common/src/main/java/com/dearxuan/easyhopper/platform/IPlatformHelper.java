package com.dearxuan.easyhopper.platform;

public interface IPlatformHelper {

    /**
     * 获取本模组的版本号 (从平台加载器的模组元数据读取).
     *
     * @return 当前模组版本号字符串.
     */
    String getModVersion();
}
