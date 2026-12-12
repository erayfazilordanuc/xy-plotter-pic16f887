/*
 * mathx.h - PIC firmware'indeki tam sayı yardımcıları (mathx.c) aynı sonuçla.
 *
 * PIC'te bunlar ROM kazanmak için fonksiyondu; burada sıradan C ifadeleri.
 * Bölmeler C'deki gibi sıfıra doğru keser: yay ve süre hesapları PIC ile
 * bit bit aynı çıksın diye kayan nokta kullanılmıyor.
 */
#pragma once
#include <stdint.h>

/* x1*y1 + x2*y2, 32 bit */
static inline int32_t mac2(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
  return (int32_t)x1 * y1 + (int32_t)x2 * y2;
}

/* (x1*y1 + x2*y2) / 16384: Q14 çarpım */
static inline int16_t mq14(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
  return (int16_t)(mac2(x1, y1, x2, y2) / 16384);
}

/* v, -lim..+lim aralığının dışında mı */
static inline bool out_of(int32_t v, int32_t lim) { return v > lim || v < -lim; }

/* Tam sayı karekök (bit bit yöntem, motion.c ile aynı) */
static inline uint32_t isqrt32(uint32_t n) {
  uint32_t r = 0, b = 0x40000000UL;
  while (b > n) b >>= 2;
  while (b != 0) {
    if (n >= r + b) {
      n -= r + b;
      r = (r >> 1) + b;
    } else {
      r >>= 1;
    }
    b >>= 2;
  }
  return r;
}
