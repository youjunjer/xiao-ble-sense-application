#include <Arduino.h>
#include <Adafruit_TinyUSB.h>

// 共陽極 RGB 燈預設低電位點亮，三色腳位依序為 D0、D1、D2。
const uint8_t bluePin = D0;
const uint8_t redPin = D1;
const uint8_t greenPin = D2;
const bool commonAnode = true;
const uint8_t LED_ACTIVE_LEVEL = commonAnode ? LOW : HIGH;
const uint8_t LED_INACTIVE_LEVEL = commonAnode ? HIGH : LOW;

void showColor(const char* colorName, bool blueOn, bool redOn, bool greenOn) {
  digitalWrite(bluePin, blueOn ? LED_ACTIVE_LEVEL : LED_INACTIVE_LEVEL);
  digitalWrite(redPin, redOn ? LED_ACTIVE_LEVEL : LED_INACTIVE_LEVEL);
  digitalWrite(greenPin, greenOn ? LED_ACTIVE_LEVEL : LED_INACTIVE_LEVEL);
  Serial.print("目前顏色：");
  Serial.println(colorName);
}

void setup() {
  pinMode(bluePin, OUTPUT);
  pinMode(redPin, OUTPUT);
  pinMode(greenPin, OUTPUT);

  Serial.begin(115200);
  Serial.println("RGB 燈顏色循環開始");
}

void loop() {
  showColor("藍色", true, false, false);
  delay(3000);

  showColor("紅色", false, true, false);
  delay(3000);

  showColor("綠色", false, false, true);
  delay(3000);

  showColor("白色", true, true, true);
  delay(3000);

  showColor("黑色（全部關閉）", false, false, false);
  delay(3000);
}


