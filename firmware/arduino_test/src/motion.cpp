/*
 * motion.cpp - step motor sürme.
 *
 * Hız profili PIC firmware'iyle aynı mantıkta: START_MM_S'den başla, ACCEL_MM_S2
 * ile hızlan, sona yaklaşınca aynı ivmeyle yavaşla. Uygulama farklı: PIC'te
 * Timer2 kesmesinde faz biriktirici var; burada test kolay okunsun diye her
 * adımın zamanı micros() ile bekleniyor (bloklayan döngü). Test sırasında
 * Arduino başka iş yapmadığı için bu yeterli.
 */
#include "motion.h"
#include "config.h"

static long pos[2] = {0, 0};
static bool enabled = false;

static const uint8_t STEP_PIN[2] = {PIN_X_STEP, PIN_Y_STEP};
static const uint8_t DIR_PIN[2] = {PIN_X_DIR, PIN_Y_DIR};
static const uint8_t LIM_PIN[2] = {PIN_X_LIM, PIN_Y_LIM};
static const uint8_t DIR_PLUS[2] = {X_DIR_PLUS_LEVEL, Y_DIR_PLUS_LEVEL};

void motion_init() {
  digitalWrite(PIN_EN, HIGH);            /* önce değer: sürücüler kapalı başlasın */
  pinMode(PIN_EN, OUTPUT);
  for (uint8_t i = 0; i < 2; i++) {
    pinMode(STEP_PIN[i], OUTPUT);
    pinMode(DIR_PIN[i], OUTPUT);
    pinMode(LIM_PIN[i], INPUT_PULLUP);
  }
}

void motors_enable(bool on) {
  digitalWrite(PIN_EN, on ? LOW : HIGH);
  enabled = on;
}

bool motors_enabled() { return enabled; }

bool limit_pressed(Axis axis) {
  return digitalRead(LIM_PIN[axis]) == LIMIT_PRESSED_LEVEL;
}

bool abort_requested() {
  if (!Serial.available()) return false;
  delay(5);                              /* satırın geri kalanı da gelsin */
  while (Serial.available()) Serial.read();
  return true;
}

long position_steps(Axis axis) { return pos[axis]; }
void set_position_steps(Axis axis, long steps) { pos[axis] = steps; }

const char* axis_name(Axis axis) { return axis == AXIS_X ? "X" : "Y"; }

bool parse_axis(const char* text, Axis* out) {
  if (text == nullptr) return false;
  if (text[0] == 'x' || text[0] == 'X') { *out = AXIS_X; return text[1] == 0; }
  if (text[0] == 'y' || text[0] == 'Y') { *out = AXIS_Y; return text[1] == 0; }
  return false;
}

MoveResult move_steps(Axis axis, long steps, float max_steps_s, bool ramp, bool stop_on_limit) {
  MoveResult r = {0, false, false, 0};
  if (steps == 0) return r;
  const int8_t dir = steps > 0 ? 1 : -1;
  const long n = labs(steps);

  digitalWrite(DIR_PIN[axis], dir > 0 ? DIR_PLUS[axis] : !DIR_PLUS[axis]);
  if (!enabled) motors_enable(true);     /* PIC'te de her hareket sürücüleri açar */
  delayMicroseconds(10);                 /* A4988: DIR, STEP'ten en az 200 ns önce */

  const float a = ACCEL_MM_S2 * STEPS_PER_MM;           /* adım/s² */
  const float v_max = max_steps_s;
  const float v0 = ramp ? min(START_MM_S * STEPS_PER_MM, v_max) : v_max;
  long ramp_steps = ramp ? (long)((v_max * v_max - v0 * v0) / (2 * a)) : 0;
  if (ramp_steps > n / 2) ramp_steps = n / 2;           /* kısa hareket: üçgen profil */

  float v = v0;
  uint8_t lim_count = 0;
  const unsigned long t0 = millis();
  unsigned long next = micros();

  for (long i = 0; i < n; i++) {
    if (stop_on_limit && dir < 0) {
      lim_count = limit_pressed(axis) ? lim_count + 1 : 0;
      if (lim_count >= LIMIT_FILTER_READS) { r.hit_limit = true; break; }
    }
    if ((i & 63) == 0 && abort_requested()) { r.aborted = true; break; }

    while ((long)(micros() - next) < 0) { }               /* adım zamanını bekle */
    digitalWrite(STEP_PIN[axis], HIGH);
    delayMicroseconds(2);                                 /* A4988 en az 1 us ister */
    digitalWrite(STEP_PIN[axis], LOW);
    pos[axis] += dir;
    r.steps_done++;

    /* Sonraki adımın hızı: v² = v0² + 2·a·s (sabit ivme) */
    if (i < ramp_steps) {
      v = sqrt(v * v + 2 * a);
      if (v > v_max) v = v_max;
    } else if (i >= n - ramp_steps - 1) {
      float v2 = v * v - 2 * a;
      v = v2 > v0 * v0 ? sqrt(v2) : v0;
    }
    next += (unsigned long)(1000000.0f / v);
  }
  r.ms = millis() - t0;
  return r;
}

MoveResult move_mm(Axis axis, float mm, float mm_s, bool stop_on_limit) {
  if (mm_s > MAX_MM_S) mm_s = MAX_MM_S;
  return move_steps(axis, lround(mm * STEPS_PER_MM), mm_s * STEPS_PER_MM, true, stop_on_limit);
}
