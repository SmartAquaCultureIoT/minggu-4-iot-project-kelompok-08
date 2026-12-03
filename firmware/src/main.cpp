#include <Arduino.h>
#include <ArduinoJson.h>

const char* NODE_ID = "ESP32_UNIB_01";
const int POT_PIN = 34;  // Pin ADC pembaca tegangan analog
uint32_t seq = 0;        // Nomor urut paket (dipakai gateway dan skema Protobuf)

void setup() {
  Serial.begin(115200);
  while (!Serial) { delay(10); }
  pinMode(POT_PIN, INPUT);
  analogReadResolution(12);  // ADC 12-bit (0 - 4095)
}

void loop() {
  StaticJsonDocument<256> doc;
  doc["node_id"] = NODE_ID;
  doc["timestamp"] = (uint32_t)(millis() / 1000);  // detik sejak ESP32 menyala
  doc["seq"] = ++seq;

  // Simulasi pembacaan parameter lingkungan terkalibrasi
  int raw_adc = analogRead(POT_PIN);
  float voltage = (raw_adc / 4095.0f) * 3.3f;
  float temp = 25.0f + (voltage * 4.0f);                       // 25.0 - 38.2 C
  float hum = 60.0f + ((4095 - raw_adc) / 4095.0f) * 30.0f;    // 60 - 90 %
  float battery = 3.6f + (voltage / 3.3f) * 0.6f;              // 3.6 - 4.2 V

  doc["temp"] = round(temp * 100.0) / 100.0;
  doc["hum"] = round(hum * 10.0) / 10.0;
  doc["lux"] = map(raw_adc, 0, 4095, 100, 1200);
  doc["battery"] = round(battery * 100.0) / 100.0;
  doc["status"] = (battery > 3.7f) ? "NORMAL" : "LOW_BAT";

  // Serialisasikan dan kirim dengan pembatas newline
  serializeJson(doc, Serial);
  Serial.println();

  delay(2000);  // Interval pengiriman 2 detik
}
