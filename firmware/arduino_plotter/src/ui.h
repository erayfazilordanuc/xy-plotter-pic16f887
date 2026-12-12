/*
 * ui.h - butonlar ve LED (PIC ui.c karşılığı).
 */
#pragma once
#include <stdint.h>

enum : uint8_t { BTN_HOME = 0, BTN_PEN = 1 };
enum : uint8_t { BTN_NONE = 0, BTN_SHORT = 1, BTN_LONG = 2 };

void ui_init();
void ui_tick_1ms();                   /* Timer2 kesmesinden */
uint8_t btn_take(uint8_t which);      /* olayı al ve sıfırla */
void ui_set_error(bool on);           /* son komut hatalıysa LED sürekli yanar */
bool btn_pressed(uint8_t which);      /* M119 için ham durum */
