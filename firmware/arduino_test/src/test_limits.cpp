/*
 * test_limits.cpp - limit anahtarı testleri.
 *
 *   limits  anlık durum
 *   watch   canlı izleme: her değişimi ve sekme (bounce) sayısını gösterir.
 *           Motorlar çalışırken anahtar basılmadığı hâlde değişim görünüyorsa
 *           kablo parazit topluyor: harici 10k pull-up + 100 nF ekle ya da
 *           PIC'te config.h'deki LIMIT_FILTER'ı aç.
 *   home    PIC'teki G28 ile aynı adımlar. Kaç mm gidip anahtarı bulduğunu
 *           yazar: eksenin gerçek boyunu ölçmek için de kullanılır.
 */
#include "cli.h"
#include "config.h"
#include "motion.h"
#include "tests.h"

static void print_state() {
  for (uint8_t a = 0; a < 2; a++) {
    Serial.print(axis_name((Axis)a));
    Serial.print(F("_MIN:"));
    Serial.print(limit_pressed((Axis)a) ? 1 : 0);
    Serial.print(' ');
  }
  Serial.println(F("(1 = basili)"));
}

bool cmd_limits(uint8_t, char**) {
  print_state();
  return true;
}

bool cmd_watch(uint8_t argc, char** argv) {
  /* "watch move": izlerken X'i ileri geri sürerek motor parazitini de dene */
  bool with_motor = argc > 1 && !strcmp(argv[1], "move");
  Serial.println(F("Anahtarlara bas/birak. Durdurmak icin Enter."));
  bool last[2] = {limit_pressed(AXIS_X), limit_pressed(AXIS_Y)};
  unsigned long changes[2] = {0, 0};
  unsigned long last_change[2] = {0, 0};
  print_state();
  int8_t dir = 1;
  while (!abort_requested()) {
    if (with_motor) {
      /* 5 mm ileri geri; anahtar tarafına gitmiyoruz (+ yönde başla) */
      MoveResult r = move_steps(AXIS_X, dir * lround(5 * STEPS_PER_MM),
                                DEFAULT_MM_S * STEPS_PER_MM, true, false);
      dir = -dir;
      if (r.aborted) break;
    }
    for (uint8_t a = 0; a < 2; a++) {
      bool now = limit_pressed((Axis)a);
      if (now != last[a]) {
        unsigned long t = micros();
        changes[a]++;
        Serial.print(axis_name((Axis)a));
        Serial.print(now ? F("_MIN basildi") : F("_MIN birakildi"));
        Serial.print(F("  (onceki degisimden "));
        Serial.print((t - last_change[a]) / 1000.0f, 1);
        Serial.print(F(" ms sonra, toplam degisim "));
        Serial.print(changes[a]);
        Serial.println(')');
        if (t - last_change[a] < 20000UL)
          Serial.println(F("  -> 20 ms'den kisa: temas sekmesi ya da parazit"));
        last_change[a] = t;
        last[a] = now;
      }
    }
  }
  return true;
}

/* motion.c: home_axis'in aynısı. Bulunan mesafeyi yazar. */
static bool home_axis(Axis axis) {
  const float spm = STEPS_PER_MM;
  Serial.print(axis_name(axis));
  Serial.println(F(" sifirlaniyor..."));

  /* 1) Anahtar zaten basılıysa ondan uzaklaş */
  if (limit_pressed(axis)) {
    MoveResult r = move_mm(axis, HOME_FREE_MM, HOME_FAST_MM_S, false);
    if (r.aborted) return cli_error(F("kullanici durdurdu"));
    if (limit_pressed(axis)) return cli_error(F("anahtar birakilmiyor (kablo/anahtar?)"));
  }
  /* 2) Hızlı ara */
  MoveResult r = move_mm(axis, -HOME_MAX_MM, HOME_FAST_MM_S, true);
  if (r.aborted) return cli_error(F("kullanici durdurdu"));
  if (!r.hit_limit) return cli_error(F("450 mm icinde anahtar bulunamadi"));
  float found_mm = r.steps_done / spm;
  /* 3) Geri çekil, 4) yavaş yaklaş */
  move_mm(axis, HOME_BACK_MM, HOME_FAST_MM_S, false);
  r = move_mm(axis, -2 * HOME_BACK_MM, HOME_SLOW_MM_S, true);
  if (r.aborted) return cli_error(F("kullanici durdurdu"));
  if (!r.hit_limit) return cli_error(F("yavas yaklasmada anahtar bulunamadi"));
  /* Hızlı ve yavaş yaklaşmanın bulduğu nokta arasındaki fark: anahtarın tekrarlanabilirliği */
  float repeat_mm = HOME_BACK_MM - r.steps_done / spm;
  /* 5) 1 mm uzaklaş: burası sıfır */
  move_mm(axis, HOME_PULL_MM, HOME_FAST_MM_S, false);
  set_position_steps(axis, 0);

  Serial.print(F("  anahtar "));
  Serial.print(found_mm, 2);
  Serial.println(F(" mm uzaktaydi"));
  Serial.print(F("  hizli/yavas yaklasma farki: "));
  Serial.print(repeat_mm, 3);
  Serial.println(F(" mm (kucuk ve her seferinde ayni olmali)"));
  return true;
}

bool cmd_home(uint8_t argc, char** argv) {
  Axis axis;
  if (argc < 2 || !strcmp(argv[1], "all")) {
    pen_set(false);                       /* PIC'teki G28 gibi önce kalemi kaldır */
    return home_axis(AXIS_X) && home_axis(AXIS_Y);
  }
  if (!parse_axis(argv[1], &axis)) return cli_error(F("home [x|y|all]"));
  pen_set(false);
  return home_axis(axis);
}
