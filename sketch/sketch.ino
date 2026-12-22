#include "Arduino_RouterBridge.h"

void set_access_state(bool authorized) {
  digitalWrite(LED_BUILTIN, authorized ? HIGH : LOW);
  Monitor.print("[VisualMemory] Access ");
  Monitor.println(authorized ? "GRANTED" : "LOCKED");
}

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  Monitor.begin();
  Bridge.begin();
  Bridge.provide_safe("set_access_state", set_access_state);
}

void loop() {
  // Bridge handles incoming RPC calls in the background.
}
