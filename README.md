# XIAO BLE Sense 動作感測與互動遊戲

拿起 XIAO BLE Sense 做個動作，你會看到燈號、電腦上的即時曲線，還能用動作控制遊戲火候。這套教材從 Arduino 輸出與 IMU 讀值開始，逐步接上 BLE 和 Python 儀錶板。

[查看 14 頁教學教材](XIAO%20BLE%20Sense%20教學教材.pptx) · [下載招生海報](assets/xiao-course-poster.png)

## 試玩影片

下方動圖取自專案的實作影片。點動圖或影片連結可開啟完整 MP4。跑步和飛機是延伸設計範例，烤雞遊戲可用本專案的 06 草稿與儀錶板試玩。

| 烤雞遊戲 | 跑步遊戲 | 飛機遊戲 |
| --- | --- | --- |
| [![烤雞遊戲試玩動圖](assets/readme/cooking.gif)](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E7%83%A4%E9%9B%9E%E9%81%8A%E6%88%B2.mp4) | [![跑步遊戲試玩動圖](assets/readme/running.gif)](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E8%B7%91%E6%AD%A5%E9%81%8A%E6%88%B2.mp4) | [![飛機遊戲試玩動圖](assets/readme/flight.gif)](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E9%A3%9B%E6%A9%9F%E5%8B%95%E6%85%8B.mp4) |
| 用活動強度控制火候。 [完整影片](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E7%83%A4%E9%9B%9E%E9%81%8A%E6%88%B2.mp4) | 讓身體的動作帶動畫面中的跑者。 [完整影片](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E8%B7%91%E6%AD%A5%E9%81%8A%E6%88%B2.mp4) | 移動開發板，觀察飛機在畫面中的反應。 [完整影片](https://github.com/youjunjer/xiao-ble-sense-application/raw/refs/heads/main/%E7%85%A7%E7%89%87/%E9%A3%9B%E6%A9%9F%E5%8B%95%E6%85%8B.mp4) |

## 從動作到畫面

![XIAO 感測、BLE 傳送、Python 接收、遊戲及方向燈號回饋流程圖](assets/烤雞遊戲流程圖_圖示簡版_v2.png)

03–06 讀取加速度後先估算並扣除重力，再用動態加速度判斷燈號或動作。04 和 06 另外傳送重力向量，供飛機姿態顯示。

| 實作照片 | 04 儀錶板 |
| --- | --- |
| ![XIAO 開發板與外接 RGB LED 實作照片](照片/IMG_20261126_142613.jpg) | ![04 儀錶板的三軸曲線與飛機姿態](assets/04_BLE加速度儀錶板_模擬.png) |
| 開發板與 RGB LED 的實作紀錄。 | 模擬資料畫面，顯示 XYZ 讀值、曲線與姿態。 |

## 六個 Arduino 實作

| 編號 | Arduino 草稿 | 電腦端程式與功能 |
| --- | --- | --- |
| 01 | [RGB 五狀態循環](01_led_rgb_cycle/01_led_rgb_cycle.ino) | 藍、紅、綠、白、全關，各三秒 |
| 02 | [電池電壓量測](02_battery_voltage/02_battery_voltage.ino) | 電池測試 |
| 03 | [加速度控制燈色](03_imu_led/03_imu_led.ino) | 依主要動作軸切換燈色 |
| 04 | [BLE 加速度與重力向量](04_ble_acceleration/04_ble_acceleration.ino) | Nordic UART 20 位元組，與 06 共用 [儀錶板](06_activity_game_dashboard.py) |
| 05 | [BLE 動作辨識](05_ble_motion/05_ble_motion.ino) | [動作儀錶板](05_motion_dashboard.py) |
| 06 | [BLE 活動強度](06_ble_activity_game/06_ble_activity_game.ino) | [3D 姿態與烤雞遊戲](06_activity_game_dashboard.py) |

## 從板子跑起來

1. 在 Arduino IDE 偏好設定的「額外的開發板管理員網址」加入 `https://files.seeedstudio.com/arduino/package_seeeduino_boards_index.json`，安裝 **Seeed nRF52 Boards** 與 **Seeed Arduino LSM6DS3**。
2. 選擇 **Seeed XIAO nRF52840 Sense** 與開發板的序列埠，再開啟表中的草稿。序列監控使用 115200 鮑率。若中文路徑造成編譯問題，可把整個草稿資料夾複製到純英數路徑。
3. 使用共陽極 RGB LED 時，D0 接藍、D1 接紅、D2 接綠，各色串接限流電阻，共陽端接 3.3 V。
4. 電腦端使用 Python 3.11，執行 `py -3.11 -m pip install bleak` 安裝接收套件。

燒錄 05 後執行 `05_motion_dashboard.py`。燒錄 04 或 06 後執行 `06_activity_game_dashboard.py`。請從專案根目錄用 Python 啟動對應儀錶板，再開啟 [本機儀錶板](http://127.0.0.1:8765/)。各儀錶板共用預設連接埠 `8765`，請一次啟動一個。04 顯示三軸資料與姿態，活動程度顯示「未分類」。儀錶板一次連一台開發板。06 另有 [烤雞遊戲](http://127.0.0.1:8765/game) 頁面。

## 報告與教材

- [結案報告 PDF](XIAO%20BLE%20Sense%20結案報告.pdf)
- [XIAO BLE Sense 教學教材 PPTX](XIAO%20BLE%20Sense%20教學教材.pptx)
- [課程招生海報 PNG](assets/xiao-course-poster.png)
- [烤雞遊戲資料流程圖](assets/烤雞遊戲流程圖_圖示簡版_v2.png)
- [04 儀錶板模擬畫面](assets/04_BLE加速度儀錶板_模擬.png)
- [展示影片與實作照片](照片)

開發歷程見 [交接檔](交接檔.md)。

烤雞遊戲影片使用 Git LFS。若複製後僅看到指標檔，請執行 `git lfs pull`。