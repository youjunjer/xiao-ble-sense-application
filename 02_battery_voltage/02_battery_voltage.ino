#include <Arduino.h>
#include <Adafruit_TinyUSB.h>

constexpr uint8_t SAMPLE_COUNT = 16;
constexpr float ADC_REFERENCE_MV = 3000.0f;
constexpr float ADC_COUNTS = 4096.0f;  // 12-bit ADC
constexpr float VBAT_DIVIDER_RATIO = (1000.0f + 510.0f) / 510.0f;

void setup() {
  pinMode(VBAT_ENABLE, OUTPUT);
  digitalWrite(VBAT_ENABLE, LOW);  // Keep the divider enabled during charging.
  analogReference(AR_INTERNAL_3_0);
  analogReadResolution(12);
  Serial.begin(115200);
  delay(10);
}

void loop() {
  uint32_t sum = 0;
  for (uint8_t i = 0; i < SAMPLE_COUNT; ++i) {
    sum += analogRead(PIN_VBAT);
  }

  const float adcAverage = sum / float(SAMPLE_COUNT);
  const float batteryMv = adcAverage * ADC_REFERENCE_MV / ADC_COUNTS
                          * VBAT_DIVIDER_RATIO;
  if (Serial) {
    Serial.print("adc=");
    Serial.print(adcAverage, 1);
    Serial.print(", battery_mv=");
    Serial.print(batteryMv, 0);
    Serial.print(", vbus=");
    Serial.println((NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk) ? 1 : 0);
  }
  delay(1000);
}
