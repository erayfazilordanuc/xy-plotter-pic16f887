/*
 * test_motor.cpp - motor testleri.
 *
 * Sırayla neyi doğrular:
 *   en      sürücü ENABLE bağlantısı (motor elle dönmüyorsa tutuyor demektir)
 *   rev     mikro adım ayarı: 1 tur = 3200 adım. Motor 1 yerine 16 tur atarsa
 *           MS1-MS3 jumper'ları takılı değil (tam adım).
 *   move    yön: "+" komut taşıyıcıyı limit anahtarından UZAKLAŞTIRMALI.
 *           Ayrıca adım/mm: 100 mm komutu cetvelde 100 mm olmalı.
 *   sweep   adım kaçırma: aynı yolu ileri geri gidip başlangıca dönmeli.
 *   square  iki eksen + kalem birlikte: ilk gerçek çizim.
 */
#include "cli.h"
#include "config.h"
#include "motion.h"
#include "tests.h"

static void print_result(Axis axis, const MoveResult& r) {
  Serial.print(axis_name(axis));
  Serial.print(F(": "));
  Serial.print(r.steps_done);
  Serial.print(F(" adim ("));
  Serial.print(r.steps_done / STEPS_PER_MM, 2);
  Serial.print(F(" mm), "));
  Serial.print(r.ms);
  Serial.print(F(" ms"));
  if (r.hit_limit) Serial.print(F(", LIMIT ANAHTARI BASILDI"));
  if (r.aborted) Serial.print(F(", DURDURULDU"));
  Serial.println();
}

/* Hareket sonucunu yaz; durduysa ya da anahtara çarptıysa hata say. */
static bool finish(Axis axis, const MoveResult& r) {
  print_result(axis, r);
  if (r.aborted) return cli_error(F("kullanici durdurdu"));
  if (r.hit_limit) return cli_error(F("limit anahtari"));
  return true;
}

static bool read_speed(uint8_t argc, char** argv, uint8_t idx, float def, float* out) {
  *out = def;
  if (argc > idx && (!cli_float(argv[idx], out) || *out <= 0)) return false;
  return true;
}

bool cmd_en(uint8_t argc, char** argv) {
  if (argc < 2) {
    Serial.println(motors_enabled() ? F("suruculer acik") : F("suruculer kapali"));
    return true;
  }
  if (!strcmp(argv[1], "on") || !strcmp(argv[1], "1")) motors_enable(true);
  else if (!strcmp(argv[1], "off") || !strcmp(argv[1], "0")) motors_enable(false);
  else return cli_error(F("en on|off"));
  Serial.println(motors_enabled() ? F("suruculer acik: motor elle donmemeli")
                                  : F("suruculer kapali: motor elle donebilmeli"));
  return true;
}

bool cmd_move(uint8_t argc, char** argv) {
  Axis axis;
  float mm, speed;
  if (argc < 3 || !parse_axis(argv[1], &axis) || !cli_float(argv[2], &mm))
    return cli_error(F("move <x|y> <mm> [mm/s]"));
  if (!read_speed(argc, argv, 3, DEFAULT_MM_S, &speed)) return cli_error(F("hiz"));
  return finish(axis, move_mm(axis, mm, speed));
}

bool cmd_steps(uint8_t argc, char** argv) {
  Axis axis;
  long n;
  float rate;
  if (argc < 3 || !parse_axis(argv[1], &axis) || !cli_long(argv[2], &n))
    return cli_error(F("steps <x|y> <adim> [adim/s]"));
  /* Rampasız sabit hız: yüksek değerde motor kalkışta adım kaçırabilir; bu da
     bir test (rampanın neden gerektiğini gösterir). */
  if (!read_speed(argc, argv, 3, 400, &rate)) return cli_error(F("adim/s"));
  return finish(axis, move_steps(axis, n, rate, false, true));
}

bool cmd_rev(uint8_t argc, char** argv) {
  Axis axis;
  float turns = 1;
  if (argc < 2 || !parse_axis(argv[1], &axis) || (argc > 2 && !cli_float(argv[2], &turns)))
    return cli_error(F("rev <x|y> [tur]"));
  Serial.print(F("Beklenen: "));
  Serial.print(turns, 2);
  Serial.print(F(" tur = "));
  Serial.print((long)(turns * STEPS_PER_REV));
  Serial.println(F(" adim. Kasnaga isaret koyup say."));
  /* 2 saniyede 1 tur: gözle sayılabilecek kadar yavaş */
  return finish(axis, move_steps(axis, lround(turns * STEPS_PER_REV), STEPS_PER_REV / 2.0f,
                                 true, true));
}

bool cmd_sweep(uint8_t argc, char** argv) {
  Axis axis;
  float mm, speed;
  long count = 5;
  if (argc < 3 || !parse_axis(argv[1], &axis) || !cli_float(argv[2], &mm) ||
      (argc > 3 && !cli_long(argv[3], &count)))
    return cli_error(F("sweep <x|y> <mm> [tekrar] [mm/s]"));
  if (!read_speed(argc, argv, 4, DEFAULT_MM_S, &speed)) return cli_error(F("hiz"));
  Serial.println(F("Baslangica kalemle isaret koy; sonunda tam ayni yere donmeli."));
  long start = position_steps(axis);
  for (long i = 0; i < count; i++) {
    MoveResult r = move_mm(axis, mm, speed);
    if (r.aborted || r.hit_limit) return finish(axis, r);
    r = move_mm(axis, -mm, speed);
    if (r.aborted || r.hit_limit) return finish(axis, r);
    Serial.print(i + 1);
    Serial.print('/');
    Serial.println(count);
  }
  Serial.print(F("Sayilan konum farki: "));
  Serial.print(position_steps(axis) - start);
  Serial.println(F(" adim (0 olmali). Isaretten sapma varsa adim kaciyor:"));
  Serial.println(F("  hizi dusur, A4988 akim ayarini (Vref) ve kayis gerginligini kontrol et."));
  return true;
}

bool cmd_square(uint8_t argc, char** argv) {
  float mm, speed;
  if (argc < 2 || !cli_float(argv[1], &mm) || mm <= 0) return cli_error(F("square <mm> [mm/s]"));
  if (!read_speed(argc, argv, 2, DEFAULT_MM_S, &speed)) return cli_error(F("hiz"));
  pen_set(true);
  const Axis axes[4] = {AXIS_X, AXIS_Y, AXIS_X, AXIS_Y};
  const float dist[4] = {mm, mm, -mm, -mm};
  for (uint8_t i = 0; i < 4; i++) {
    MoveResult r = move_mm(axes[i], dist[i], speed);
    if (r.aborted || r.hit_limit) {
      pen_set(false);
      return finish(axes[i], r);
    }
  }
  pen_set(false);
  Serial.println(F("Kare kapanmali; kose kaymasi varsa adim kaciyor ya da kayis gevsek."));
  return true;
}

bool cmd_pos(uint8_t, char**) {
  for (uint8_t a = 0; a < 2; a++) {
    Serial.print(axis_name((Axis)a));
    Serial.print(F(": "));
    Serial.print(position_steps((Axis)a) / STEPS_PER_MM, 3);
    Serial.print(F(" mm ("));
    Serial.print(position_steps((Axis)a));
    Serial.println(F(" adim)"));
  }
  return true;
}

bool cmd_zero(uint8_t, char**) {
  set_position_steps(AXIS_X, 0);
  set_position_steps(AXIS_Y, 0);
  Serial.println(F("Konum (0, 0) yapildi"));
  return true;
}
