/*
 * host_main.cpp - arduino_plotter'ı bilgisayarda çalıştırır (donanımsız test).
 *
 * stdin'deki baytları seri port girişi gibi verir, firmware'in seri çıkışını
 * stdout'a yazar. Timer2 kesmesi ayrı bir thread'de sürekli çağrılır.
 * Taşıyıcının "fiziksel" yeri adım darbelerinden izlenir; limit anahtarı,
 * PIC sanal cihazındaki (software/desktop/xyplotter/mock_device.py) gibi
 * sıfırın 1 mm gerisindedir ve taşıyıcı açılışta (120, 150) mm'dedir.
 *
 * Derleme ve karşılaştırma: compare.py (README.md, "Donanımsız test").
 */
#include <atomic>
#include <iostream>
#include <iterator>
#include <mutex>
#include <string>
#include <thread>

#include "Arduino.h"
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#include "board.h"

volatile uint8_t sim_out[NPINS];
volatile uint8_t sim_in[NPINS];
uint8_t sim_mode[NPINS];
int sim_servo_us = 0;
SimSerial Serial;
static std::mutex irq_lock;
void noInterrupts() { irq_lock.lock(); }
void interrupts() { irq_lock.unlock(); }

static std::string rx;
static size_t rx_pos = 0;
static std::string tx;

/* "Fiziksel" konum (adım). Anahtar -1 mm'de (HOME_PULL_MM). */
static long phys[2] = {120L * 80, 150L * 80};
static const long SWITCH_AT = -HOME_PULL_MM * 80L;
static const uint8_t STEP[2] = {PIN_X_STEP, PIN_Y_STEP};
static const uint8_t DIRP[2] = {PIN_X_DIR, PIN_Y_DIR};
static const uint8_t LIM[2] = {PIN_X_LIM, PIN_Y_LIM};
static const uint8_t PLUS[2] = {X_DIR_PLUS_LEVEL, Y_DIR_PLUS_LEVEL};

static void update_limits() {
  for (int a = 0; a < 2; a++) {
    const bool pressed = phys[a] <= SWITCH_AT;
    sim_in[LIM[a]] = pressed ? LIMIT_PRESSED_LEVEL : !LIMIT_PRESSED_LEVEL;
  }
}

void pinMode(uint8_t pin, uint8_t mode) { sim_mode[pin] = mode; }
void digitalWrite(uint8_t pin, uint8_t val) { sim_out[pin] = val; }
int digitalRead(uint8_t pin) { return sim_mode[pin] == OUTPUT ? sim_out[pin] : sim_in[pin]; }
void delay(unsigned long) {}

/* Firmware STEP pinini kaldırıp 2 us bekler: bekleme anında yüksek olan
   STEP pinleri bir adım demektir. */
void delayMicroseconds(unsigned int) {
  for (int a = 0; a < 2; a++) {
    if (sim_out[STEP[a]]) phys[a] += (sim_out[DIRP[a]] == PLUS[a]) ? 1 : -1;
  }
  update_limits();
}

int SimSerial::available() { return rx_pos < rx.size() ? 1 : 0; }
int SimSerial::read() { return rx_pos < rx.size() ? (uint8_t)rx[rx_pos++] : -1; }
void SimSerial::print(const char* s) { tx += s; }
void SimSerial::print(char c) { tx += c; }
void SimSerial::print(long v) { tx += std::to_string(v); }
void SimSerial::print(unsigned long v) { tx += std::to_string(v); }

void setup();
void loop();
void TIMER2_COMPA_vect();

int main() {
#ifdef _WIN32
  /* \r\n çevirisi olmasın: baytlar firmware'in gönderdiği gibi kalsın */
  _setmode(_fileno(stdin), _O_BINARY);
  _setmode(_fileno(stdout), _O_BINARY);
#endif
  rx.assign(std::istreambuf_iterator<char>(std::cin), std::istreambuf_iterator<char>());
  for (int i = 0; i < NPINS; i++) sim_in[i] = HIGH;     /* pull-up: basılmamış */
  update_limits();

  setup();                    /* AVR'de de Timer2 kesmesi setup içinde, en son açılır */
  std::atomic<bool> run{true};
  std::thread isr([&] { while (run) {
    std::lock_guard<std::mutex> g(irq_lock);
    TIMER2_COMPA_vect();
  } });
  /* Girdi bitene kadar, sonra demo gibi kendi kendine çalışan işler bitsin
     diye bir süre daha döngü. */
  for (long idle = 0; idle < 200000; idle++) {
    loop();
    if (Serial.available()) idle = 0;
  }
  run = false;
  isr.join();
  std::fwrite(tx.data(), 1, tx.size(), stdout);
  /* STEP darbelerinden sayılan gerçek yer: compare.py sanal cihazınkiyle karşılaştırır */
  std::fprintf(stderr, "PHYS %ld %ld\n", phys[0], phys[1]);
  return 0;
}
