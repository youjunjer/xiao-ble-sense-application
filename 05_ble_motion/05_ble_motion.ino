#include <Arduino.h>
#include <Adafruit_TinyUSB.h>
#include <Wire.h>
#include <LSM6DS3.h>
#include <bluefruit.h>

// RGB LED 腳位設定：藍色 D0、紅色 D1、綠色 D2。
const uint8_t PIN_BLUE = D0;
const uint8_t PIN_RED = D1;
const uint8_t PIN_GREEN = D2;

// XIAO BLE Sense 內建 LSM6DS3 感測器。
LSM6DS3 imu(I2C_MODE, 0x6A);

// 共陽極 RGB LED 使用 LOW 點亮。
const uint8_t LED_ON = LOW;
const uint8_t LED_OFF = HIGH;

// 快速動作辨識門檻，單位為 g 與 deg/s。
const float MOTION_THRESHOLD = 0.15f;
const float UPPERCUT_THRESHOLD = 0.55f;
const float FORWARD_THRESHOLD = 0.55f;
const float SPIN_GYRO_THRESHOLD = 180.0f;
const float SPIN_TARGET_DEGREES = 270.0f;

// 若實際安裝方向相反，將對應方向值改為 -1。
const int8_t UPWARD_DIRECTION = 1;
const int8_t FORWARD_DIRECTION = 1;

// 動作辨識時間設定。
const uint32_t SAMPLE_INTERVAL_MS = 20;
const float GRAVITY_FILTER_ALPHA = 0.01f;
const uint32_t ACTION_HOLD_MS = 900;
const uint32_t ACTION_COOLDOWN_MS = 600;
const uint32_t SPIN_TIMEOUT_MS = 1200;

// 動作代碼：0 等待，1 旋風腿，2 昇龍拳，3 波動拳。
enum ActionCode : uint8_t {
  ACTION_NONE = 0,
  ACTION_CYCLONE_KICK = 1,
  ACTION_SHORYUKEN = 2,
  ACTION_HADOKEN = 3
};

float gravityX = 0.0f;
float gravityY = 0.0f;
float gravityZ = 0.0f;

uint8_t currentAction = ACTION_NONE;
uint32_t actionUntil = 0;
uint32_t nextActionAllowed = 0;

bool spinning = false;
float spinDegrees = 0.0f;
uint32_t spinStartedAt = 0;
uint32_t previousSampleAt = 0;

// 自訂 BLE 服務與動作資料特徵值。
BLEService motionService("19B10000-E8F2-537E-4F6C-D104768A1214");
BLECharacteristic motionCharacteristic("19B10001-E8F2-537E-4F6C-D104768A1214");

// BLE 封包包含三軸動態加速度與動作代碼。
struct __attribute__((packed)) MotionPacket {
  float ax;
  float ay;
  float az;
  uint8_t action;
};

// 控制 RGB LED 顏色。
void setLed(bool red, bool green, bool blue) {
  digitalWrite(PIN_RED, red ? LED_ON : LED_OFF);
  digitalWrite(PIN_GREEN, green ? LED_ON : LED_OFF);
  digitalWrite(PIN_BLUE, blue ? LED_ON : LED_OFF);
}

// 讀取裝置靜止時的三軸平均值，作為重力基準。
void calibrateSensor() {
  for (int i = 0; i < 100; i++) {
    gravityX += imu.readFloatAccelX();
    gravityY += imu.readFloatAccelY();
    gravityZ += imu.readFloatAccelZ();
    delay(10);
  }

  gravityX /= 100.0f;
  gravityY /= 100.0f;
  gravityZ /= 100.0f;

  Serial.println("校正完成");
  Serial.print("基準 X: "); Serial.println(gravityX, 3);
  Serial.print("基準 Y: "); Serial.println(gravityY, 3);
  Serial.print("基準 Z: "); Serial.println(gravityZ, 3);
}

// 啟動 BLE 廣播，讓電腦可以搜尋 Xiao-Eric1030。
void startAdvertising() {
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addService(motionService);
  Bluefruit.Advertising.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 244);
  Bluefruit.Advertising.setFastTimeout(30);
  Bluefruit.Advertising.start(0);
}

// 記錄一次辨識結果，並暫時保持對應 LED 顏色。
void triggerAction(uint8_t action) {
  currentAction = action;
  actionUntil = millis() + ACTION_HOLD_MS;
  nextActionAllowed = millis() + ACTION_COOLDOWN_MS;

  if (action == ACTION_CYCLONE_KICK) {
    setLed(false, false, true);
    Serial.println("動作辨識：旋風腿");
  } else if (action == ACTION_SHORYUKEN) {
    setLed(true, false, false);
    Serial.println("動作辨識：昇龍拳");
  } else if (action == ACTION_HADOKEN) {
    setLed(false, true, false);
    Serial.println("動作辨識：波動拳");
  }
}

// 以陀螺儀累積快速旋轉角度，達到門檻時辨識為旋風腿。
void detectSpin(float gx, float gy, float gz, uint32_t now, float dt) {
  float gyroMagnitude = sqrtf(gx * gx + gy * gy + gz * gz);

  if (gyroMagnitude >= SPIN_GYRO_THRESHOLD) {
    if (!spinning) {
      spinning = true;
      spinDegrees = 0.0f;
      spinStartedAt = now;
      Serial.println("開始累積旋轉角度");
    }

    spinDegrees += gyroMagnitude * dt;
    if (spinDegrees >= SPIN_TARGET_DEGREES && now >= nextActionAllowed) {
      triggerAction(ACTION_CYCLONE_KICK);
      spinning = false;
    }
  }

  if (spinning && now - spinStartedAt > SPIN_TIMEOUT_MS) {
    spinning = false;
    spinDegrees = 0.0f;
    Serial.println("旋轉未達門檻");
  }
}

// 以快速線性加速度辨識上鉤與往前動作。
void detectLinearAction(float ax, float ay, float az, uint32_t now) {
  if (now < nextActionAllowed || spinning) {
    return;
  }

  if (UPWARD_DIRECTION * ay >= UPPERCUT_THRESHOLD) {
    triggerAction(ACTION_SHORYUKEN);
    return;
  }

  if (FORWARD_DIRECTION * az >= FORWARD_THRESHOLD) {
    triggerAction(ACTION_HADOKEN);
  }
}

void setup() {
  // 設定 LED 腳位並先關閉所有顏色。
  pinMode(PIN_BLUE, OUTPUT);
  pinMode(PIN_RED, OUTPUT);
  pinMode(PIN_GREEN, OUTPUT);
  setLed(false, false, false);

  // 啟用序列埠，方便觀察感測器、動作與藍牙狀態。
  Serial.begin(115200);
  delay(500);
  Serial.println("05_ble_motion 啟動");

  if (imu.begin() != 0) {
    Serial.println("LSM6DS3 初始化失敗");
    while (true) {
      setLed(true, false, false);
      delay(200);
      setLed(false, false, false);
      delay(200);
    }
  }

  // 初始化 BLE 模組與自訂服務。
  Bluefruit.begin();
  Bluefruit.setName("Xiao-Eric1030");
  motionService.begin();
  motionCharacteristic.setProperties(CHR_PROPS_READ | CHR_PROPS_NOTIFY);
  motionCharacteristic.setPermission(SECMODE_OPEN, SECMODE_OPEN);
  motionCharacteristic.setFixedLen(sizeof(MotionPacket));
  motionCharacteristic.begin();
  startAdvertising();

  Serial.println("BLE 名稱：Xiao-Eric1030");
  Serial.println("請保持裝置靜止，開始校正");
  calibrateSensor();
  Serial.println("開始辨識快速動作");
  previousSampleAt = millis();
}

void loop() {
  uint32_t now = millis();
  if (now - previousSampleAt < SAMPLE_INTERVAL_MS) {
    return;
  }

  float dt = (now - previousSampleAt) / 1000.0f;
  previousSampleAt = now;

  // 每次讀取後先更新重力估計，再取動態加速度供辨識與 BLE 使用。
  const float rawX = imu.readFloatAccelX();
  const float rawY = imu.readFloatAccelY();
  const float rawZ = imu.readFloatAccelZ();
  gravityX += (rawX - gravityX) * GRAVITY_FILTER_ALPHA;
  gravityY += (rawY - gravityY) * GRAVITY_FILTER_ALPHA;
  gravityZ += (rawZ - gravityZ) * GRAVITY_FILTER_ALPHA;
  const float accelData[3] = {rawX - gravityX, rawY - gravityY, rawZ - gravityZ};

  // 讀取陀螺儀角速度，單位為 deg/s。
  float gx = imu.readFloatGyroX();
  float gy = imu.readFloatGyroY();
  float gz = imu.readFloatGyroZ();

  detectSpin(gx, gy, gz, now, dt);
  detectLinearAction(accelData[0], accelData[1], accelData[2], now);

  // 動作顯示時間結束後，回到一般方向 LED 顯示。
  if (currentAction != ACTION_NONE && now >= actionUntil) {
    currentAction = ACTION_NONE;
  }

  if (currentAction == ACTION_NONE) {
    float xChange = abs(accelData[0]);
    float yChange = abs(accelData[1]);
    float zChange = abs(accelData[2]);
    float maxChange = max(xChange, max(yChange, zChange));

    if (maxChange < MOTION_THRESHOLD) {
      setLed(false, false, false);
    } else if (yChange == maxChange) {
      setLed(true, false, false);
    } else if (xChange == maxChange) {
      setLed(false, true, false);
    } else {
      setLed(false, false, true);
    }
  }

  // 傳送三軸動態加速度與動作代碼。
  if (Bluefruit.connected()) {
    MotionPacket packet = {
      accelData[0],
      accelData[1],
      accelData[2],
      currentAction
    };
    motionCharacteristic.notify((uint8_t*)&packet, sizeof(packet));
  }
}
