/*
 * gcode.cpp - G-code satırı: topla, çöz, çalıştır (PIC firmware B12 gcode.c karşılığı).
 *
 * Protokol (ayrıntı: docs/protocol.md) PIC ile birebir aynı:
 *   - yazılabilir her karakter geri yansıtılır; '\r' gelince "\r\n" basılır,
 *     '\n' gelince basılmaz; boş satıra cevap yok
 *   - en fazla 31 karakter; fazlası yansıtılmaz, satır ERR 6 alır
 *   - sayılar "mm x 100" tam sayı olarak okunur (2 ondalık, fazlası kesilir)
 *   - sonuç: "ok" ya da "ERR n" (1 komut, 2 sayı, 3 parametre, 4 sınır,
 *     5 sıfırlama, 6 uzun satır); G0-G3 önce "T=<ms> ms", M114 ve M119 bilgi satırı
 * Komutlar: G0 G1 G2 G3 G28 G92 M3 M5 M17 M18 M114 M119 M280 M800
 */
#include <Arduino.h>

#include "gcode.h"
#include "mathx.h"
#include "motion.h"
#include "pen.h"
#include "plotter.h"
#include "ui.h"

uint8_t gcode_err = E_OK;

static char line[LINE_MAX];
static uint8_t line_len = 0;
static bool line_ovf = false;               /* B12: satır tampona sığmadı -> ERR 6 */
static uint8_t pi = 0;                      /* ayrıştırma konumu */
static bool parse_ok = false;
static uint16_t feed = F_DEFAULT;           /* G1/G2/G3 hızı, F ile değişir */

/* Çözülmüş satır */
static char g_cmd;
static uint16_t g_code;
static int32_t g_tx, g_ty, g_ci, g_cj, g_s;
static bool g_hasx, g_hasy;

static char upper(char c) { return (c >= 'a' && c <= 'z') ? c - 32 : c; }

/* line[pi]'den bir sayı okur, 100 ile çarpılmış halini döndürür.
   "12.5" -> 1250, "-3" -> -300, "0.25" -> 25. Başarıda parse_ok = true. */
static int32_t parse_num() {
  bool neg = false;
  int32_t v = 0;
  uint8_t nd = 0;
  parse_ok = false;
  if (line[pi] == '-') { neg = true; pi++; }
  else if (line[pi] == '+') { pi++; }
  while (line[pi] >= '0' && line[pi] <= '9') {
    if (v > 100000) return 0;               /* çok büyük sayı */
    v = v * 10 + (line[pi] - '0');
    pi++;
    nd++;
  }
  v *= 100;
  if (line[pi] == '.') {
    pi++;
    if (line[pi] >= '0' && line[pi] <= '9') {
      v += (line[pi] - '0') * 10;
      pi++;
      nd++;
      if (line[pi] >= '0' && line[pi] <= '9') {
        v += line[pi] - '0';
        pi++;
      }
      while (line[pi] >= '0' && line[pi] <= '9') pi++;   /* fazlasını at (yuvarlama yok) */
    }
  }
  if (nd == 0) return 0;
  parse_ok = true;
  return neg ? -v : v;
}

/* mm x 100 -> adım: adım = mm x 80 = (mm x 100) x 4 / 5 (sıfıra doğru keser) */
static int32_t mm100_to_steps(int32_t v) { return v * 4 / 5; }

/* adım -> "12.34" (PIC'teki 16 bit hesapla aynı sonuç) */
static void print_mm(int32_t steps) {
  if (steps < 0) {
    Serial.print('-');
    steps = -steps;
  }
  if (steps > 52000) steps = 52000;
  const uint16_t a = steps;
  const uint16_t v = a + a / 4;             /* mm x 100 */
  Serial.print(v / 100);
  Serial.print('.');
  const uint8_t frac = v % 100;
  if (frac < 10) Serial.print('0');
  Serial.print(frac);
}

static uint8_t parse_line() {
  if (line_ovf) {
    line_ovf = false;
    return E_UZUN;
  }
  pi = 0;
  while (line[pi] == ' ') pi++;
  g_cmd = upper(line[pi++]);
  if (g_cmd != 'G' && g_cmd != 'M') return E_KOMUT;
  int32_t v = parse_num();
  if (!parse_ok) return E_SAYI;
  v /= 100;
  if (v < 0 || v > 999) return E_KOMUT;
  g_code = v;

  g_tx = pos_x_get();
  g_ty = pos_y_get();
  g_ci = g_cj = 0;
  g_s = -1;
  g_hasx = g_hasy = false;

  while (true) {                            /* parametreler: X Y I J F S */
    while (line[pi] == ' ') pi++;
    if (line[pi] == 0) break;
    const char p = upper(line[pi++]);
    v = parse_num();
    if (!parse_ok) return E_SAYI;
    if (p == 'X' || p == 'Y' || p == 'I' || p == 'J') {
      v = mm100_to_steps(v);
      if (p == 'X') { g_tx = v; g_hasx = true; }
      else if (p == 'Y') { g_ty = v; g_hasy = true; }
      else if (p == 'I') g_ci = v;
      else g_cj = v;
    } else if (p == 'S') {
      g_s = v / 100;                        /* M280 açısı (derece) */
    } else if (p == 'F') {
      v /= 100;
      if (v < F_MIN) v = F_MIN;
      if (v > F_MAX) v = F_MAX;
      feed = v;                             /* satır hata verse de kalır (PIC gibi) */
    } else {
      return E_PARAM;
    }
  }
  /* 0 <= v <= 2 x HALF  <=>  |v - HALF| <= HALF */
  if (out_of(g_tx - X_HALF, X_HALF) || out_of(g_ty - Y_HALF, Y_HALF)) return E_SINIR;
  return E_OK;
}

static uint8_t exec_g() {
  uint16_t tms;
  if (g_code == 0) {
    tms = move_to(g_tx, g_ty, F_MAX, RAMP_UP | RAMP_DN);     /* boş gezinme: en yüksek hız */
  } else if (g_code == 1) {
    tms = move_to(g_tx, g_ty, feed, RAMP_UP | RAMP_DN);
  } else if (g_code == 2 || g_code == 3) {
    const uint8_t ae = arc_to(g_tx, g_ty, g_ci, g_cj, g_code == 3, feed);
    if (ae == 1) return E_PARAM;
    if (ae == 2) return E_SINIR;
    tms = arc_ms > 65535 ? 65535 : arc_ms;
  } else if (g_code == 28) {
    pen_set(false);                         /* sıfırlarken kalem kağıdı çizmesin */
    if (!home_axis(0)) return E_HOME;
    if (!home_axis(1)) return E_HOME;
    return E_OK;
  } else if (g_code == 92) {
    if (!g_hasx && !g_hasy) { g_tx = 0; g_ty = 0; }
    pos_set(g_tx, g_ty);
    return E_OK;
  } else {
    return E_KOMUT;
  }
  Serial.print(F("T="));
  Serial.print(tms);
  Serial.print(F(" ms\r\n"));
  return E_OK;
}

static uint8_t exec_m() {
  if (g_code == 3) {
    pen_set(true);
  } else if (g_code == 5) {
    pen_set(false);
  } else if (g_code == 17) {
    motors_enable(true);
  } else if (g_code == 18) {
    motors_enable(false);
  } else if (g_code == 114) {
    Serial.print(F("X:"));
    print_mm(pos_x_get());
    Serial.print(F(" Y:"));
    print_mm(pos_y_get());
    Serial.print(F("\r\n"));
  } else if (g_code == 119) {
    Serial.print(F("X_MIN:"));
    Serial.print(limit_pressed(0) ? 1 : 0);
    Serial.print(F(" Y_MIN:"));
    Serial.print(limit_pressed(1) ? 1 : 0);
    Serial.print(F(" BTN1:"));
    Serial.print(btn_pressed(BTN_HOME) ? 1 : 0);
    Serial.print(F(" BTN2:"));
    Serial.print(btn_pressed(BTN_PEN) ? 1 : 0);
    Serial.print(F("\r\n"));
  } else if (g_code == 280) {
    if (g_s < 0 || g_s > 180) return E_PARAM;
    servo_set_deg((uint8_t)g_s);
  } else if (g_code == 800) {
    demo_start();
  } else {
    return E_KOMUT;
  }
  return E_OK;
}

void gcode_execute() {
  line[line_len] = 0;
  gcode_err = parse_line();
  if (gcode_err == E_OK) gcode_err = (g_cmd == 'G') ? exec_g() : exec_m();
  ui_set_error(gcode_err != E_OK);
  if (gcode_err == E_OK) {
    Serial.print(F("ok\r\n"));
  } else {
    Serial.print(F("ERR "));
    Serial.print(gcode_err);
    Serial.print(F("\r\n"));
  }
  line_len = 0;
}

bool gcode_input(char c) {
  if (c == '\r' || c == '\n') {
    if (c == '\r') Serial.print(F("\r\n"));
    return line_len != 0;                   /* boş satır: bir şey yapma */
  } else if (c == 0x08 || c == 0x7F) {      /* geri silme */
    if (line_len > 0) {
      line_len--;
      Serial.print(F("\b \b"));
    }
  } else if (c >= 0x20 && c <= 0x7E) {
    if (line_len < LINE_MAX - 1) {
      line[line_len++] = c;
      Serial.print(c);                      /* echo */
    } else {
      line_ovf = true;                      /* sığmayan karakter: yansıtılmaz, ERR 6 */
    }
  }
  return false;
}

bool gcode_load_line(const char* text) {
  if (line_len != 0) return false;
  strncpy(line, text, LINE_MAX - 1);
  line[LINE_MAX - 1] = 0;
  line_len = strlen(line);
  Serial.print(line);                       /* terminalde görünsün */
  Serial.print(F("\r\n"));
  return true;
}

bool gcode_load_preset(uint8_t id) {
  if (id == CMD_HOME) return gcode_load_line("G28");
  if (id == CMD_PEN) return gcode_load_line(pen_down ? "M5" : "M3");
  if (id == CMD_DEMO) return gcode_load_line("M800");
  return false;
}

/* ------------------------------------------------------------------ */
/* Demo çizimi (PIC'te EEPROM'da; burada program belleğinde).
   Kare (5,5)-(25,25), üçgen taban (30,5)-(50,5), daire merkez (65,15) r 10.
   Koordinatlar mutlak: önce G28 ya da G92 ile sıfırı belirle. */
static const char demo_text[] PROGMEM =
    "G0 X5 Y5\nM3\nG1 X25 Y5 F900\nG1 X25 Y25\nG1 X5 Y25\nG1 X5 Y5\nM5\n"
    "G0 X30 Y5\nM3\nG1 X50 Y5\nG1 X40 Y22.32\nG1 X30 Y5\nM5\n"
    "G0 X55 Y15\nM3\nG2 I10 J0\nM5\nG0 X0 Y0\n";
static bool demo_active = false;
static uint16_t demo_pos = 0;

void demo_start() {
  if (demo_active) return;
  demo_active = true;
  demo_pos = 0;
  Serial.print(F("DEMO\r\n"));
}

void demo_stop() {
  if (!demo_active) return;
  demo_active = false;
  Serial.print(F("DEMO hata\r\n"));
}

bool demo_load_next() {
  if (!demo_active || line_len != 0) return false;
  if (pgm_read_byte(&demo_text[demo_pos]) == 0) {
    demo_active = false;
    Serial.print(F("DEMO son\r\n"));
    return false;
  }
  char buf[LINE_MAX];
  uint8_t k = 0;
  while (true) {
    const char ch = pgm_read_byte(&demo_text[demo_pos++]);
    if (ch == '\n' || ch == 0) break;
    if (k < LINE_MAX - 1) buf[k++] = ch;
  }
  buf[k] = 0;
  return gcode_load_line(buf);
}
