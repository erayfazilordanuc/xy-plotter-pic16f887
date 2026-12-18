/*
 * board.h - Arduino Uno kartının pinleri ve mekanik sabitler (ORTAK).
 *
 * İki Arduino firmware'i de bu dosyayı kullanır:
 *   firmware/arduino_test     donanım test menüsü (motor, servo, anahtar)
 *   firmware/arduino_plotter  PIC firmware B12'nin Arduino karşılığı (aynı protokol)
 * Kabloyu değiştirirsen yalnızca burayı değiştir; iki firmware de aynı pinleri
 * kullanmaya devam eder. (platformio.ini: build_flags = -I ../arduino_common/include)
 *
 * Pin numaraları Protoneer CNC Shield V3 düzeniyle aynı seçildi: breadboard'dan
 * shield'e geçilirse kablo değişmez. Mekanik değerler PIC firmware'iyle
 * (firmware_css/inc/config.h, B12) aynı.
 */
#pragma once
#include <Arduino.h>

/* ---------------- Pinler (breadboard; CNC Shield V3 ile uyumlu) ---------------- */
constexpr uint8_t PIN_X_STEP = 2;
constexpr uint8_t PIN_Y_STEP = 3;
constexpr uint8_t PIN_X_DIR  = 5;
constexpr uint8_t PIN_Y_DIR  = 6;
constexpr uint8_t PIN_EN     = 8;    /* A4988 ENABLE: LOW = açık (PIC'te RD4 ile aynı mantık) */
constexpr uint8_t PIN_X_LIM  = 9;    /* X limit anahtarı (shield'de "X-") */
constexpr uint8_t PIN_Y_LIM  = 10;   /* Y limit anahtarı (shield'de "Y-") */
constexpr uint8_t PIN_SERVO  = 11;   /* servo sinyali (shield'de "Z+"); servo 5V'unu ayrı al */
constexpr uint8_t PIN_LED    = 13;   /* kart üstündeki LED (PIC'te RD7) */
/* Butonlar (isteğe bağlı; takılı değilse dahili pull-up yüzünden basılmamış okunur).
   PIC'teki BTN1 (RB2) ve BTN2 (RB4) karşılığı. Shield'de "Abort" / "Hold" uçları. */
constexpr uint8_t PIN_BTN1   = A0;   /* kısa: G28, 1 s basılı: M800 demo */
constexpr uint8_t PIN_BTN2   = A1;   /* kısa: kalem indir / kaldır */

/* Limit anahtarı: anahtar GND'ye çeker -> basılı = LOW (PIC ile aynı).
   Uno'nun dahili pull-up'ı (~35 kOhm) kullanılıyor; PIC kartında 10k harici var.
   NC anahtar kullanırsan HIGH yap. */
constexpr uint8_t LIMIT_PRESSED_LEVEL = LOW;

/* Yön: PIC firmware'i "+ yön = DIR yüksek" varsayıyor (motion.c: move_to).
   "+ yön" = limit anahtarından UZAKLAŞMA. Motor ters dönüyorsa burayı değil,
   motorun bir bobin çiftini ters bağla; yoksa PIC firmware'i de ters gider. */
constexpr uint8_t X_DIR_PLUS_LEVEL = HIGH;
constexpr uint8_t Y_DIR_PLUS_LEVEL = HIGH;

/* ---------------- Mekanik (PIC config.h ile aynı) ---------------- */
constexpr long  STEPS_PER_REV = 200L * 16;  /* 1,8° motor x 1/16 mikro adım */
constexpr float STEPS_PER_MM  = 80.0f;      /* GT2 kayış, 20 diş: 3200 / 40 mm */
constexpr int   X_MAX_MM      = 420;        /* X: çift destekli raylar */
constexpr int   Y_MAX_MM      = 360;        /* Y: kalem kolu */

/* ---------------- Servo (SG90, PIC servo.c ile aynı) ---------------- */
constexpr int SERVO_MIN_US  = 1000;         /* 0 derece */
constexpr int SERVO_MAX_US  = 2000;         /* 180 derece */
constexpr int SERVO_UP_US   = 1500;         /* kalem yukarı (SERVO_UP_US) */
constexpr int SERVO_DOWN_US = 1000;         /* kalem aşağı (SERVO_DOWN_US) */
constexpr int SERVO_WAIT_MS = 250;          /* yerine oturma beklemesi */

/* ---------------- Sıfırlama (G28, PIC config.h ile aynı) ---------------- */
constexpr int HOME_MAX_MM  = 450;           /* bu kadar gidip anahtar yoksa hata */
constexpr int HOME_BACK_MM = 2;             /* hızlı aramadan sonra geri çekilme */
constexpr int HOME_PULL_MM = 1;             /* sıfır noktası anahtardan bu kadar içeride */
constexpr int HOME_FREE_MM = 5;             /* başta basılıysa bu kadar uzaklaş */
