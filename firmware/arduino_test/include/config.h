/*
 * config.h - pinler ve sabitler (Arduino Uno test firmware'i)
 *
 * Pinler: breadboard'da A4988 ile kullanılacak. Numaralar Protoneer CNC Shield
 * V3 düzeniyle aynı seçildi; ileride shield'e geçilirse kablo değişmez. Başka
 * pin kullanırsan yalnızca aşağıdaki bölümü değiştir (bağlantı: README.md).
 *
 * Mekanik ve zamanlama sabitleri PIC firmware'i (B12, firmware_css/inc/config.h)
 * ile aynı. Böylece burada bulunan değerler (servo açıları, yön, hız) doğrudan
 * PIC tarafına taşınabilir.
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
constexpr uint8_t PIN_LED    = 13;

/* Limit anahtarı: anahtar GND'ye çeker -> basılı = LOW (PIC ile aynı).
   Uno'nun dahili pull-up'ı (~35 kOhm) kullanılıyor; PIC kartında 10k harici var.
   Kablo uzun ve gürültülüyse harici 10k + 100 nF ekle (bkz. "watch" testi). */
constexpr uint8_t LIMIT_PRESSED_LEVEL = LOW;
/* Hareket sırasında anahtar kaç ardışık okumada basılı sayılsın.
   1 = filtre yok (PIC'te LIMIT_FILTER kapalıyken olduğu gibi). */
constexpr uint8_t LIMIT_FILTER_READS = 1;

/* Yön: PIC firmware'i "+ yön = DIR yüksek" varsayıyor (motion.c: move_to).
   "+ yön" = limit anahtarından UZAKLAŞMA. Motor ters dönüyorsa burayı değil,
   motorun bir bobin çiftini ters bağla; yoksa PIC firmware'i de ters gider. */
constexpr uint8_t X_DIR_PLUS_LEVEL = HIGH;
constexpr uint8_t Y_DIR_PLUS_LEVEL = HIGH;

/* ---------------- Mekanik (PIC config.h ile aynı) ---------------- */
constexpr long  STEPS_PER_REV = 200L * 16;  /* 1,8° motor x 1/16 mikro adım */
constexpr float STEPS_PER_MM  = 80.0f;      /* GT2 kayış, 20 diş: 3200 / 40 mm */
constexpr float X_MAX_MM      = 420.0f;     /* X: çift destekli raylar */
constexpr float Y_MAX_MM      = 360.0f;     /* Y: kalem kolu */

/* ---------------- Hareket ---------------- */
constexpr float START_MM_S    = 5.0f;       /* başlangıç/bitiş hızı (START_MM_S) */
constexpr float ACCEL_MM_S2   = 500.0f;     /* ivme (ACCEL_MM_S2) */
constexpr float MAX_MM_S      = 62.5f;      /* PIC'in üst sınırı: 5000 adım/s */
constexpr float DEFAULT_MM_S  = 25.0f;      /* F1500 = 25 mm/s (F_DEFAULT) */

/* ---------------- Sıfırlama (G28 ile aynı adımlar) ---------------- */
constexpr float HOME_FAST_MM_S = 10.0f;     /* HOME_FAST 600 mm/dk */
constexpr float HOME_SLOW_MM_S = 1.0f;      /* HOME_SLOW 60 mm/dk */
constexpr float HOME_MAX_MM    = 450.0f;    /* HOME_MAX_MM (B12) */
constexpr float HOME_BACK_MM   = 2.0f;
constexpr float HOME_PULL_MM   = 1.0f;
constexpr float HOME_FREE_MM   = 5.0f;      /* başta basılıysa bu kadar uzaklaş */

/* ---------------- Servo (SG90, PIC servo.c ile aynı) ---------------- */
constexpr int SERVO_MIN_US  = 1000;         /* 0 derece */
constexpr int SERVO_MAX_US  = 2000;         /* 180 derece */
constexpr int SERVO_UP_US   = 1000;         /* kalem yukarı (SERVO_UP_US) */
constexpr int SERVO_DOWN_US = 1500;         /* kalem aşağı (SERVO_DOWN_US) */
constexpr int SERVO_WAIT_MS = 250;          /* yerine oturma beklemesi */
/* servous komutunun kabul ettiği aralık (mekanik ucu bulmak için daha geniş) */
constexpr int SERVO_TEST_MIN_US = 500;
constexpr int SERVO_TEST_MAX_US = 2500;

constexpr unsigned long BAUD = 115200;
