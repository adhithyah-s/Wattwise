// WattWise ESP32 meter client (example). Posts one aggregate reading per 15-minute interval.
// Privacy: the device sends only average kW and an aggregate occupant count. No MAC addresses,
// images or personal identifiers leave the device.
#include <WiFi.h>
#include <HTTPClient.h>
#include <time.h>

const char* WIFI_SSID   = "YOUR_SSID";
const char* WIFI_PASS   = "YOUR_PASSWORD";
const char* ENDPOINT    = "https://your-wattwise-host/api/ingest/readings";
const char* DEVICE_KEY  = "set-in-provisioning-not-in-source";   // issued per device, stored hashed on the server
const char* ROOM_ID     = "lab-a";

double energyWh = 0;            // accumulate from your CT clamp / energy IC (e.g. PZEM-004T)
int occupantCount = 0;          // from an aggregate people counter, never per-person data

void setup() {
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  configTzTime("IST-5:30", "pool.ntp.org");
}

void loop() {
  struct tm now;
  getLocalTime(&now);
  // ... sample the meter every second and add to energyWh ...
  if (now.tm_min % 15 == 0 && now.tm_sec == 0) {
    char ts[32];
    strftime(ts, sizeof ts, "%Y-%m-%dT%H:%M:00+05:30", &now);
    double avgKw = energyWh / 1000.0 / 0.25;   // average kW over the interval
    String body = String("{\"readings\":[{\"room\":\"") + ROOM_ID + "\",\"interval_end\":\"" + ts +
                  "\",\"kw\":" + String(avgKw, 3) + ",\"occupants\":" + occupantCount + "}]}";
    HTTPClient http;
    http.begin(ENDPOINT);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Device-Key", DEVICE_KEY);
    int status = http.POST(body);   // resending the same interval is safe: the server deduplicates
    http.end();
    if (status == 200) energyWh = 0;   // keep accumulating and retry on failure
    delay(1000);
  }
  delay(200);
}
