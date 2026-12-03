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
const float motionNoiseFloorG = 0.04f;
const float restToLightThresholdG = 0.10f;
const float lightToRestThresholdG = 0.07f;
const float lightToVigorousThresholdG = 0.525f;
const float vigorousToLightThresholdG = 0.45f;
const float gravityFilterAlpha = 0.02f;
const unsigned long sampleIntervalMs = 40;
const unsigned long ledHoldMs = 400;
const uint8_t activityWindowSamples = 25;

float gravityX = 0.0f;
float gravityY = 0.0f;
float gravityZ = 0.0f;
bool imuReady = false;
unsigned long lastSampleMs = 0;
unsigned long lastMotionMs = 0;
unsigned long lastSerialLogMs = 0;
int lastMotionAxis = 0;
float motionMagnitudeHistory[25] = {};
uint8_t motionHistoryIndex = 0;
uint8_t motionHistoryCount = 0;
float motionMagnitudeSum = 0.0f;
uint32_t totalMotionMilliGSeconds = 0;
uint8_t activityLevel = 1;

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
  Serial.println("BLE 已連線，開始傳送動態加速度、姿態與總運動量");
}

void disconnectCallback(uint16_t connectionHandle, uint8_t reason) {
  (void)connectionHandle;
  (void)reason;
  Serial.println("BLE 已中斷，等待重新連線");
}

float updateActivity(float dynamicX, float dynamicY, float dynamicZ,
                     unsigned long elapsedMs) {
  const float dynamicMagnitude = sqrtf(
      dynamicX * dynamicX + dynamicY * dynamicY + dynamicZ * dynamicZ);

  if (dynamicMagnitude > motionNoiseFloorG) {
    const uint32_t addedMilliGSeconds = static_cast<uint32_t>(
        lroundf((dynamicMagnitude - motionNoiseFloorG) * elapsedMs));
    const uint32_t maximumTotal = 0xFFFFFFUL;
    if (addedMilliGSeconds > maximumTotal - totalMotionMilliGSeconds) {
      totalMotionMilliGSeconds = maximumTotal;
    } else {
      totalMotionMilliGSeconds += addedMilliGSeconds;
    }
  }

  motionMagnitudeSum -= motionMagnitudeHistory[motionHistoryIndex];
  motionMagnitudeHistory[motionHistoryIndex] = dynamicMagnitude;
  motionMagnitudeSum += dynamicMagnitude;
  motionHistoryIndex = (motionHistoryIndex + 1) % activityWindowSamples;
  if (motionHistoryCount < activityWindowSamples) {
    motionHistoryCount++;
  }

  const float averageMotionG = motionMagnitudeSum / motionHistoryCount;

  if (activityLevel == 1) {
    if (averageMotionG >= lightToVigorousThresholdG) {
      activityLevel = 3;
    } else if (averageMotionG >= restToLightThresholdG) {
      activityLevel = 2;
    }
  } else if (activityLevel == 2) {
    if (averageMotionG >= lightToVigorousThresholdG) {
      activityLevel = 3;
    } else if (averageMotionG < lightToRestThresholdG) {
      activityLevel = 1;
    }
  } else if (activityLevel == 3) {
    if (averageMotionG < lightToRestThresholdG) {
      activityLevel = 1;
    } else if (averageMotionG < vigorousToLightThresholdG) {
      activityLevel = 2;
    }
  }

  return averageMotionG;
}

void transmitAcceleration(float accelX, float accelY, float accelZ,
                          unsigned long now, uint32_t totalMotion,
                          uint8_t currentActivityLevel) {
  if (!bleuart.notifyEnabled()) {
    return;
  }

  uint8_t packet[20];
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
  packet[16] = static_cast<uint8_t>(totalMotion);
  packet[17] = static_cast<uint8_t>(totalMotion >> 8);
  packet[18] = static_cast<uint8_t>(totalMotion >> 16);
  packet[19] = currentActivityLevel;
  bleuart.write(packet, sizeof(packet));
}

void setup() {
  pinMode(bluePin, OUTPUT);
  pinMode(redPin, OUTPUT);
  pinMode(greenPin, OUTPUT);
  setColor(false, false, false);

  Serial.begin(115200);
  Serial.println("XIAO BLE Sense 動作程度與總運動量偵測啟動");
  Serial.print("休息轉輕度門檻：");
  Serial.print(restToLightThresholdG, 2);
  Serial.println(" g");
  Serial.print("輕度轉激烈門檻：");
  Serial.print(lightToVigorousThresholdG, 2);
  Serial.println(" g");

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
  const unsigned long elapsedMs = now - lastSampleMs;
  if (elapsedMs < sampleIntervalMs) {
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
  const float averageMotionG = updateActivity(dynamicX, dynamicY, dynamicZ, elapsedMs);
  transmitAcceleration(dynamicX, dynamicY, dynamicZ, now,
                       totalMotionMilliGSeconds, activityLevel);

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
    Serial.print("動作激烈程度：");
    if (activityLevel == 1) {
      Serial.println("休息");
    } else if (activityLevel == 2) {
      Serial.println("輕度");
    } else {
      Serial.println("激烈");
    }
    Serial.print("平均動態加速度：");
    Serial.print(averageMotionG, 3);
    Serial.println(" g");
    Serial.print("累積總運動量：");
    Serial.print(totalMotionMilliGSeconds / 1000.0f, 3);
    Serial.println(" g·秒");
    lastSerialLogMs = now;
  }
}
