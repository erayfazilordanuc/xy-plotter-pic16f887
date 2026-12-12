/*
 * motion.h - eksen hareketi (PIC motion.c'nin Arduino karşılığı).
 */
#pragma once
#include <stdint.h>

extern volatile uint8_t motion_busy;        /* 1: hareket sürüyor (ISR adım atıyor) */
extern uint32_t arc_ms;                     /* son yayın toplam süresi (ms) */

void motion_init();
void motion_tick_100us();                   /* Timer2 kesmesinden: adım */
void motion_tick_1ms();                     /* Timer2 kesmesinden: ivme */

void motors_enable(bool on);
int32_t pos_x_get();
int32_t pos_y_get();
void pos_set(int32_t x, int32_t y);

/* (tx, ty) adım noktasına f mm/dk ile düz git; süreyi (ms) döndürür */
uint16_t move_to(int32_t tx, int32_t ty, uint16_t f, uint8_t flags);
/* Yay: 0 tamam, 1 parametre hatası, 2 sınır hatası */
uint8_t arc_to(int32_t tx, int32_t ty, int32_t ci, int32_t cj, bool ccw, uint16_t f);
/* Bir ekseni sıfırla (G28): başarıda true */
bool home_axis(uint8_t axis);

bool limit_pressed(uint8_t axis);           /* 0 = X, 1 = Y */
