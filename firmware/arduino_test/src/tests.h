/*
 * tests.h - test komutlarının işleyicileri. Her test grubu kendi dosyasında:
 *   test_motor.cpp   motorlar, yön, mikro adım, adım kaçırma, kare çizimi
 *   test_servo.cpp   servo açısı, kalem yukarı/aşağı değerlerini bulma
 *   test_limits.cpp  limit anahtarları, parazit/sekme, sıfırlama (G28 gibi)
 */
#pragma once
#include <Arduino.h>

void servo_setup();
void pen_set(bool down);          /* test_servo.cpp; kare çizimi de kullanır */

bool cmd_en(uint8_t argc, char** argv);
bool cmd_move(uint8_t argc, char** argv);
bool cmd_steps(uint8_t argc, char** argv);
bool cmd_rev(uint8_t argc, char** argv);
bool cmd_sweep(uint8_t argc, char** argv);
bool cmd_square(uint8_t argc, char** argv);
bool cmd_pos(uint8_t argc, char** argv);
bool cmd_zero(uint8_t argc, char** argv);

bool cmd_servo(uint8_t argc, char** argv);
bool cmd_servous(uint8_t argc, char** argv);
bool cmd_pen(uint8_t argc, char** argv);
bool cmd_pensweep(uint8_t argc, char** argv);

bool cmd_limits(uint8_t argc, char** argv);
bool cmd_watch(uint8_t argc, char** argv);
bool cmd_home(uint8_t argc, char** argv);
