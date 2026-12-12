/* Servo.h (bilgisayar taklidi): son yazılan darbe genişliğini tutar. */
#pragma once
#include <cstdint>

extern int sim_servo_us;

class Servo {
 public:
  uint8_t attach(int, int, int) { return 0; }
  void writeMicroseconds(int us) { sim_servo_us = us; }
};
