/*
 * plotter.h - protokol ve hareket sabitleri (PIC firmware B12 ile birebir aynı).
 *
 * Kaynak: firmware/firmware_ccs/inc/config.h ve src/gcode.c. PIC tarafında bir
 * değer değişirse burada da değişmeli; masaüstü uygulaması iki kartı aynı
 * kabul ediyor (docs/protocol.md). Pinler ve mekanik: arduino_common/include/board.h.
 */
#pragma once
#include <stdint.h>
#include "board.h"

#define FIRMWARE_VERSION "B12"

/* Seri hat */
constexpr unsigned long BAUD = 9600;        /* #use rs232(baud=9600) */
constexpr uint8_t LINE_MAX = 32;            /* 31 karakter + 0; fazlası ERR 6 */

/* Hata kodları (gcode.c) */
enum : uint8_t { E_OK = 0, E_KOMUT = 1, E_SAYI = 2, E_PARAM = 3, E_SINIR = 4,
                 E_HOME = 5, E_UZUN = 6 };

/* mm -> adım (80 adım/mm). PIC: #define MM(x) ((x) * 80) */
constexpr int32_t MM(int32_t mm) { return mm * 80; }

/* Hız (mm/dk) */
constexpr uint16_t F_MIN = 10;
constexpr uint16_t F_MAX = 3000;
constexpr uint16_t F_DEFAULT = 1500;

/* İvme: faz artışı birimi adım/s x 6,5536 (100 us tik, 16 bit faz).
   ACC_DINC her 1 ms'de eklenen artış (500 mm/s²), START_INC 5 mm/s. */
constexpr uint16_t ACC_DINC = 262;
constexpr uint16_t START_INC = 2621;
constexpr uint8_t RAMP_UP = 1;              /* durgun hızdan hızlanarak başla */
constexpr uint8_t RAMP_DN = 2;              /* sona doğru yavaşlayarak dur */

/* Çalışma alanı: 0..X_MAX_MM, 0..Y_MAX_MM. Kontrol |v - L/2| <= L/2 biçiminde
   (PIC'teki out_of ile aynı); yarım değerler adım cinsinden. */
constexpr int32_t X_HALF = (int32_t)X_MAX_MM * 40;   /* 16800 adım = 210 mm */
constexpr int32_t Y_HALF = (int32_t)Y_MAX_MM * 40;   /* 14400 adım = 180 mm */
/* Yay hesabı 16 bit: tam daire her eksende 0..32766 adım (409,575 mm) içinde
   kalmalı. Kısa eksende eksenin kendisi. */
constexpr int32_t ARC_HALF_MAX = 16383;
constexpr int32_t ARC_X_HALF = X_HALF < ARC_HALF_MAX ? X_HALF : ARC_HALF_MAX;
constexpr int32_t ARC_Y_HALF = Y_HALF < ARC_HALF_MAX ? Y_HALF : ARC_HALF_MAX;

/* Sıfırlama hızları (mm/dk) */
constexpr uint16_t HOME_FAST = 600;
constexpr uint16_t HOME_SLOW = 60;
