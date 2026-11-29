#include <Arduino.h>
#include <Adafruit_TinyUSB.h>
#include <LSM6DS3.h>
#include <Wire.h>

LSM6DS3 imu(I2C_MODE, 0x6A);

const uint8_t bluePin = D0;
const uint8_t redPin = D1;
const uint8_t greenPin = D2;
const bool commonAnode = true;
const uint8_t LED_ON_LEVEL = commonAnode ? LOW : HIGH;
const uint8_t LED_OFF_LEVEL = commonAnode ? HIGH : LOW;

const float motionThresholdG = 0.20f;
const float baselineFollowRate = 0.01f;
const unsigned long sampleIntervalMs = 20;
const unsigned long ledHoldMs = 400;
const unsigned long serialLogIntervalMs = 500;

float baselineX = 0.0f;
float baselineY = 0.0f;
float baselineZ = 0.0f;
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
    delay(sampleIntervalMs);
  }

  baselineX = sumX / 40.0f;
  baselineY = sumY / 40.0f;
  baselineZ = sumZ / 40.0f;
  Serial.println("校正完成，開始偵測動作");
}

void setup() {
  pinMode(bluePin, OUTPUT);
  pinMode(redPin, OUTPUT);
  pinMode(greenPin, OUTPUT);
  setColor(false, false, false);

  Serial.begin(115200);
  Serial.println("XIAO BLE Sense 動作感測燈號啟動");

  if (imu.begin() != 0) {
    Serial.println("錯誤：無法啟動內建加速度感測器，請檢查感測器連線");
    return;
  }

  imuReady = true;
  calibrateSensor();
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
  const float changeX = fabsf(accelX - baselineX);
  const float changeY = fabsf(accelY - baselineY);
  const float changeZ = fabsf(accelZ - baselineZ);
  const float largestChange = max(changeX, max(changeY, changeZ));

  if (largestChange >= motionThresholdG) {
    if (changeZ >= changeX && changeZ >= changeY) {
      setColor(true, false, false);
      if (lastMotionAxis != 3 || now - lastSerialLogMs >= serialLogIntervalMs) {
        printMotion("上下", changeZ);
        lastSerialLogMs = now;
      }
      lastMotionAxis = 3;
    } else if (changeX >= changeY) {
      setColor(false, false, true);
      if (lastMotionAxis != 1 || now - lastSerialLogMs >= serialLogIntervalMs) {
        printMotion("左右", changeX);
        lastSerialLogMs = now;
      }
      lastMotionAxis = 1;
    } else {
      setColor(false, true, false);
      if (lastMotionAxis != 2 || now - lastSerialLogMs >= serialLogIntervalMs) {
        printMotion("前後", changeY);
        lastSerialLogMs = now;
      }
      lastMotionAxis = 2;
    }

    lastMotionMs = now;
    baselineX = accelX;
    baselineY = accelY;
    baselineZ = accelZ;
  } else {
    baselineX += (accelX - baselineX) * baselineFollowRate;
    baselineY += (accelY - baselineY) * baselineFollowRate;
    baselineZ += (accelZ - baselineZ) * baselineFollowRate;

    if (now - lastMotionMs >= ledHoldMs) {
      setColor(false, false, false);
      lastMotionAxis = 0;
    }
  }
}


