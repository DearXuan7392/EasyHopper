# EasyHopper (輕鬆漏斗)

<p align="center">
  <a href="./README.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/us.svg" width="18" valign="middle"> English</a> | 
  <a href="./README_CN.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/cn.svg" width="18" valign="middle"> 简体中文</a> | 
  <img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/tw.svg" width="18" valign="middle"> <b>繁體中文</b> | 
  <a href="./README_DE.md"><img src="https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/de.svg" width="18" valign="middle"> Deutsch</a>
</p>

---

EasyHopper 在原版漏斗的基礎上提供分類功能，而無需引入任何額外方塊。因此可以在任何時候移除該 Mod，而不會對存檔造成任何影響。

![截圖](https://cdn.dearxuan.com/project/easyhopper/screen_zh.png)

## 回報問題

如果出現任何問題，請在 [https://github.com/DearXuan7392/EasyHopper/issues](https://github.com/DearXuan7392/EasyHopper/issues) 回報。
請附帶 Mod 版本和遊戲版本，並解釋你進行了哪些操作、出現了什麼問題。

## 下載

- 從 [Modrinth](https://modrinth.com/mod/easyhopper) 下載 (推薦)
- 從 [CurseForge](https://www.curseforge.com/minecraft/mc-mods/easyhopper) 下載 (更新較慢)

## 啟用功能

### 編輯權限

* 在**任何情況**下，你都可以自遊戲目錄下的 `./config/easyhopper.yaml` 直接編輯內容，並於重新進入世界後生效。
* 在**單人遊戲**中，你可以透過圖形介面來修改設定。
* 在**區域網路連線**中，房主可以任意修改設定。
* 在**伺服器**中（包含區域網路連線裡的其他玩家），只有在設定檔中啟用了**管理員修改**，且擁有**管理員**身份的情況下才能修改。

### 圖形化介面

EasyHopper 本身不提供開啟設定介面的快捷鍵綁定。在 Fabric 上，你必須首先安裝 [Mod Menu](https://modrinth.com/mod/modmenu) 才能進入設定介面。

在 ``<= v3.1`` 版本時，你必須首先安裝 [Cloth Config API](https://modrinth.com/mod/cloth-config) 或 [YACL](https://modrinth.com/mod/yacl) 中的任意一個來提供圖形介面，否則你只能在設定檔中修改。

## 功能

### 傳送速度

你可以修改漏斗的傳送冷卻，以及每次傳送的物品數量，加快或減緩物品流動速度。

### 偵測冷卻

每次嘗試吸取物品，都會使自己進入冷卻，從而避免頻繁偵測掉落物。在大量漏斗的情況下，能夠有效提升效能，但容易導致部分紅石機械出錯，
例如高速熔爐。

### 漏斗分類

將漏斗的第 5 格作為分類物品格，只有相同類型的物品才能進入漏斗或被主動輸出。如果玩家強行放入錯誤的物品，那麼該物品會一直留在漏斗中。
但其他漏斗仍然可以從下方吸取物品。

### 效能最佳化 (``<= mc1.20.4``)

當漏斗上方為完整方塊時，停用漏斗的掉落物偵測，以提升效能。

自 ``mc1.20.5`` 版本起，官方已引入該最佳化，無需使用此功能。
