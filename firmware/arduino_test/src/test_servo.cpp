/*
 * test_servo.cpp - SG90 kalem servosu testleri.
 *
 * Amaç: kalemin gerçekten kalktığı ve kağıda değdiği darbe genişliklerini
 * bulmak. Bulunan değerler PIC firmware'inde config.h'deki SERVO_UP_US ve
 * SERVO_DOWN_US'a yazılır. Açı -> darbe dönüşümü PIC'teki ile aynı:
 * 0° = 1000 us, 180° = 2000 us (servo.c: servo_set_deg).
 */
#include <Servo.h>

#include "cli.h"
#include "config.h"
#include "tests.h"

static Servo servo;
static int current_us = SERVO_UP_US;

static void write_us(int us, bool wait) {
  if (!servo.attached()) servo.attach(PIN_SERVO, SERVO_TEST_MIN_US, SERVO_TEST_MAX_US);
  servo.writeMicroseconds(us);
  current_us = us;
  if (wait) delay(SERVO_WAIT_MS);
}

void servo_setup() {
  write_us(SERVO_UP_US, false);          /* açılışta kalem yukarı (PIC gibi) */
}

void pen_set(bool down) {
  write_us(down ? SERVO_DOWN_US : SERVO_UP_US, true);
}

static void print_us() {
  Serial.print(F("servo: "));
  Serial.print(current_us);
  Serial.print(F(" us"));
  if (current_us >= SERVO_MIN_US && current_us <= SERVO_MAX_US) {
    Serial.print(F(" = "));
    Serial.print((current_us - SERVO_MIN_US) * 9L / 50);   /* PIC formülünün tersi */
    Serial.print(F(" derece"));
  }
  Serial.println();
}

bool cmd_servo(uint8_t argc, char** argv) {
  long deg;
  if (argc >= 2 && !strcmp(argv[1], "off")) {
    servo.detach();                      /* darbe yok: servo serbest, titreme testi için */
    Serial.println(F("servo darbesi kesildi"));
    return true;
  }
  if (argc < 2 || !cli_long(argv[1], &deg) || deg < 0 || deg > 180)
    return cli_error(F("servo <0-180> | servo off"));
  write_us(SERVO_MIN_US + (int)(deg * 50 / 9), true);       /* PIC: 1000 + açı x 50/9 */
  print_us();
  return true;
}

bool cmd_servous(uint8_t argc, char** argv) {
  long us;
  if (argc < 2 || !cli_long(argv[1], &us) || us < SERVO_TEST_MIN_US || us > SERVO_TEST_MAX_US)
    return cli_error(F("servous <500-2500>"));
  if (us < SERVO_MIN_US || us > SERVO_MAX_US)
    Serial.println(F("UYARI: PIC firmware'i yalnizca 1000-2000 us uretir."));
  write_us((int)us, true);
  print_us();
  return true;
}

bool cmd_pen(uint8_t argc, char** argv) {
  if (argc < 2) return cli_error(F("pen up|down"));
  if (!strcmp(argv[1], "up")) pen_set(false);
  else if (!strcmp(argv[1], "down")) pen_set(true);
  else return cli_error(F("pen up|down"));
  print_us();
  return true;
}

bool cmd_pensweep(uint8_t argc, char** argv) {
  long n = 5;
  if (argc > 1 && (!cli_long(argv[1], &n) || n < 1)) return cli_error(F("pensweep [tekrar]"));
  Serial.println(F("Kalem her seferinde kagida degmeli ve tamamen kalkmali."));
  Serial.println(F("250 ms yetmiyorsa PIC'te SERVO_WAIT_MS'i artir."));
  for (long i = 0; i < n; i++) {
    pen_set(true);
    pen_set(false);
    if (Serial.available()) {
      while (Serial.available()) Serial.read();
      return cli_error(F("kullanici durdurdu"));
    }
  }
  return true;
}
