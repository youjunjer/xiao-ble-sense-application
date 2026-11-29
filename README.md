# XIAO BLE Sense 課程程式

程式依照硬體操作、資料處理及應用整合的難度排序。Arduino 草稿資料夾與主 `.ino` 同名。05 使用動作辨識儀錶板，04 與 06 共用活動與姿態儀錶板。

| 編號 | Arduino 草稿 | 電腦端程式與功能 |
| --- | --- | --- |
| 01 | [RGB 五狀態循環](01_led_rgb_cycle/01_led_rgb_cycle.ino) | 藍、紅、綠、白、全關，各三秒 |
| 02 | [電池電壓量測](02_battery_voltage/02_battery_voltage.ino) | 電池測試 |
| 03 | [加速度控制燈色](03_imu_led/03_imu_led.ino) | 依主要動作軸切換燈色 |
| 04 | [BLE 加速度與重力向量](04_ble_acceleration/04_ble_acceleration.ino) | Nordic UART 20 位元組，與 06 共用 [儀錶板](06_activity_game_dashboard.py) |
| 05 | [BLE 動作辨識](05_ble_motion/05_ble_motion.ino) | [動作儀錶板](05_motion_dashboard.py) |
| 06 | [BLE 活動強度](06_ble_activity_game/06_ble_activity_game.ino) | [3D 姿態與烤雞遊戲](06_activity_game_dashboard.py) |

## 執行方式

1. 在 Arduino IDE 偏好設定的「額外的開發板管理員網址」加入 `https://files.seeedstudio.com/arduino/package_seeeduino_boards_index.json`，安裝 **Seeed nRF52 Boards** 與 **Seeed Arduino LSM6DS3**。
2. 選擇 **Seeed XIAO nRF52840 Sense** 與開發板的序列埠，再開啟表中的草稿。序列監控使用 115200 鮑率。若中文路徑造成編譯問題，可把整個草稿資料夾複製到純英數路徑。
3. 使用共陽極 RGB LED 時，D0 接藍、D1 接紅、D2 接綠，各色串接限流電阻，共陽端接 3.3 V。
4. 電腦端使用 Python 3.11，執行 `py -3.11 -m pip install bleak` 安裝接收套件。

燒錄 05 後執行 `05_motion_dashboard.py`。燒錄 04 或 06 後執行 `06_activity_game_dashboard.py`。請從專案根目錄用 Python 啟動對應儀錶板，再開啟 [本機儀錶板](http://127.0.0.1:8765/)。各儀錶板共用預設連接埠 `8765`，請一次啟動一個。04 顯示三軸資料與姿態，活動程度顯示「未分類」。儀錶板一次連一台開發板。06 另有 [烤雞遊戲](http://127.0.0.1:8765/game) 頁面。

開發歷程見 [交接檔](交接檔.md)。

## 報告與教材

- [結案報告 PDF](XIAO%20BLE%20Sense%20結案報告.pdf)
- [XIAO BLE Sense 教學教材 PPTX](XIAO%20BLE%20Sense%20教學教材.pptx)
- [烤雞遊戲資料流程圖](assets/烤雞遊戲流程圖_圖示簡版_v2.png)
- [04 儀錶板模擬畫面](assets/04_BLE加速度儀錶板_模擬.png)
- [展示影片與實作照片](照片)

烤雞遊戲影片使用 Git LFS。若複製後僅看到指標檔，請執行 `git lfs pull`。