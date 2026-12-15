# EasyHopper (轻松漏斗)

<p align="center">
  <a href="./README.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/us.svg" width="18" valign="middle"> English</a> | 
  <img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/cn.svg" width="18" valign="middle"> <b>简体中文</b> | 
  <a href="./README_TW.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/tw.svg" width="18" valign="middle"> 繁體中文</a> | 
  <a href="./README_DE.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/de.svg" width="18" valign="middle"> Deutsch</a>
</p>

---

EasyHopper 在原版漏斗的基础上提供分类功能, 而无需引入任何额外方块. 因此可以在任何时候卸载该 Mod, 而不会对存档造成任何影响.

![截图](https://cdn.dearxuan.com/project/easyhopper/screen_zh.png)

## 报告问题

如果出现任何问题, 请在 [https://github.com/DearXuan7392/EasyHopper/issues](https://github.com/DearXuan7392/EasyHopper/issues) 报告.
请附带 Mod 版本和游戏版本, 并解释你进行了哪些操作, 出现了什么问题.

## 下载

- 从 [Modrinth](https://modrinth.com/mod/easyhopper) 下载 (推荐)
- 从 [CurseForge](https://www.curseforge.com/minecraft/mc-mods/easyhopper) 下载 (更新较慢)

## 启用功能

### 编辑权限

- 在**任何情况**下, 你都可以在游戏目录下 ``./config/easyhopper.yaml`` 里直接编辑内容, 并在重新进入世界后生效.
- 在**单人游戏**中, 你可以通过图形界面来修改配置.
- 在**本地联机**中, 房主可以任意修改配置.
- 在**服务器**中 (包括局域网联机里的其他玩家), 只有在配置文件中启用了**管理员修改**, 且拥有**管理员**身份的情况下才能修改.

### 图形化界面

EasyHopper 本身不提供打开配置界面的快捷键绑定, 在 Fabric 上, 你必须首先安装 [Mod Menu](https://modrinth.com/mod/modmenu) 才能进入配置界面.

在 ``<= v3.1`` 版本时, 你必须首先安装 [Cloth Config API](https://modrinth.com/mod/cloth-config) 或 [YACL](https://modrinth.com/mod/yacl) 中的任意一个来提供图形界面, 否则你只能在配置文件中修改.

## 功能

### 传输速度

你可以修改漏斗的传输冷却, 以及每次传输的物品数量, 加快或减缓物品流动速度.

### 检测冷却

每次尝试吸取物品时, 都会使自己陷入冷却, 从而避免频繁检测掉落物. 在大量漏斗的情况下, 能够有效提升性能, 但容易导致部分红石机器出错,
例如高速熔炉.

### 漏斗分类

将漏斗的第 5 格作为分类物品格, 只有相同类型的物品才能进入漏斗或被主动输出. 如果玩家强行放入错误的物品, 那么该物品会一直留在漏斗中.
但其他漏斗仍然可以从下方吸取物品.

### 性能优化 (``<= mc1.20.4``)

当漏斗上方为完整方块时, 禁用漏斗的掉落物检测, 以提升性能.

从 ``mc1.20.5`` 版本起, 官方已引入该优化, 无需使用此功能.