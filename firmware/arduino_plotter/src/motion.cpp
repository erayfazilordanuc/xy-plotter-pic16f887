/*
 * motion.cpp - eksen hareketi (PIC firmware B12 motion.c'nin satır satır karşılığı).
 *
 *   Bresenham: uzun eksen her adımda, kısa eksen biriktirici dolunca adım atar.
 *   Hız: her 100 us'de faz += cur_inc; faz taşınca bir adım (faz biriktirici).
 *   İvme: cur_inc her 1 ms'de ACC_DINC kadar hedefe yaklaşır; sona yaklaşınca
 *         (kalan adım <= hızlanırken atılan adım) aynı hızla azalır.
 *   Kural: ana döngü hareket değişkenlerine yalnızca busy = 0 iken yazar,
 *          kesme onları yalnızca busy = 1 iken kullanır.
 *
 * Zamanlama PIC ile aynı olduğu için "T=... ms" değerleri de aynı çıkar.
 * Fark: PIC'te iki STEP biti aynı porttaydı (PORTD) ve tek yazmayla birlikte
 * kalkıyordu. Burada pinler board.h'den geldiği için her eksen kendi port
 * yazmacına ayrı yazılır (aralarında ~0,2 us; A4988 için önemsiz).
 */
#include <Arduino.h>

#include "mathx.h"
#include "motion.h"
#include "plotter.h"

volatile uint8_t motion_busy = 0;
uint32_t arc_ms = 0;

/* --- ISR ile paylaşılan hareket durumu (PIC'teki adlarla) --- */
static volatile uint8_t major_axis = 0;     /* uzun eksen: 0 = X, 1 = Y */
static volatile uint8_t minor_on = 0;       /* kısa eksen var mı (jog'da yok) */
static volatile uint16_t minor_n = 0;
static volatile uint16_t diff_n = 0;        /* major_n - minor_n */
static volatile uint16_t acc = 0;           /* Bresenham biriktiricisi */
static volatile uint16_t steps_left = 0;
static volatile uint16_t phase = 0;         /* hız için faz biriktirici */
static volatile uint16_t inc = 0;           /* hedef faz artışı (tam hız) */
static volatile uint16_t cur_inc = 0;       /* şu anki faz artışı (rampa) */
static volatile uint16_t min_inc = 0;       /* rampanın başlangıç/bitiş artışı */
static volatile uint16_t acc_steps = 0;     /* hızlanırken atılan adım */
static volatile uint8_t dec_on = 0;
static volatile uint8_t decel = 0;
static volatile uint16_t move_ms = 0;
static volatile int8_t stop_axis = -1;      /* >= 0: o eksenin anahtarı basılınca dur (G28) */

static int32_t pos_x = 0, pos_y = 0;        /* konum, adım, mutlak */

/* Hızlı pin erişimi: kesmede digitalWrite (~4 us) yerine port yazmacı */
static volatile uint8_t* step_reg[2];
static uint8_t step_bit[2];
static volatile uint8_t* lim_reg[2];
static uint8_t lim_bit[2];

static const uint8_t STEP_PIN[2] = {PIN_X_STEP, PIN_Y_STEP};
static const uint8_t DIR_PIN[2] = {PIN_X_DIR, PIN_Y_DIR};
static const uint8_t LIM_PIN[2] = {PIN_X_LIM, PIN_Y_LIM};
static const uint8_t DIR_PLUS[2] = {X_DIR_PLUS_LEVEL, Y_DIR_PLUS_LEVEL};

void motion_init() {
  digitalWrite(PIN_EN, HIGH);               /* önce değer: sürücüler kapalı başlasın */
  pinMode(PIN_EN, OUTPUT);
  for (uint8_t i = 0; i < 2; i++) {
    pinMode(STEP_PIN[i], OUTPUT);
    pinMode(DIR_PIN[i], OUTPUT);
    pinMode(LIM_PIN[i], INPUT_PULLUP);
    step_reg[i] = portOutputRegister(digitalPinToPort(STEP_PIN[i]));
    step_bit[i] = digitalPinToBitMask(STEP_PIN[i]);
    lim_reg[i] = portInputRegister(digitalPinToPort(LIM_PIN[i]));
    lim_bit[i] = digitalPinToBitMask(LIM_PIN[i]);
  }
}

bool limit_pressed(uint8_t axis) {
  const uint8_t level = (*lim_reg[axis] & lim_bit[axis]) ? HIGH : LOW;
  return level == LIMIT_PRESSED_LEVEL;
}

static inline void set_dir(uint8_t axis, bool plus) {
  digitalWrite(DIR_PIN[axis], plus ? DIR_PLUS[axis] : !DIR_PLUS[axis]);
}

/* Her 100 us'de Timer2 kesmesinden */
void motion_tick_100us() {
  if (motion_busy && stop_axis >= 0 && limit_pressed(stop_axis)) {
    motion_busy = 0;                        /* sıfırlamada anahtar basıldı: hemen dur */
  }
  if (!motion_busy) return;

  const uint16_t old = phase;
  phase += cur_inc;
  if (phase >= old) return;                 /* faz taşmadı: bu tikte adım yok */

  const uint8_t ma = major_axis;
  bool minor_step = false;
  if (acc >= diff_n) {                      /* acc + minor_n >= major_n (taşmayan hali) */
    acc -= diff_n;
    minor_step = minor_on;
  } else {
    acc += minor_n;
  }
  *step_reg[ma] |= step_bit[ma];
  if (minor_step) *step_reg[1 - ma] |= step_bit[1 - ma];
  delayMicroseconds(2);                     /* A4988 en az 1 us yüksek ister */
  *step_reg[ma] &= ~step_bit[ma];
  if (minor_step) *step_reg[1 - ma] &= ~step_bit[1 - ma];

  if (--steps_left == 0) {
    motion_busy = 0;
    return;
  }
  if (!decel) {
    if (cur_inc < inc) acc_steps++;                       /* hızlanma süren adımlar */
    if (dec_on && steps_left <= acc_steps) decel = 1;     /* yavaşlama zamanı */
  }
}

/* Her 1 ms'de Timer2 kesmesinden */
void motion_tick_1ms() {
  if (!motion_busy) return;
  move_ms++;
  if (decel) {                                            /* yavaşla, min_inc'in altına inme */
    if (cur_inc >= min_inc + ACC_DINC) cur_inc -= ACC_DINC;
    else cur_inc = min_inc;
  } else if (cur_inc < inc) {                             /* hızlan, inc'i aşma */
    cur_inc += ACC_DINC;
    if (cur_inc > inc) cur_inc = inc;
  }
}

void motors_enable(bool on) { digitalWrite(PIN_EN, on ? LOW : HIGH); }

int32_t pos_x_get() { return pos_x; }
int32_t pos_y_get() { return pos_y; }
void pos_set(int32_t x, int32_t y) { pos_x = x; pos_y = y; }

/* f mm/dk hızla tek eksen hareketi için faz artışı */
static uint16_t speed_inc(uint16_t f) {
  uint32_t k = (uint32_t)f * 4 / 3;                 /* adım/s = mm/dk x 80 / 60 */
  k = k * 65536UL / 10000;                          /* faz artışı = adım/s x 65536 / 10000 */
  if (k < 1) k = 1;
  if (k > 32768) k = 32768;
  return (uint16_t)k;
}

/* Hazırlanmış hareketi başlat ve bitene kadar bekle (jog ve move_to ortak).
   flags: RAMP_UP -> START_INC'ten başla; yoksa önceki hızdan devam et
          RAMP_DN -> sona doğru yavaşla */
static void run_motion(uint8_t flags) {
  min_inc = inc < START_INC ? inc : START_INC;
  if ((flags & RAMP_UP) || cur_inc < min_inc) cur_inc = min_inc;
  if (cur_inc > inc) cur_inc = inc;
  decel = 0;
  dec_on = (flags & RAMP_DN) ? 1 : 0;
  acc_steps = 0;
  if (dec_on && !(flags & RAMP_UP)) {
    /* Hızlı başlıyoruz (yayın son parçası): yavaşlama mesafesini hesapla.
       n ms sürer; ortalama artış (cur + min) / 2; 1 ms = 10 tik
       adım = n x (cur + min) / 2 x 10 / 65536 */
    const int32_t n = (cur_inc - min_inc) / ACC_DINC;
    int32_t t = (int32_t)cur_inc + min_inc;
    t = n * t;
    t = t * 5;
    acc_steps = (uint16_t)(t / 65536);
  }
  phase = 0;
  move_ms = 0;
  motors_enable(true);
  motion_busy = 1;                                  /* en son: ISR artık başlayabilir */
  while (motion_busy) { }                           /* hareket bitene kadar bekle */
}

/* Tek eksende n adım git. stop >= 0 ise o eksenin anahtarı basılınca erken durur.
   Gerçekten atılan adım sayısını döndürür ve konumu günceller. */
static uint16_t jog(uint8_t axis, bool plus, uint16_t n, uint16_t f, int8_t stop) {
  if (n == 0) return 0;
  set_dir(axis, plus);
  major_axis = axis;
  minor_on = 0;                                     /* tek eksen: kısa eksen yok */
  minor_n = 0;
  diff_n = n;
  acc = 0;
  steps_left = n;
  inc = speed_inc(f);
  stop_axis = stop;

  run_motion(RAMP_UP | RAMP_DN);
  stop_axis = -1;

  const uint16_t done = n - steps_left;
  const int32_t dpos = plus ? (int32_t)done : -(int32_t)done;
  if (axis == 0) pos_x += dpos; else pos_y += dpos;
  return done;
}

bool home_axis(uint8_t axis) {
  /* 1) Anahtar zaten basılıysa önce ondan uzaklaş */
  if (limit_pressed(axis)) {
    jog(axis, true, MM(HOME_FREE_MM), HOME_FAST, -1);
    if (limit_pressed(axis)) return false;          /* hâlâ basılı: kablo/anahtar sorunu */
  }
  /* 2) Hızlı ara: anahtara doğru (- yön) git, basılınca dur */
  if (jog(axis, false, MM(HOME_MAX_MM), HOME_FAST, axis) == MM(HOME_MAX_MM)) return false;
  /* 3) Biraz geri çekil */
  jog(axis, true, MM(HOME_BACK_MM), HOME_FAST, -1);
  /* 4) Yavaş yaklaş: anahtar tam bu noktada basılır */
  if (jog(axis, false, MM(HOME_BACK_MM * 2), HOME_SLOW, axis) == MM(HOME_BACK_MM * 2)) return false;
  /* 5) Anahtardan 1 mm uzaklaş, burası bu eksenin sıfırı */
  jog(axis, true, MM(HOME_PULL_MM), HOME_FAST, -1);
  if (axis == 0) pos_x = 0; else pos_y = 0;
  return true;
}

uint16_t move_to(int32_t tx, int32_t ty, uint16_t f, uint8_t flags) {
  const int32_t dx = tx - pos_x;
  const int32_t dy = ty - pos_y;
  if (dx == 0 && dy == 0) return 0;

  set_dir(0, dx >= 0);
  set_dir(1, dy >= 0);
  const uint16_t ax = dx < 0 ? -dx : dx;
  const uint16_t ay = dy < 0 ? -dy : dy;
  uint16_t major_n, mn;
  if (ax >= ay) { major_axis = 0; major_n = ax; mn = ay; }
  else          { major_axis = 1; major_n = ay; mn = ax; }
  minor_on = 1;
  minor_n = mn;

  /* Çizginin boyu (adım): len = karekök(ax² + ay²); 32 bite sığsın diye küçült */
  uint32_t a = ax, b = ay;
  uint8_t sh = 0;
  while (a > 32767 || b > 32767) { a >>= 1; b >>= 1; sh++; }
  uint32_t len = isqrt32(a * a + b * b) << sh;
  if (len < major_n) len = major_n;

  /* Kalem çizgi boyunca f ile gitsin -> uzun eksen f x major_n / len ile */
  a = (uint32_t)f * 4 / 3;                          /* adım/s */
  a = a * 65536UL / 10000;                          /* tek eksen faz artışı */
  a = a * major_n / len;                            /* uzun eksenin faz artışı */
  if (a < 1) a = 1;
  if (a > 32768) a = 32768;                         /* en fazla iki tikte bir adım */

  diff_n = major_n - mn;
  acc = major_n / 2;                                /* yarım adımdan başla */
  steps_left = major_n;
  inc = (uint16_t)a;

  run_motion(flags);
  pos_x = tx;
  pos_y = ty;
  return move_ms;
}

/* ------------------------------------------------------------------ */
/* Yay (G2 / G3): kısa düz parçalar, Q14 tam sayı dönüşü (PIC'teki tablo yöntemi) */
static const int16_t Q14 = 16384;
static const int32_t ARC_IJ_MAX = 20000;            /* I, J en fazla 250 mm */
static const uint8_t ARC_TAB_LEN = 11;
static const int16_t arc_tab_n[ARC_TAB_LEN] = {12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384};
static const int16_t arc_tab_c[ARC_TAB_LEN] = {14189, 15137, 15826, 16069, 16244, 16305,
                                               16349, 16364, 16375, 16379, 16382};
static const int16_t arc_tab_s[ARC_TAB_LEN] = {8192, 6270, 4240, 3196, 2139, 1606,
                                               1072, 804, 536, 402, 268};

static int16_t arc_cx, arc_cy, arc_r0x, arc_r0y, arc_rex, arc_rey;
static int16_t arc_cs, arc_sn, arc_ck, arc_sk, arc_rx, arc_ry;
static uint16_t arc_n;

static uint8_t arc_prepare(int32_t tx, int32_t ty, int32_t ci, int32_t cj, bool ccw) {
  if (ci == 0 && cj == 0) return 1;
  if (out_of(ci, ARC_IJ_MAX) || out_of(cj, ARC_IJ_MAX)) return 1;
  arc_r0x = -ci;
  arc_r0y = -cj;
  const int16_t rad = isqrt32(mac2(arc_r0x, arc_r0x, arc_r0y, arc_r0y));

  /* Dairenin tamamı alanda mı: |merkez - HALF| <= HALF - yarıçap */
  const int32_t cx = pos_x + ci;
  const int32_t cy = pos_y + cj;
  if (out_of(cx - ARC_X_HALF, ARC_X_HALF - rad) || out_of(cy - ARC_Y_HALF, ARC_Y_HALF - rad))
    return 2;
  const int32_t ex = tx - cx;
  const int32_t ey = ty - cy;
  if (out_of(ex, 32767) || out_of(ey, 32767)) return 1;
  arc_cx = cx;
  arc_cy = cy;
  arc_rex = ex;
  arc_rey = ey;

  /* Tam dairede ~1 mm'lik parça: çevre / 80 adım = rad x 157 / 2000 */
  const int16_t ideal = mac2(rad, 157, 0, 0) / 2000;
  uint8_t i;
  for (i = ARC_TAB_LEN - 1; i > 0; i--) {
    if (arc_tab_n[i] <= ideal) break;
  }
  arc_n = arc_tab_n[i];
  arc_cs = arc_tab_c[i];
  arc_sn = arc_tab_s[i];
  if (!ccw) arc_sn = -arc_sn;                       /* G2: saat yönü = negatif açı */
  arc_ck = Q14;
  arc_sk = 0;
  return 0;
}

static void arc_rotate(uint16_t k) {
  const int16_t tmp = mq14(arc_ck, arc_cs, -arc_sk, arc_sn);
  arc_sk = mq14(arc_sk, arc_cs, arc_ck, arc_sn);
  arc_ck = tmp;
  if ((k & 15) == 0) {                              /* yuvarlama birikmesin: boyu 1,0 yap */
    const int16_t len = isqrt32(mac2(arc_ck, arc_ck, arc_sk, arc_sk));
    arc_ck = mac2(arc_ck, Q14, 0, 0) / len;
    arc_sk = mac2(arc_sk, Q14, 0, 0) / len;
  }
  arc_rx = mq14(arc_r0x, arc_ck, -arc_r0y, arc_sk);
  arc_ry = mq14(arc_r0x, arc_sk, arc_r0y, arc_ck);
}

uint8_t arc_to(int32_t tx, int32_t ty, int32_t ci, int32_t cj, bool ccw, uint16_t f) {
  arc_ms = 0;
  const uint8_t e = arc_prepare(tx, ty, ci, cj, ccw);
  if (e != 0) return e;

  int32_t cr_prev = mac2(arc_r0x, arc_rey, -arc_r0y, arc_rex);
  uint8_t fl = RAMP_UP;                             /* ilk parça hızlanır, aralar tam hızda */
  for (uint16_t k = 1; k <= arc_n + 4; k++) {
    arc_rotate(k);
    const int32_t cr_now = mac2(arc_rx, arc_rey, -arc_ry, arc_rex);
    if (mac2(arc_rx, arc_rex, arc_ry, arc_rey) > 0) {          /* bitiş önümüzde */
      if (ccw && cr_prev > 0 && cr_now <= 0) break;
      if (!ccw && cr_prev < 0 && cr_now >= 0) break;
    }
    arc_ms += move_to((int32_t)arc_cx + arc_rx, (int32_t)arc_cy + arc_ry, f, fl);
    fl = 0;
    cr_prev = cr_now;
  }
  arc_ms += move_to(tx, ty, f, fl | RAMP_DN);       /* son parça: tam bitişe, yavaşlayarak */
  return 0;
}
