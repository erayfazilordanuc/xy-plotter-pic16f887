/*
 * pen.cpp - kalem servosu (PIC servo.c karşılığı).
 *
 * PIC'te servo darbesi CCP1 kesmesiyle elle üretiliyordu; Uno'da Arduino'nun
 * Servo kütüphanesi (Timer1) aynı işi yapıyor. Davranış aynı:
 *   - açılışta kalem yukarı, durum biliniyor
 *   - M280 servoyu bir açıya götürür ve "kalem durumu bilinmiyor" der (B12):
 *     sonraki M3/M5 servoyu mutlaka hareket ettirir
 *   - M3/M5 zaten o konumdaysa beklemez; değilse 250 ms bekler
 */
#include <Arduino.h>
#include <Servo.h>

#include "pen.h"
#include "plotter.h"

bool pen_down = false;
static bool pen_known = true;
static Servo servo;

static void servo_set_us(int us) {
  if (us < SERVO_MIN_US) us = SERVO_MIN_US;
  if (us > SERVO_MAX_US) us = SERVO_MAX_US;
  servo.writeMicroseconds(us);
}

void pen_init() {
  servo.attach(PIN_SERVO, SERVO_MIN_US, SERVO_MAX_US);
  servo_set_us(SERVO_UP_US);                 /* açılışta kalem yukarı */
}

void servo_set_deg(uint8_t deg) {
  servo_set_us(SERVO_MIN_US + (uint16_t)deg * 50 / 9);    /* 1000 us / 180 derece */
  pen_known = false;                         /* sonraki M3/M5 servoyu mutlaka oynatsın */
  delay(SERVO_WAIT_MS);
}

void pen_set(bool down) {
  if (pen_known && down == pen_down) return; /* zaten o konumda */
  servo_set_us(down ? SERVO_DOWN_US : SERVO_UP_US);
  pen_down = down;
  pen_known = true;
  delay(SERVO_WAIT_MS);                      /* kalem yerine oturmadan hareket etme */
}
