/*
 * main.cpp - XY Plotter, PIC firmware B12'nin Arduino Uno karşılığı.
 *
 * Neden var: masaüstü uygulaması PIC'in seri protokolünü (docs/protocol.md)
 * konuşuyor. PIC kartı hazır değilken ya da bir sorunun PIC'te mi mekanikte
 * mi olduğunu ayırmak için aynı protokolü konuşan bu firmware Uno'ya yüklenir;
 * uygulama farkı anlamaz. Kod PIC kaynağından (firmware_css) satır satır
 * taşındı: aynı tam sayı hesapları, aynı 100 us / 1 ms zamanlama.
 *
 * Zamanlama: Timer2 her 100 us'de kesme üretir (PIC'te de Timer2):
 *   her tik    -> motion_tick_100us (adım)
 *   10 tikte 1 -> motion_tick_1ms (ivme) + ui_tick_1ms (buton, LED)
 * Servo kütüphanesi Timer1'i, millis()/delay() Timer0'ı kullanır; çakışma yok.
 *
 * Pinler: firmware/arduino_common/include/board.h (test firmware'iyle ortak).
 */
#include <Arduino.h>

#include "gcode.h"
#include "motion.h"
#include "pen.h"
#include "plotter.h"
#include "ui.h"

static volatile uint8_t tick_div = 0;

ISR(TIMER2_COMPA_vect) {
  motion_tick_100us();
  if (++tick_div >= 10) {
    tick_div = 0;
    motion_tick_1ms();
    ui_tick_1ms();
  }
}

/* Timer2: CTC, 16 MHz / 8 = 2 MHz, 200 sayımda bir = 10 kHz (100 us) */
static void timebase_init() {
  noInterrupts();
  TCCR2A = _BV(WGM21);
  TCCR2B = _BV(CS21);
  OCR2A = 199;
  TCNT2 = 0;
  TIMSK2 = _BV(OCIE2A);
  interrupts();
}

void setup() {
  motion_init();
  ui_init();
  pen_init();
  Serial.begin(BAUD);
  timebase_init();
  Serial.print(F("XY Plotter " FIRMWARE_VERSION " hazir\r\n"));
}

/* Her turda en fazla bir satır çalışır. Satırı dolduran kaynaklar:
   seri port, butonlar, demo (PIC main.c ile aynı sıra). */
void loop() {
  bool ready = false;
  if (Serial.available()) {
    ready = gcode_input((char)Serial.read());
  } else {
    switch (btn_take(BTN_HOME)) {
      case BTN_SHORT: ready = gcode_load_preset(CMD_HOME); break;
      case BTN_LONG: ready = gcode_load_preset(CMD_DEMO); break;
      default: break;
    }
    if (!ready && btn_take(BTN_PEN) == BTN_SHORT) ready = gcode_load_preset(CMD_PEN);
    if (!ready) ready = demo_load_next();
  }
  if (ready) {
    gcode_execute();
    if (gcode_err != E_OK) demo_stop();
  }
}
