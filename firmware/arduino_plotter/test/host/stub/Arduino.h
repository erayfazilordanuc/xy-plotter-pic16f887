/*
 * Arduino.h (bilgisayar taklidi) - arduino_plotter'ı PC'de derlemek için.
 *
 * Yalnızca firmware'in kullandığı kadarı var. Pinler sahte dizilerde tutulur;
 * host_main.cpp adım darbelerini sayıp "fiziksel" taşıyıcı konumunu ve limit
 * anahtarlarını canlandırır. Zamanlama gerçek değil: Timer2 kesmesi ayrı bir
 * thread'de art arda çağrılır; firmware süreleri tik sayarak ölçtüğü için
 * "T=" değerleri yine de anlamlıdır.
 *
 * Fark: PC'de int 32 bit, AVR'de 16 bit. Bu yüzden bu test taşma hatalarını
 * yakalamaz; protokol ve algoritma davranışını sınar.
 */
#pragma once
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define A0 14
#define A1 15
#define F(s) (s)
#define PROGMEM
#define pgm_read_byte(p) (*(const uint8_t*)(p))
#define _BV(b) (1u << (b))
#define ISR(v) void v()

constexpr int NPINS = 20;
extern volatile uint8_t sim_out[NPINS];     /* çıkış pinleri */
extern volatile uint8_t sim_in[NPINS];      /* giriş pinleri (1 = HIGH) */
extern uint8_t sim_mode[NPINS];

inline uint8_t TCCR2A, TCCR2B, OCR2A, TCNT2, TIMSK2;
#define WGM21 1
#define CS21 1
#define OCIE2A 1

void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t val);
int digitalRead(uint8_t pin);
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
/* Kesme kapatma: ISR thread'i her tikte aynı kilidi alır, böylece
   noInterrupts()..interrupts() arası AVR'deki gibi bölünmez olur. */
void noInterrupts();
void interrupts();

/* Port yazmacı taklidi: her pin kendi "portu", maskesi 1 */
inline uint8_t digitalPinToPort(uint8_t pin) { return pin; }
inline uint8_t digitalPinToBitMask(uint8_t) { return 1; }
inline volatile uint8_t* portOutputRegister(uint8_t port) { return &sim_out[port]; }
inline volatile uint8_t* portInputRegister(uint8_t port) { return &sim_in[port]; }

class SimSerial {
 public:
  void begin(unsigned long) {}
  int available();
  int read();
  void print(const char* s);
  void print(char c);
  void print(int v) { print((long)v); }
  void print(unsigned int v) { print((unsigned long)v); }
  void print(long v);
  void print(unsigned long v);
};
extern SimSerial Serial;
