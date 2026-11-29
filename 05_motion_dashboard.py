import asyncio
import json
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bleak import BleakClient, BleakScanner

# BLE 裝置名稱與資料特徵值 UUID，必須與 XIAO 韌體一致。
DEVICE_NAME = "Xiao-"
CHARACTERISTIC_UUID = "19B10001-E8F2-537E-4F6C-D104768A1214"
ACTION_NAMES = {
    0: "等待動作",
    1: "旋風腿",
    2: "昇龍拳",
    3: "波動拳",
}

# 網頁儀表板只在本機開放。
WEB_HOST = "127.0.0.1"
WEB_PORT = 8765

state = {
    "connected": False,
    "device": "",
    "ax": 0.0,
    "ay": 0.0,
    "az": 0.0,
    "updated": 0.0,
    "samples": 0,
    "message": "等待 BLE 裝置",
    "action": "等待動作",
    "action_code": 0,
}
state_lock = threading.Lock()

DASHBOARD_HTML = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>XIAO BLE Sense 三軸動態儀表板</title>
<style>
  :root { color-scheme: dark; font-family: "Segoe UI", "Microsoft JhengHei", sans-serif; }
  body { margin: 0; background: #101827; color: #e7edf7; }
  main { max-width: 1100px; margin: 0 auto; padding: 28px 20px 40px; }
  h1 { margin: 0 0 8px; font-size: 30px; }
  .subtitle { color: #9aa9bf; margin-bottom: 24px; }
  .status { display: inline-flex; gap: 10px; align-items: center; padding: 9px 14px; border-radius: 999px; background: #29354a; }
  .dot { width: 11px; height: 11px; border-radius: 50%; background: #f4b942; }
  .dot.connected { background: #42d392; }
  .cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 22px 0; }
  .card { padding: 18px; border-radius: 14px; background: #1a2638; border: 1px solid #2c3b53; }
  .label { color: #a8b7cc; font-size: 15px; }
  .value { margin-top: 7px; font-size: 32px; font-variant-numeric: tabular-nums; }
  .x .value { color: #62a7ff; }
  .y .value { color: #ff6e7f; }
  .z .value { color: #6ddf9a; }
  .action-card { margin: 22px 0 14px; padding: 20px; border-radius: 14px; background: #26334b; border: 1px solid #435574; text-align: center; }
  .action { margin-top: 6px; color: #ffd166; font-size: 38px; font-weight: 700; }
  .chart-box { padding: 18px; border-radius: 14px; background: #1a2638; border: 1px solid #2c3b53; }
  canvas { width: 100%; height: 360px; display: block; }
  .meta { margin-top: 14px; color: #9aa9bf; font-size: 14px; }
  @media (max-width: 700px) { .cards { grid-template-columns: 1fr; } canvas { height: 280px; } }
</style>
</head>
<body>
<main>
  <h1>XIAO BLE Sense 三軸動態儀表板</h1>
  <div class="subtitle">資料來源為 BLE Notify，每 100 ms 更新一次</div>
  <div class="status"><span id="dot" class="dot"></span><span id="status">等待 BLE 裝置</span></div>
  <section class="action-card"><div class="label">目前辨識動作</div><div id="action" class="action">等待動作</div></section>
  <section class="cards">
    <div class="card x"><div class="label">X 軸動態加速度</div><div id="ax" class="value">0.000 g</div></div>
    <div class="card y"><div class="label">Y 軸動態加速度</div><div id="ay" class="value">0.000 g</div></div>
    <div class="card z"><div class="label">Z 軸動態加速度</div><div id="az" class="value">0.000 g</div></div>
  </section>
  <section class="chart-box"><canvas id="chart"></canvas></section>
  <div id="meta" class="meta">尚未收到資料</div>
</main>
<script>
const history = { ax: [], ay: [], az: [] };
const MAX_POINTS = 180;
const canvas = document.getElementById("chart");
const ctx = canvas.getContext("2d");

function resizeCanvas() {
  const ratio = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width * ratio;
  canvas.height = rect.height * ratio;
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  drawChart();
}

function drawChart() {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#1a2638";
  ctx.fillRect(0, 0, width, height);

  const all = history.ax.concat(history.ay, history.az).map(Math.abs);
  const limit = Math.max(0.2, ...(all.length ? all : [0.2]));
  const top = 24;
  const bottom = height - 28;
  const left = 42;
  const right = width - 16;
  const plotHeight = bottom - top;

  ctx.strokeStyle = "#34445d";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = top + plotHeight * i / 4;
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
    ctx.fillStyle = "#8d9cb2";
    ctx.font = "12px Segoe UI";
    ctx.fillText((limit - (2 * limit * i / 4)).toFixed(2), 4, y + 4);
  }

  const drawLine = (values, color) => {
    if (values.length < 2) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    values.forEach((value, index) => {
      const x = left + (right - left) * index / (MAX_POINTS - 1);
      const y = top + plotHeight * (limit - value) / (2 * limit);
      if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };

  drawLine(history.ax, "#62a7ff");
  drawLine(history.ay, "#ff6e7f");
  drawLine(history.az, "#6ddf9a");
}

async function refresh() {
  try {
    const response = await fetch("/data", { cache: "no-store" });
    const data = await response.json();
    document.getElementById("status").textContent = data.message;
    document.getElementById("dot").classList.toggle("connected", data.connected);
    document.getElementById("ax").textContent = `${data.ax.toFixed(3)} g`;
    document.getElementById("ay").textContent = `${data.ay.toFixed(3)} g`;
    document.getElementById("az").textContent = `${data.az.toFixed(3)} g`;
    document.getElementById("action").textContent = data.action;
    document.getElementById("meta").textContent = `裝置：${data.device || "無"}｜已接收 ${data.samples} 筆資料`;

    if (data.connected) {
      history.ax.push(data.ax); history.ay.push(data.ay); history.az.push(data.az);
      if (history.ax.length > MAX_POINTS) { history.ax.shift(); history.ay.shift(); history.az.shift(); }
      drawChart();
    }
  } catch (error) {
    document.getElementById("status").textContent = "儀表板伺服器連線失敗";
  }
}

window.addEventListener("resize", resizeCanvas);
resizeCanvas();
setInterval(refresh, 100);
refresh();
</script>
</body>
</html>"""


def snapshot_state():
    """取得執行緒安全的資料快照。"""
    with state_lock:
        return dict(state)


def update_state(**values):
    """更新執行緒共用的資料。"""
    with state_lock:
        state.update(values)


class DashboardHandler(BaseHTTPRequestHandler):
    """提供網頁與最新三軸資料 API。"""

    def do_GET(self):
        if self.path == "/":
            body = DASHBOARD_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/data":
            body = json.dumps(snapshot_state(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_error(404)

    def log_message(self, format_string, *args):
        # 儀表板每 100 ms 輪詢一次，避免終端機被 HTTP 訊息洗版。
        return


def run_web_server():
    """在背景執行緒啟動本機網頁伺服器。"""
    server = ThreadingHTTPServer((WEB_HOST, WEB_PORT), DashboardHandler)
    print(f"網頁儀表板：http://{WEB_HOST}:{WEB_PORT}")
    server.serve_forever()


async def find_device():
    """掃描並尋找指定名稱的 BLE 裝置。"""
    print(f"搜尋 BLE 裝置前綴：{DEVICE_NAME}")
    devices = await BleakScanner.discover(timeout=8.0)
    for device in devices:
        if device.name and DEVICE_NAME.lower() in device.name.lower():
            return device
    return None


async def receive_ble_data():
    """持續連線 XIAO，接收 3 個 float 組成的 BLE 通知。"""
    while True:
        device = await find_device()
        if device is None:
            update_state(connected=False, device="", message="找不到 Xiao-Eric1030，持續搜尋")
            await asyncio.sleep(3)
            continue

        try:
            print(f"連線至 {device.name} ({device.address})")
            async with BleakClient(device) as client:
                update_state(connected=True, device=device.name or DEVICE_NAME, message="BLE 已連線")

                def handle_notification(sender, data):
                    # 韌體傳送 X、Y、Z 三個 float與動作代碼，共 13 bytes。
                    if len(data) != 13:
                        return
                    ax, ay, az, action_code = struct.unpack("<fffB", bytes(data))
                    update_state(
                        ax=ax,
                        ay=ay,
                        az=az,
                        action=ACTION_NAMES.get(action_code, "未知動作"),
                        action_code=action_code,
                        updated=time.time(),
                        samples=snapshot_state()["samples"] + 1,
                        message="BLE 已連線，資料接收中",
                    )

                await client.start_notify(CHARACTERISTIC_UUID, handle_notification)
                print("已訂閱三軸資料通知")

                while client.is_connected:
                    await asyncio.sleep(1)

        except Exception as error:
            message = f"BLE 連線錯誤：{error}"
            print(message)
            update_state(connected=False, message=message)
            await asyncio.sleep(3)
        finally:
            update_state(connected=False)


async def main():
    # 儀表板伺服器與 BLE 接收器同時執行。
    web_thread = threading.Thread(target=run_web_server, daemon=True)
    web_thread.start()
    await receive_ble_data()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("已停止儀表板")
