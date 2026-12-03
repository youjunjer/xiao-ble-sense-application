#include <Arduino.h>
#include <Adafruit_TinyUSB.h>
#include <LSM6DS3.h>
#include <Wire.h>
#include <bluefruit.h>
#include <string.h>

const char* deviceName = "eric_1030";
LSM6DS3 imu(I2C_MODE, 0x6A);
BLEUart bleuart;

const uint8_t bluePin = D0;
const uint8_t redPin = D1;
const uint8_t greenPin = D2;
const bool commonAnode = true;
const uint8_t LED_ON_LEVEL = commonAnode ? LOW : HIGH;
const uint8_t LED_OFF_LEVEL = commonAnode ? HIGH : LOW;

const float motionThresholdG = 0.20f;
const float gravityFilterAlpha = 0.02f;
const unsigned long sampleIntervalMs = 40;
const unsigned long ledHoldMs = 400;

float gravityX = 0.0f;
float gravityY = 0.0f;
float gravityZ = 0.0f;
bool imuReady = false;
unsigned long lastSampleMs = 0;
unsigned long lastMotionMs = 0;
unsigned long lastSerialLogMs = 0;
int lastMotionAxis = 0;

void setColor(bool blueOn, bool redOn, bool greenOn) {
  digitalWrite(bluePin, blueOn ? LED_ON_LEVEL : LED_OFF_LEVEL);
  digitalWrite(redPin, redOn ? LED_ON_LEVEL : LED_OFF_LEVEL);
  digitalWrite(greenPin, greenOn ? LED_ON_LEVEL : LED_OFF_LEVEL);
}

void printMotion(const char* direction, float changeG) {
  Serial.print("偵測到");
  Serial.print(direction);
  Serial.print("運動，軸向變化：");
  Serial.print(changeG, 2);
  Serial.println(" g");
}

void calibrateSensor() {
  Serial.println("請保持開發板靜止，正在校正加速度感測器");
  float sumX = 0.0f;
  float sumY = 0.0f;
  float sumZ = 0.0f;

  for (uint8_t i = 0; i < 40; i++) {
    sumX += imu.readFloatAccelX();
    sumY += imu.readFloatAccelY();
    sumZ += imu.readFloatAccelZ();
    delay(20);
  }

  gravityX = sumX / 40.0f;
  gravityY = sumY / 40.0f;
  gravityZ = sumZ / 40.0f;
  Serial.println("加速度感測器校正完成");
}

void startAdvertising() {
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addService(bleuart);
  Bluefruit.ScanResponse.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 244);
  Bluefruit.Advertising.setFastTimeout(30);
  Bluefruit.Advertising.start(0);
  Serial.print("BLE 廣播中，裝置名稱：");
  Serial.println(deviceName);
}

void connectCallback(uint16_t connectionHandle) {
  (void)connectionHandle;
  Serial.println("BLE 已連線，開始傳送動態加速度與重力向量");
}

void disconnectCallback(uint16_t connectionHandle, uint8_t reason) {
  (void)connectionHandle;
  (void)reason;
  Serial.println("BLE 已中斷，等待重新連線");
}

void transmitAcceleration(float accelX, float accelY, float accelZ, unsigned long now) {
  if (!bleuart.notifyEnabled()) {
    return;
  }

  // 前 16 位元組保留時間戳與三軸資料，後 4 位元組對齊共用格式。
  uint8_t packet[20] = {};
  const uint32_t timestampMs = static_cast<uint32_t>(now);
  const int16_t xMilliG = static_cast<int16_t>(lroundf(accelX * 1000.0f));
  const int16_t yMilliG = static_cast<int16_t>(lroundf(accelY * 1000.0f));
  const int16_t zMilliG = static_cast<int16_t>(lroundf(accelZ * 1000.0f));
  const int16_t gravityXMilliG = static_cast<int16_t>(lroundf(gravityX * 1000.0f));
  const int16_t gravityYMilliG = static_cast<int16_t>(lroundf(gravityY * 1000.0f));
  const int16_t gravityZMilliG = static_cast<int16_t>(lroundf(gravityZ * 1000.0f));

  packet[0] = static_cast<uint8_t>(timestampMs);
  packet[1] = static_cast<uint8_t>(timestampMs >> 8);
  packet[2] = static_cast<uint8_t>(timestampMs >> 16);
  packet[3] = static_cast<uint8_t>(timestampMs >> 24);
  memcpy(packet + 4, &xMilliG, sizeof(xMilliG));
  memcpy(packet + 6, &yMilliG, sizeof(yMilliG));
  memcpy(packet + 8, &zMilliG, sizeof(zMilliG));
  memcpy(packet + 10, &gravityXMilliG, sizeof(gravityXMilliG));
  memcpy(packet + 12, &gravityYMilliG, sizeof(gravityYMilliG));
  memcpy(packet + 14, &gravityZMilliG, sizeof(gravityZMilliG));
  // 04 不計算累積運動量或活動分級，尾端四個位元組維持為 0。
  bleuart.write(packet, sizeof(packet));
}

void setup() {
  pinMode(bluePin, OUTPUT);
  pinMode(redPin, OUTPUT);
  pinMode(greenPin, OUTPUT);
  setColor(false, false, false);

  Serial.begin(115200);
  Serial.println("XIAO BLE Sense XYZ 藍牙儀表啟動");

  imu.settings.accelRange = 4;
  imu.settings.accelSampleRate = 104;
  imu.settings.accelBandWidth = 100;
  imu.settings.gyroEnabled = 0;
  if (imu.begin() != 0) {
    Serial.println("錯誤：無法啟動內建 LSM6DS3 加速度感測器");
  } else {
    imuReady = true;
    calibrateSensor();
  }

  Bluefruit.configPrphBandwidth(BANDWIDTH_MAX);
  Bluefruit.begin();
  Bluefruit.setTxPower(4);
  Bluefruit.setName(deviceName);
  Bluefruit.Periph.setConnectCallback(connectCallback);
  Bluefruit.Periph.setDisconnectCallback(disconnectCallback);
  bleuart.begin();
  startAdvertising();
}

void loop() {
  if (!imuReady) {
    setColor(false, false, false);
    delay(500);
    return;
  }

  const unsigned long now = millis();
  if (now - lastSampleMs < sampleIntervalMs) {
    return;
  }
  lastSampleMs = now;

  const float accelX = imu.readFloatAccelX();
  const float accelY = imu.readFloatAccelY();
  const float accelZ = imu.readFloatAccelZ();
  // 先更新並扣除重力，姿態欄位則保留同次取樣的重力估計。
  gravityX += (accelX - gravityX) * gravityFilterAlpha;
  gravityY += (accelY - gravityY) * gravityFilterAlpha;
  gravityZ += (accelZ - gravityZ) * gravityFilterAlpha;
  const float dynamicX = accelX - gravityX;
  const float dynamicY = accelY - gravityY;
  const float dynamicZ = accelZ - gravityZ;
  transmitAcceleration(dynamicX, dynamicY, dynamicZ, now);

  const float changeX = fabsf(dynamicX);
  const float changeY = fabsf(dynamicY);
  const float changeZ = fabsf(dynamicZ);
  const float largestChange = max(changeX, max(changeY, changeZ));

  if (largestChange >= motionThresholdG) {
    if (changeZ >= changeX && changeZ >= changeY) {
      setColor(true, false, false);
      if (lastMotionAxis != 3) {
        printMotion("上下", changeZ);
      }
      lastMotionAxis = 3;
    } else if (changeX >= changeY) {
      setColor(false, false, true);
      if (lastMotionAxis != 1) {
        printMotion("左右", changeX);
      }
      lastMotionAxis = 1;
    } else {
      setColor(false, true, false);
      if (lastMotionAxis != 2) {
        printMotion("前後", changeY);
      }
      lastMotionAxis = 2;
    }
    lastMotionMs = now;
  } else {
    if (now - lastMotionMs >= ledHoldMs) {
      setColor(false, false, false);
      lastMotionAxis = 0;
    }
  }

  if (now - lastSerialLogMs >= 1000) {
    Serial.print("重力濾除後 XYZ（g）：");
    Serial.print(dynamicX, 3);
    Serial.print("，");
    Serial.print(dynamicY, 3);
    Serial.print("，");
    Serial.println(dynamicZ, 3);
    Serial.print("重力向量 XYZ（g）：");
    Serial.print(gravityX, 3);
    Serial.print("，");
    Serial.print(gravityY, 3);
    Serial.print("，");
    Serial.println(gravityZ, 3);
    lastSerialLogMs = now;
  }
}
