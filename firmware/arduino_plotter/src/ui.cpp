/*
 * ui.cpp - butonlar ve LED (PIC ui.c'nin karşılığı, aynı süreler).
 *   Butonlar: okunan değer 20 ms boyunca hiç değişmeden kalırsa kabul edilir.
 *             Kısa basış bırakınca, uzun basış 1 s dolunca olay üretir.
 *             Hareket sırasında başlayan basışlar yok sayılır.
 *   LED: boşta 1 Hz, hareket sırasında 5 Hz, son komut hatalıysa sürekli yanık.
 * Butonlar takılı değilse dahili pull-up yüzünden hiç basılmamış okunur.
 */
#include <Arduino.h>

#include "motion.h"
#include "plotter.h"
#include "ui.h"

static const uint16_t DEBOUNCE_MS = 20;
static const uint16_t LONG_MS = 1000;
static const uint16_t LED_IDLE_MS = 500;
static const uint16_t LED_BUSY_MS = 100;
static const uint8_t BTN_PIN[2] = {PIN_BTN1, PIN_BTN2};

static uint8_t btn_stable[2] = {1, 1};      /* kabul edilmiş durum: 1 açık, 0 basılı */
static uint8_t btn_cnt[2] = {0, 0};
static uint16_t btn_hold[2] = {0, 0};
static uint8_t btn_used[2] = {0, 0};
static volatile uint8_t btn_evt[2] = {BTN_NONE, BTN_NONE};
static volatile bool led_err = false;
static uint16_t led_ms = 0;

void ui_init() {
  pinMode(PIN_BTN1, INPUT_PULLUP);
  pinMode(PIN_BTN2, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
}

bool btn_pressed(uint8_t which) { return digitalRead(BTN_PIN[which]) == LOW; }

static void btn_sample(uint8_t i, uint8_t raw) {
  if (raw != btn_stable[i]) {                 /* farklı değer: süzme sayacı */
    if (++btn_cnt[i] < DEBOUNCE_MS) return;
    btn_cnt[i] = 0;
    btn_stable[i] = raw;
    if (raw == 0) {                           /* basıldı */
      btn_hold[i] = 0;
      btn_used[i] = motion_busy;              /* hareket varken basıldıysa yok say */
    } else if (!btn_used[i]) {                /* bırakıldı, uzun olay olmadan */
      btn_evt[i] = BTN_SHORT;
    }
    return;
  }
  btn_cnt[i] = 0;
  if (raw == 0 && !btn_used[i]) {             /* basılı tutuluyor */
    if (++btn_hold[i] >= LONG_MS) {
      btn_used[i] = 1;
      btn_evt[i] = BTN_LONG;
    }
  }
}

void ui_tick_1ms() {
  btn_sample(BTN_HOME, digitalRead(PIN_BTN1) == HIGH ? 1 : 0);
  btn_sample(BTN_PEN, digitalRead(PIN_BTN2) == HIGH ? 1 : 0);
  if (led_err) {                              /* hata: sürekli yanık */
    digitalWrite(PIN_LED, HIGH);
    led_ms = 0;
    return;
  }
  const uint16_t half = motion_busy ? LED_BUSY_MS : LED_IDLE_MS;
  if (++led_ms >= half) {
    led_ms = 0;
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  }
}

uint8_t btn_take(uint8_t which) {
  noInterrupts();                             /* oku-sıfırla tek parça olsun */
  const uint8_t e = btn_evt[which];
  btn_evt[which] = BTN_NONE;
  interrupts();
  return e;
}

void ui_set_error(bool on) { led_err = on; }
