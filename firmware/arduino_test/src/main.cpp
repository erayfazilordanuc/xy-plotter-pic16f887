/*
 * XY Plotter - Arduino Uno donanım test firmware'i
 *
 * PIC kartından önce mekaniği ve elektroniği (A4988, motorlar, servo, limit
 * anahtarları) ayrı ayrı denemek için. Tek firmware: kart bir kez yüklenir,
 * testler seri terminalden komutla seçilir ("help" listeyi verir).
 *
 *   main.cpp         komut tablosu ve ana döngü
 *   cli.cpp          satır okuma, kelimelere bölme, sayı okuma
 *   motion.cpp       rampalı step motor sürme (motor ve limit testleri ortak)
 *   test_motor.cpp   motor testleri
 *   test_servo.cpp   servo testleri
 *   test_limits.cpp  limit anahtarı ve sıfırlama testleri
 *   include/config.h pinler ve sabitler (PIC config.h ile aynı değerler)
 *
 * Her komut "ok" ya da "ERR <neden>" ile biter. Uzun süren bir testi
 * durdurmak için Enter'a basmak yeter.
 */
#include <Arduino.h>

#include "cli.h"
#include "config.h"
#include "motion.h"
#include "tests.h"

static bool cmd_help(uint8_t argc, char** argv);
static bool cmd_info(uint8_t argc, char** argv);

static const Command COMMANDS[] = {
  {"help", cmd_help, "help", "komut listesi"},
  {"info", cmd_info, "info", "pinler ve sabitler"},
  /* motor */
  {"en", cmd_en, "en [on|off]", "suruculeri ac/kapat"},
  {"rev", cmd_rev, "rev <x|y> [tur]", "mikro adim testi: 1 tur = 3200 adim"},
  {"move", cmd_move, "move <x|y> <mm> [mm/s]", "rampali hareket; + = anahtardan uzaklas"},
  {"steps", cmd_steps, "steps <x|y> <adim> [adim/s]", "rampasiz, sabit hiz"},
  {"sweep", cmd_sweep, "sweep <x|y> <mm> [tekrar] [mm/s]", "ileri geri: adim kacirma testi"},
  {"square", cmd_square, "square <mm> [mm/s]", "kalem asagi kare ciz"},
  {"pos", cmd_pos, "pos", "sayilan konum"},
  {"zero", cmd_zero, "zero", "konumu (0, 0) yap"},
  /* servo */
  {"servo", cmd_servo, "servo <0-180> | servo off", "servo acisi (PIC formulu)"},
  {"servous", cmd_servous, "servous <500-2500>", "servo darbesi (us)"},
  {"pen", cmd_pen, "pen up|down", "PIC'teki kalem degerleri"},
  {"pensweep", cmd_pensweep, "pensweep [tekrar]", "kalem indir/kaldir tekrari"},
  /* limit */
  {"limits", cmd_limits, "limits", "anahtar durumu"},
  {"watch", cmd_watch, "watch [move]", "canli izleme, sekme/parazit sayaci"},
  {"home", cmd_home, "home [x|y|all]", "G28 ile ayni sifirlama; mesafeyi olcer"},
};
static const uint8_t N_COMMANDS = sizeof(COMMANDS) / sizeof(COMMANDS[0]);

static bool cmd_help(uint8_t, char**) {
  for (uint8_t i = 0; i < N_COMMANDS; i++) {
    Serial.print(F("  "));
    Serial.print(COMMANDS[i].usage);
    for (int8_t pad = 34 - (int8_t)strlen(COMMANDS[i].usage); pad > 0; pad--) Serial.print(' ');
    Serial.println(COMMANDS[i].help);
  }
  Serial.println(F("Uzun bir testi durdurmak icin Enter'a bas."));
  return true;
}

static bool cmd_info(uint8_t, char**) {
  // Pinler config.h'den okunur: pin degistirilince burasi da dogru kalir.
  Serial.print(F("Pinler: X STEP=")); Serial.print(PIN_X_STEP);
  Serial.print(F(" DIR=")); Serial.print(PIN_X_DIR);
  Serial.print(F(" LIM=")); Serial.print(PIN_X_LIM);
  Serial.print(F(" | Y STEP=")); Serial.print(PIN_Y_STEP);
  Serial.print(F(" DIR=")); Serial.print(PIN_Y_DIR);
  Serial.print(F(" LIM=")); Serial.println(PIN_Y_LIM);
  Serial.print(F("        EN=")); Serial.print(PIN_EN);
  Serial.print(F(" (LOW=acik) | SERVO=")); Serial.print(PIN_SERVO);
  Serial.print(F(" | limit basili = "));
  Serial.println(LIMIT_PRESSED_LEVEL == LOW ? F("LOW (NO anahtar)") : F("HIGH (NC anahtar)"));
  Serial.print(F("Adim/mm: "));
  Serial.print(STEPS_PER_MM, 1);
  Serial.print(F("  Adim/tur: "));
  Serial.println(STEPS_PER_REV);
  Serial.print(F("Hiz: baslangic "));
  Serial.print(START_MM_S, 1);
  Serial.print(F(" mm/s, ivme "));
  Serial.print(ACCEL_MM_S2, 0);
  Serial.print(F(" mm/s2, varsayilan "));
  Serial.print(DEFAULT_MM_S, 1);
  Serial.println(F(" mm/s"));
  Serial.print(F("Kalem: yukari "));
  Serial.print(SERVO_UP_US);
  Serial.print(F(" us, asagi "));
  Serial.print(SERVO_DOWN_US);
  Serial.println(F(" us"));
  return true;
}

void setup() {
  Serial.begin(BAUD);
  pinMode(PIN_LED, OUTPUT);
  motion_init();
  servo_setup();
  Serial.println();
  Serial.println(F("XY Plotter Arduino test firmware'i hazir. Komutlar icin: help"));
  Serial.println(F("Suruculer kapali basladi; ilk hareket acar (ya da: en on)."));
}

void loop() {
  static uint8_t argc;
  static char* argv[CLI_MAX_ARGS];
  /* Bekleme sırasında LED 1 Hz yanıp söner (PIC'teki gibi: kart çalışıyor) */
  digitalWrite(PIN_LED, (millis() / 500) & 1);

  if (!cli_read_line(&argc, argv)) return;
  for (uint8_t i = 0; i < N_COMMANDS; i++) {
    if (!strcmp(argv[0], COMMANDS[i].name)) {
      if (COMMANDS[i].fn(argc, argv)) Serial.println(F("ok"));
      return;
    }
  }
  cli_error(F("bilinmeyen komut (help)"));
}
