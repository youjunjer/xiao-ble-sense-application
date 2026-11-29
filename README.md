# XIAO BLE Sense Application

本專案使用 Seeed XIAO nRF52840 Sense 的內建加速度感測器，將動作資料透過 BLE 傳到電腦。Python 在本機提供網頁儀表板，可查看三軸加速度曲線、3D 飛機姿態及多台裝置的動作程度，也可以用開發板控制烤雞遊戲。

![XIAO BLE Sense 專案系統架構](報告素材/專案系統架構圖.png)

## 專案內容

| 檔案 | 用途 |
| --- | --- |
| [01_led.ino](01_led/01_led.ino) | RGB LED 依序顯示藍、紅、綠、白與全關，每個狀態維持 3 秒。 |
| [02_act.ino](02_act/02_act.ino) | 讀取內建加速度感測器，以主要動作軸切換 LED 燈色。 |
| [03_act_ble.ino](03_act_ble/03_act_ble.ino) | BLE 傳輸示範，提供濾除重力後的動態加速度與重力向量。 |
| [04_walk_ble.ino](04_walk_ble/04_walk_ble.ino) | 目前儀表板搭配的韌體，傳送動態加速度、重力向量、累積運動量與活動程度。 |
| [01_dashboard.py](01_dashboard.py) | 掃描並接收 BLE 資料，提供即時儀表板、多裝置頁與烤雞遊戲。 |
| [handoff.md](handoff.md) | 開發歷程、測試結果與尚待驗證的項目。 |
| [agents.md](agents.md) | 專案文字、序列埠除錯與交接規範。 |

## 硬體與開發環境

- 硬體：Seeed XIAO nRF52840 Sense（內建 LSM6DS3）、可傳輸資料的 USB 線，以及具備 BLE 的電腦。
- Arduino：曾使用 Arduino IDE 2.3.11、Arduino CLI 1.6.0、Seeed nRF52 Boards 核心 1.1.13 和 Seeed Arduino LSM6DS3 函式庫 2.0.8。
- 電腦端：曾使用 Windows、Python 3.11 和 Bleak 3.1.0。網頁由 Python 內建 HTTP 伺服器提供。
- 外接共陽極 RGB LED（選用）：D0 接藍色、D1 接紅色、D2 接綠色。各色串接適當限流電阻，共陽端接 3.3 V，低電位點亮。只使用網頁儀表板或遊戲時可省略外接 LED。

## 安裝與執行

### 燒錄韌體

1. 在 Arduino IDE 的「偏好設定」中，將此網址加入「額外的開發板管理員網址」。

   ```text
   https://files.seeedstudio.com/arduino/package_seeeduino_boards_index.json
   ```

2. 在開發板管理員安裝 **Seeed nRF52 Boards**，在函式庫管理員安裝 **Seeed Arduino LSM6DS3**。
3. 開啟 `04_walk_ble/04_walk_ble.ino`，選擇 **Seeed XIAO nRF52840 Sense** 和開發板目前的序列埠，然後上傳。
4. 韌體啟動時將開發板平放約 1 秒，讓感測器完成校正。開啟 **115200** 鮑率的序列監控，可查看感測器、動作分類與 BLE 連線訊息。

已安裝相同核心與函式庫的環境，也可在專案根目錄以 Arduino CLI 燒錄。將範例中的 `COM6` 改成 `arduino-cli board list` 列出的實際連接埠。

```powershell
arduino-cli board list
arduino-cli compile --fqbn Seeeduino:nrf52:xiaonRF52840Sense 04_walk_ble
arduino-cli upload --port COM6 --fqbn Seeeduino:nrf52:xiaonRF52840Sense 04_walk_ble
```

Windows 上曾發生工具鏈無法處理含中文的草稿路徑。遇到此問題時，將整個 `04_walk_ble` 資料夾複製到純英數路徑，再從該路徑編譯與燒錄。

### 啟動儀表板

在電腦開啟藍牙，讓開發板維持供電，接著在專案根目錄執行：

```powershell
py -3.11 -m pip install bleak==3.1.0
py -3.11 01_dashboard.py
```

若系統以 `python` 啟動 Python 3.11，可用 `python` 取代上述的 `py -3.11`。看到服務啟動訊息後，以同一台電腦的瀏覽器開啟下列頁面。終端機按 **Ctrl+C** 可停止服務。

| 頁面 | 內容 |
| --- | --- |
| [即時儀表板](http://127.0.0.1:8765/) | 動態加速度 XYZ 數值與折線圖、依重力向量呈現的 3D 飛機滾轉和俯仰、活動程度動畫與累積運動量。 |
| [多裝置](http://127.0.0.1:8765/devices) | 顯示各裝置的休息、輕度或激烈狀態，可按「重新掃描並連線」。同名裝置以位址尾碼區分。 |
| [烤雞遊戲](http://127.0.0.1:8765/game) | 依主要裝置的活動程度控制火候，透過動畫呈現備料、烘烤、出餐與排隊。 |

若頁面一直等待連線，先確認開發板燒錄了 `04_walk_ble`、已完成開機校正，且電腦藍牙已開啟。接收器會掃描廣播 Nordic UART 服務、名稱為 `eric_1030` 或以 `eric_1030_` 開頭的裝置。多台裝置可在韌體以 `eric_1030_01` 等名稱區分。

## 烤雞遊戲

- **休息**：火焰熄滅，烤製進度暫停，廚師揮手催促。
- **輕度**：累積 5 秒烤熟、加 1 分。熟雞送到右側櫃台，由隊首客人取走，再從左側備料區取生雞放上烤架。
- **激烈**：持續 1.5 秒會烤焦、扣 1 分，丟棄後補上生雞。
- **排隊**：開場有 6 位客人。感測器連線後，每 7.6 秒增加一位客人。出餐後少一位，排到第 11 位時遊戲結束並顯示分數。

![感測器烤雞遊戲流程](報告素材/烤雞遊戲流程圖.png)

## 感測與 BLE 資料

韌體每 40 毫秒讀取一次加速度，以低通濾波估算重力，再從讀值扣除重力分量。以約 1 秒的動態加速度向量大小平均值判斷活動程度。平均值達 0.10 g 進入輕度，達 0.525 g 進入激烈。回落門檻分別是 0.07 g 和 0.45 g。累積運動量由動態加速度超過 0.04 g 的部分對時間累加，單位為 g·秒。

`04_walk_ble` 以 Nordic UART 服務通知傳送 **20 位元組小端序封包**。欄位從 0 起算：

| 位元組 | 資料 |
| --- | --- |
| 0–3 | 無號 32 位元時間戳，單位為毫秒。 |
| 4–9 | XYZ 動態加速度，依序為三個有號 16 位元數值，單位為毫重力（mg）。 |
| 10–15 | XYZ 重力向量，依序為三個有號 16 位元數值，單位為 mg。 |
| 16–18 | 無號 24 位元累積運動量，單位為 mg·秒。 |
| 19 | 活動程度，1 為休息、2 為輕度、3 為激烈。 |

Python 保留最近 600 筆主要裝置樣本。開發時可使用 `GET /api/data` 查看主要裝置和樣本、`GET /api/devices` 查看已連線裝置，以及 `POST /api/scan/restart` 重新掃描並建立連線。

## 圖片與報告

- [專案照片與畫面截圖](照片)
- [報告圖表素材](報告素材)
- [XIAO BLE Sense 動作感測與互動遊戲實作 結案報告](XIAO%20BLE%20Sense%20動作感測與互動遊戲實作%20結案報告.docx)
- [XIAO_BLE_Sense_專案結案報告](XIAO_BLE_Sense_專案結案報告.docx)
- [XIAO_BLE_Sense專案結案報告](XIAO_BLE_Sense專案結案報告.docx)

## 已驗證範圍

交接紀錄記載韌體已成功編譯與燒錄，電腦端曾連上一台實體 XIAO 並收到 BLE 資料，也已觀察到遊戲頁的排隊人數增加。十台裝置同時接收、完整出餐動畫及第 11 位客人觸發遊戲結束仍待實機驗證。進一步的測試紀錄見 [handoff.md](handoff.md)。
