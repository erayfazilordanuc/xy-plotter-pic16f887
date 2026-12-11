/*
 * motion.h - step motor sürme: hızlanma/yavaşlama rampalı tek eksen hareketi.
 * Motor ve limit testleri bunu ortak kullanır.
 */
#pragma once
#include <Arduino.h>

enum Axis : uint8_t { AXIS_X = 0, AXIS_Y = 1 };

struct MoveResult {
  long steps_done;          /* atılan adım */
  bool aborted;             /* terminalden tuşa basılarak durduruldu */
  bool hit_limit;           /* eksi yönde giderken limit anahtarı basıldı */
  unsigned long ms;         /* süre */
};

void motion_init();
void motors_enable(bool on);
bool motors_enabled();

/* steps > 0: + yön (anahtardan uzaklaş), < 0: - yön (anahtara doğru).
   ramp: PIC gibi START_MM_S'den ACCEL_MM_S2 ile hızlan / yavaşla.
   stop_on_limit: - yönde giderken anahtar basılınca hemen dur (sıfırlama ve
   güvenlik için; + yönde anahtar zaten basılı olabilir, orada bakılmaz). */
MoveResult move_steps(Axis axis, long steps, float max_steps_s, bool ramp, bool stop_on_limit);
MoveResult move_mm(Axis axis, float mm, float mm_s, bool stop_on_limit = true);

bool limit_pressed(Axis axis);
bool abort_requested();               /* terminalden bir şey geldiyse true (ve atar) */

long position_steps(Axis axis);
void set_position_steps(Axis axis, long steps);

const char* axis_name(Axis axis);
bool parse_axis(const char* text, Axis* out);
