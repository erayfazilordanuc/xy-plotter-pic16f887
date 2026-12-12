/*
 * pen.h - kalem servosu (PIC servo.c karşılığı).
 */
#pragma once
#include <stdint.h>

extern bool pen_down;

void pen_init();
void pen_set(bool down);              /* M3 / M5 */
void servo_set_deg(uint8_t deg);      /* M280 S<derece> */
