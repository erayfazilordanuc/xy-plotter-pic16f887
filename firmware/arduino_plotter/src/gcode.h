/*
 * gcode.h - satır toplama, ayrıştırma, çalıştırma (PIC gcode.c karşılığı).
 */
#pragma once
#include <stdint.h>

enum : uint8_t { CMD_HOME = 0, CMD_PEN = 1, CMD_DEMO = 2 };

extern uint8_t gcode_err;             /* son çalışan satırın hata kodu */

bool gcode_input(char c);             /* karakter ekle; satır tamamlandıysa true */
bool gcode_load_preset(uint8_t id);   /* buton komutunu satıra yaz (G28 / M3-M5 / M800) */
bool gcode_load_line(const char* text);   /* demo satırını satıra yaz ve göster */
void gcode_execute();                 /* satırı çalıştır, "ok" / "ERR n" yaz */

/* demo (PIC program.c) */
void demo_start();
void demo_stop();
bool demo_load_next();
