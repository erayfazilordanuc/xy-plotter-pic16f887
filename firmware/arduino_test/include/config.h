/*
 * config.h - test firmware'ine özel sabitler (Arduino Uno).
 *
 * Pinler, yön, mekanik ve servo değerleri ortak dosyada:
 * firmware/arduino_common/include/board.h (arduino_plotter da onu kullanır).
 * Burada yalnızca testlerin kullandığı kayan noktalı hız değerleri var.
 */
#pragma once
#include "board.h"

/* Hareket sırasında anahtar kaç ardışık okumada basılı sayılsın.
   1 = filtre yok (PIC'te LIMIT_FILTER kapalıyken olduğu gibi). */
constexpr uint8_t LIMIT_FILTER_READS = 1;

/* ---------------- Hareket (PIC config.h ile aynı değerler, mm/s) ---------------- */
constexpr float START_MM_S    = 5.0f;       /* başlangıç/bitiş hızı (START_MM_S) */
constexpr float ACCEL_MM_S2   = 500.0f;     /* ivme (ACCEL_MM_S2) */
constexpr float MAX_MM_S      = 62.5f;      /* PIC'in üst sınırı: 5000 adım/s */
constexpr float DEFAULT_MM_S  = 25.0f;      /* F1500 = 25 mm/s (F_DEFAULT) */

/* ---------------- Sıfırlama hızları ---------------- */
constexpr float HOME_FAST_MM_S = 10.0f;     /* HOME_FAST 600 mm/dk */
constexpr float HOME_SLOW_MM_S = 1.0f;      /* HOME_SLOW 60 mm/dk */

/* servous komutunun kabul ettiği aralık (mekanik ucu bulmak için daha geniş) */
constexpr int SERVO_TEST_MIN_US = 500;
constexpr int SERVO_TEST_MAX_US = 2500;

constexpr unsigned long BAUD = 115200;
