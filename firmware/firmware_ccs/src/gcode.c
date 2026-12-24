/*
 * gcode.c - komutlar (terminalden yaz, Enter'a bas; harf buyuklugu onemsiz)
 *   G1 X10 Y5      -> (10 mm, 5 mm) noktasina duz cizgiyle git (mutlak konum)
 *   G1 X20 F600    -> hiz 600 mm/dk; F sonraki G1'lerde de gecerli kalir
 *   G0 X0 Y0       -> en yuksek hizla (3000 mm/dk) git
 *   G2 X.. Y.. I.. J..  -> saat yonunde yay; I, J = merkezin baslangica gore
 *                     konumu (mm). X, Y yazilmazsa tam daire.
 *                     Ornek: G2 I10 J0 -> merkezi 10 mm sagda olan tam daire
 *   G3 ...         -> ayni, saat yonunun tersine
 *   G28            -> once X, sonra Y limit anahtarini bul; anahtardan 1 mm
 *                     uzaktaki nokta (0, 0) olur. Once kalemi kaldirir.
 *   G92 [X.. Y..]  -> bulunulan noktayi verilen konum kabul et (bossa 0, 0)
 *   M3 / M5        -> kalemi indir / kaldir
 *   M280 S90       -> servoyu 0-180 derece arasi bir aciya gotur (1,0-2,0 ms)
 *   M114           -> konumu yaz
 *   M119           -> anahtar ve buton durumu, 1 = basili
 *                     ornek: "X_MIN:0 Y_MIN:0 BTN1:0 BTN2:0"
 *   M17 / M18      -> suruculeri ac / kapat
 *   M800           -> demo cizimi (kare, ucgen, daire). Standart degil, bize ozel.
 *                     Once G28 ya da G92 ile sifiri belirle.
 * Cevaplar: hareketten sonra "T=... ms", sonra "ok"
 *           hatada "ERR n": 1 komut, 2 sayi, 3 parametre, 4 sinir, 5 sifirlama,
 *           6 satir cok uzun (B12)
 *           (aciklama metni ROM'da yer tuttugu icin sadece numara yaziliyor)
 * Calisma alani: X 0..420 mm, Y 0..360 mm (config.h, B12). Protokolun tamami:
 *           docs/protocol.md
 * Butonlar ayni komutlari calistirir:
 *   BTN1 kisa = G28, BTN1 1 s basili = M800 (demo), BTN2 kisa = M3/M5 (sirayla)
 */
#include <string.h>

#define LINE_MAX 32
char line[LINE_MAX];
unsigned int8 line_len = 0;
unsigned int8 pi = 0;               /* satirda okunan karakterin indeksi */
int1 parse_ok = 0;
unsigned int16 feed = F_DEFAULT;    /* G1/G2/G3 hizi, mm/dk */
unsigned int8 gcode_err = 0;        /* son komutun hata kodu */

#define E_OK     0
#define E_KOMUT  1                  /* G/M degil ya da bilinmeyen kod */
#define E_SAYI   2                  /* sayi okunamadi */
#define E_PARAM  3                  /* bilinmeyen harf ya da gecersiz deger */
#define E_SINIR  4                  /* hedef calisma alaninin disinda */
#define E_HOME   5                  /* G28: limit anahtari bulunamadi */
#define E_UZUN   6                  /* B12: satir LINE_MAX - 1 karakteri asti */

/* B12: satir tampona sigmadiysa 1. B11'de fazla karakterler sessizce atiliyor
   ve kesik satir calisiyordu ("G1 X12.5 Y100.25" -> "...Y100.2" ya da "...Y10"
   gibi yine gecerli ama yanlis bir hedef olabilir). Artik satir calistirilmaz,
   ERR 6 doner. */
int1 line_ovf = 0;

char upper(char c)
{
   if (c >= 'a' && c <= 'z') c -= 32;
   return c;
}

/* line[pi]'den bir sayi okur, 100 ile carpilmis halini dondurur.
   "12.5" -> 1250, "-3" -> -300, "0.25" -> 25. Basarida parse_ok = 1. */
#separate
signed int32 parse_num(void)
{
   int1 neg = 0;
   signed int32 v = 0;
   unsigned int8 nd = 0;

   parse_ok = 0;
   if (line[pi] == '-') {
      neg = 1;
      pi++;
   } else if (line[pi] == '+') {
      pi++;
   }

   while (line[pi] >= '0' && line[pi] <= '9') {
      if (v > 100000) return 0;                    /* cok buyuk sayi */
      v = mul32(v, 10) + (line[pi] - '0');
      pi++;
      nd++;
   }
   v = mul32(v, 100);

   if (line[pi] == '.') {
      pi++;
      if (line[pi] >= '0' && line[pi] <= '9') {    /* ondalik 1. hane */
         v += (unsigned int8)((line[pi] - '0') * 10);   /* en fazla 90: 8 bit yeter */
         pi++;
         nd++;
         if (line[pi] >= '0' && line[pi] <= '9') { /* ondalik 2. hane */
            v += line[pi] - '0';
            pi++;
         }
         while (line[pi] >= '0' && line[pi] <= '9') pi++;   /* fazlasini at */
      }
   }

   if (nd == 0) return 0;
   parse_ok = 1;
   if (neg) v = -v;
   return v;
}

/* mm x 100 -> adim:  adim = mm x 80 = (mm x 100) x 4 / 5 */
signed int32 mm100_to_steps(signed int32 v)
{
   return div32(mul32(v, 4), 5);
}

/* adim -> "12.34" seklinde mm yazdir.
   16 bit ile: mm x 100 = adim x 1,25 = adim + adim / 4.
   52000 adim x 1,25 = 65000, 16 bite (65535) sigar; konum normalde
   +-30000 adimi gecmez, sinir sadece tasma olmasin diye. */
#separate
void print_mm(signed int32 steps)
{
   unsigned int16 a, v;

   if (steps < 0) {
      putc('-');
      steps = -steps;
   }
   if (steps > 52000) steps = 52000;
   a = steps;
   v = a + a / 4;                                  /* mm x 100 */
   printf("%lu.%02u", v / 100, (unsigned int8)(v % 100));
}

/* Cozulmus satir: parse_line doldurur, exec_g / exec_m kullanir.
   run_line tek parca halinde 2048 kelimelik bir ROM sayfasina
   sigmadigi icin uc parcaya bolundu. */
char           g_cmd;               /* 'G' ya da 'M' */
unsigned int16 g_code;              /* komut numarasi 0..999 */
signed int32   g_tx, g_ty;          /* hedef (adim, mutlak) */
signed int32   g_ci, g_cj;          /* G2/G3 merkez ofseti (adim) */
signed int32   g_s;                 /* S parametresi (M280 acisi), yoksa -1 */
int1           g_hasx, g_hasy;      /* X / Y yazildi mi */

/* 1. parca: satiri oku, degerleri g_ degiskenlerine yaz */
#separate
unsigned int8 parse_line(void)
{
   char p;
   signed int32 v;

   /* B12: satir tampona sigmadiysa (gcode_input) kesik satiri hic calistirma.
      Kontrol burada, gcode_execute'ta degil: gcode_execute main'in icine
      kopyalaniyor (#inline) ve main'in ROM sayfasinda yer kalmadi. */
   if (line_ovf) {
      line_ovf = 0;
      return E_UZUN;
   }

   pi = 0;
   while (line[pi] == ' ') pi++;

   g_cmd = upper(line[pi++]);
   if (g_cmd != 'G' && g_cmd != 'M') return E_KOMUT;
   v = parse_num();
   if (!parse_ok) return E_SAYI;
   v = div32(v, 100);
   if (v < 0 || v > 999) return E_KOMUT;
   g_code = v;                                     /* bundan sonra 16 bit */

   g_tx = pos_x_get();
   g_ty = pos_y_get();
   g_ci = 0;
   g_cj = 0;
   g_s  = -1;
   g_hasx = 0;
   g_hasy = 0;

   /* Parametreler: X.. Y.. I.. J.. F.. S.. */
   while (TRUE) {
      while (line[pi] == ' ') pi++;
      if (line[pi] == 0) break;

      p = upper(line[pi++]);
      v = parse_num();
      if (!parse_ok) return E_SAYI;

      if (p == 'X' || p == 'Y' || p == 'I' || p == 'J') {
         v = mm100_to_steps(v);                    /* donusum tek yerde */
         if      (p == 'X') { g_tx = v; g_hasx = 1; }
         else if (p == 'Y') { g_ty = v; g_hasy = 1; }
         else if (p == 'I') g_ci = v;
         else               g_cj = v;
      } else if (p == 'S') {
         g_s = div32(v, 100);                      /* M280 icin aci (derece) */
      } else if (p == 'F') {
         v = div32(v, 100);                        /* mm/dk */
         if (v < F_MIN) v = F_MIN;
         if (v > F_MAX) v = F_MAX;
         feed = v;                                 /* sonraki G1'ler icin de gecerli */
      } else {
         return E_PARAM;
      }
   }

   /* B12: X 0..420 mm, Y 0..360 mm (B11: iki eksende +-375 mm).
      0 <= v <= 2 x HALF  <=>  |v - HALF| <= HALF */
   if (out_of(g_tx - X_HALF, X_HALF) || out_of(g_ty - Y_HALF, Y_HALF)) return E_SINIR;
   return E_OK;
}

/* 2. parca: G komutlari */
#separate
unsigned int8 exec_g(void)
{
   unsigned int16 tms;
   unsigned int8 ae;

   if (g_code == 0) {
      tms = move_to(g_tx, g_ty, F_MAX, RAMP_UP | RAMP_DN);   /* bos gezinme: en yuksek hiz */
   } else if (g_code == 1) {
      tms = move_to(g_tx, g_ty, feed, RAMP_UP | RAMP_DN);
#ifdef ARC_ENABLE
   } else if (g_code == 2 || g_code == 3) {
      ae = arc_to(g_tx, g_ty, g_ci, g_cj, g_code == 3, feed);
      if (ae == 1) return E_PARAM;
      if (ae == 2) return E_SINIR;
      if (arc_ms > 65535) tms = 65535; else tms = arc_ms;   /* 16 bit yazdir */
#endif
   } else if (g_code == 28) {
      pen_set(0);                                  /* sifirlarken kalem kagidi cizmesin */
      if (!home_axis('X', LIM_X_MASK)) return E_HOME;
      if (!home_axis('Y', LIM_Y_MASK)) return E_HOME;
      return E_OK;
   } else if (g_code == 92) {
      if (!g_hasx && !g_hasy) {                    /* parametresiz: ikisi de sifir */
         g_tx = 0;
         g_ty = 0;
      }
      pos_set(g_tx, g_ty);
      return E_OK;
   } else {
      return E_KOMUT;
   }
   printf("T=%lu ms\r\n", tms);                   /* sadece G0/G1/G2/G3 buraya gelir */
   return E_OK;
}

/* 3. parca: M komutlari */
#separate
unsigned int8 exec_m(void)
{
   unsigned int8 b, b2, b3, b4;                    /* M119 icin pin durumlari */

   if (g_code == 3) {
      pen_set(1);
   } else if (g_code == 5) {
      pen_set(0);
   } else if (g_code == 17) {
      motors_enable(1);
   } else if (g_code == 18) {
      motors_enable(0);
   } else if (g_code == 114) {
      printf("X:");
      print_mm(pos_x_get());
      printf(" Y:");
      print_mm(pos_y_get());
      printf("\r\n");
   } else if (g_code == 119) {
      b  = ~PORTB;                                 /* tersle: basili pin 1 olsun */
      b2 = (b >> 1) & 1;                           /* RB1: Y_MIN */
      b3 = (b >> 2) & 1;                           /* RB2: BTN1 */
      b4 = (b >> 4) & 1;                           /* RB4: BTN2 */
      b  = b & 1;                                  /* RB0: X_MIN */
      printf("X_MIN:%u Y_MIN:%u BTN1:%u BTN2:%u\r\n", b, b2, b3, b4);
   } else if (g_code == 280) {
      if (g_s < 0 || g_s > 180) return E_PARAM;
      servo_set_deg((unsigned int8)g_s);
   } else if (g_code == 800) {
      demo_start();
   } else {
      return E_KOMUT;
   }
   return E_OK;
}

/* line[]'daki satiri calistir, sonucu yaz, satiri bosalt.
   #inline: tek bir yerden (main) cagrilir; main ile run_line arasina
   fazladan yigin seviyesi eklemesin. */
#inline
void gcode_execute(void)
{
   line[line_len] = 0;
   gcode_err = parse_line();                       /* B12: kesik satirda ERR 6 */
   if (gcode_err == E_OK) {
      if (g_cmd == 'G') gcode_err = exec_g();
      else              gcode_err = exec_m();
   }
   ui_set_error(gcode_err != E_OK);                /* hata varsa LED surekli yanar */
   if (gcode_err == E_OK) printf("ok\r\n");
   else                   printf("ERR %u\r\n", gcode_err);
   line_len = 0;
}

/* UART'tan gelen her karakter: satir toplanir.
   Enter ile dolu bir satir tamamlaninca TRUE dondurur (calistirmaz).
   #separate: tek yerden cagrildigi icin CCS main'in icine kopyaliyordu;
   main ROM'daki bos parcalara sigmayacak kadar buyuyordu. */
#separate
int1 gcode_input(char c)
{
   if (c == '\r' || c == '\n') {
      if (c == '\r') printf("\r\n");
      return (line_len != 0);                      /* bos satir: bir sey yapma */
   } else if (c == 0x08 || c == 0x7F) {            /* Backspace (bazi terminaller 0x7F yollar) */
      if (line_len > 0) {
         line_len--;
         printf("\b \b");
      }
   } else if (c >= 0x20 && c <= 0x7E) {            /* sadece yazilabilir karakterler */
      if (line_len < LINE_MAX - 1) {
         line[line_len++] = c;
         putc(c);                                  /* echo */
      } else {
         line_ovf = 1;                             /* sigmayan karakter: yansitilmaz, satir ERR 6 alir */
      }
   }
   /* diger kontrol karakterleri (acilistaki 0x00 gibi) yok sayilir */
   return FALSE;
}

/* Hazir komutu satira yaz (terminalden yazilmis gibi). Calistirmaz.
   Satir doluysa (kullanici yaziyorsa) FALSE dondurur. */
int1 gcode_load_preset(unsigned int8 id)
{
   if (line_len != 0) return FALSE;

   if (id == CMD_HOME) {
      strcpy(line, "G28");
   } else if (id == CMD_PEN) {
      if (pen_down) strcpy(line, "M5");            /* asagidaysa kaldir */
      else          strcpy(line, "M3");            /* yukaridaysa indir */
   } else if (id == CMD_DEMO) {
      strcpy(line, "M800");
   } else {
      return FALSE;
   }
   line_len = strlen(line);
   printf("%s\r\n", line);                         /* terminalde gorunsun */
   return TRUE;
}
