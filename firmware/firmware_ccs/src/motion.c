/*
 * motion.c - eksen hareketi
 *   Bresenham: uzun eksen her adimda, kisa eksen biriktirici dolunca adim atar.
 *   Hiz: her 100 us'de faz += cur_inc; faz tasinca bir adim (faz biriktirici).
 *   Ivme: cur_inc her 1 ms'de ACC_DINC kadar hedef inc'e yaklasir; sona
 *         yaklasinca (kalan adim <= hizlanirken atilan adim) ayni hizla azalir.
 *   Kural: main hareket degiskenlerine sadece busy = 0 iken yazar,
 *          ISR onlari sadece busy = 1 iken kullanir.
 */

volatile unsigned int8  busy        = 0;
volatile unsigned int8  major_mask  = 0;    /* uzun eksenin STEP biti */
volatile unsigned int8  minor_mask  = 0;    /* kisa eksenin STEP biti */
volatile unsigned int16 major_n     = 0;    /* uzun eksenin adim sayisi */
volatile unsigned int16 minor_n     = 0;    /* kisa eksenin adim sayisi */
volatile unsigned int16 diff_n      = 0;    /* major_n - minor_n */
volatile unsigned int16 acc         = 0;    /* Bresenham biriktiricisi */
volatile unsigned int16 steps_left  = 0;
volatile unsigned int16 phase       = 0;    /* hiz icin faz biriktirici */
volatile unsigned int16 inc         = 0;    /* hedef faz artisi (tam hiz) */
volatile unsigned int16 cur_inc     = 0;    /* su anki faz artisi (rampa) */
volatile unsigned int16 min_inc     = 0;    /* rampanin baslangic/bitis artisi */
volatile unsigned int16 acc_steps   = 0;    /* hizlanirken atilan adim (yavaslama mesafesi) */
volatile unsigned int8  dec_on      = 0;    /* 1: sona dogru yavasla */
volatile unsigned int8  decel       = 0;    /* 1: yavaslama basladi */
volatile unsigned int16 move_ms     = 0;    /* hareket suresi (ms) */
volatile unsigned int8  stop_on     = 0;    /* 0 degilse: bu PORTB biti 0 olunca dur */
#ifdef LIMIT_FILTER
unsigned int8 lim_cnt = 0;                  /* anahtar kac tik ust uste basili okundu */
#endif

signed int32 pos_x = 0;                     /* konum, adim cinsinden, mutlak */
signed int32 pos_y = 0;

/* ------------------------------------------------------------------ */
void motion_init(void)
{
   output_d(0x10);                  /* once deger: RD4 = 1 -> suruculer kapali */
   set_tris_d(0x00);                /* sonra yon: PORTD tamami cikis */
}

/* Her 100 us'de Timer2 kesmesinden cagrilir.
   #inline: cagri yerine kodun kendisi kesmeye kopyalanir, yigin (stack) harcanmaz. */
#inline
void motion_isr_step(void)
{
   unsigned int8 m;
   unsigned int16 old;

   /* Sifirlamada: izlenen limit anahtari basildiysa hemen dur */
#ifdef LIMIT_FILTER
   if (busy && stop_on) {           /* ust uste LIMIT_FILTER_TICKS kez basili olmali */
      if (!(PORTB & stop_on)) {
         if (++lim_cnt >= LIMIT_FILTER_TICKS) busy = 0;
      } else {
         lim_cnt = 0;               /* tek bir parazit sayaci sifirlar */
      }
   }
#else
   if (busy && stop_on && !(PORTB & stop_on)) {
      busy = 0;                     /* steps_left kalan adimi gosterir */
   }
#endif
   if (!busy) return;

   old = phase;
   phase += cur_inc;
   if (phase >= old) return;        /* faz tasmadi: bu tikte adim yok */

   m = major_mask;                  /* uzun eksen her seferinde adim atar */
   if (acc >= diff_n) {             /* acc + minor_n >= major_n (tasmayan hali) */
      acc -= diff_n;
      m |= minor_mask;              /* kisa eksen de bu seferde adim atar */
   } else {
      acc += minor_n;
   }
   PORTD |= m;                      /* secilen STEP pinleri yukari */
   delay_us(2);                     /* A4988 en az 1 us yuksek ister */
   PORTD &= ~m;                     /* STEP asagi (A4988 yukselen kenarda adim atar) */
   if (--steps_left == 0) {
      busy = 0;
      return;
   }
   if (!decel) {
      if (cur_inc < inc) acc_steps++;              /* hizlanma suren adimlar */
      if (dec_on && steps_left <= acc_steps) decel = 1;   /* yavaslama zamani */
   }
}

/* Her 1 ms'de Timer2 kesmesinden cagrilir */
#inline
void motion_isr_ms(void)
{
   if (!busy) return;
   move_ms++;
   if (decel) {                                    /* yavasla, min_inc'in altina inme */
      if (cur_inc >= min_inc + ACC_DINC) cur_inc -= ACC_DINC;
      else                               cur_inc = min_inc;
   } else if (cur_inc < inc) {                     /* hizlan, inc'i asma */
      cur_inc += ACC_DINC;
      if (cur_inc > inc) cur_inc = inc;
   }
}

void motors_enable(int1 on)
{
   if (on) output_low(MOT_EN_PIN); else output_high(MOT_EN_PIN);
}

signed int32 pos_x_get(void) { return pos_x; }
signed int32 pos_y_get(void) { return pos_y; }
void pos_set(signed int32 x, signed int32 y) { pos_x = x; pos_y = y; }

/* ------------------------------------------------------------------ */
/* Tam sayi karekok (bit bit yontem) */
#separate
unsigned int32 isqrt32(unsigned int32 n)
{
   unsigned int32 r = 0;
   unsigned int32 b = 0x40000000;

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

/* f mm/dk hizla tek eksen hareketi icin faz artisi */
unsigned int16 speed_inc(unsigned int16 f)
{
   unsigned int32 k;
   k = div32(mul32(f, 4), 3);              /* adim/s = mm/dk x 80 / 60 */
   k = div32(mul32(k, 65536), 10000);      /* faz artisi = adim/s x 65536 / 10000 */
   if (k < 1) k = 1;
   if (k > 32768) k = 32768;
   return k;
}

/* Hazirlanmis hareketi baslat ve bitene kadar bekle (jog ve move_to ortak).
   flags: RAMP_UP -> START_INC'ten basla; yoksa onceki hizdan devam et
          RAMP_DN -> sona dogru yavasla                                      */
#separate
void run_motion(unsigned int8 flags)
{
   unsigned int16 n;
   signed int32 t;

   if (inc < START_INC) min_inc = inc; else min_inc = START_INC;
   if ((flags & RAMP_UP) || cur_inc < min_inc) cur_inc = min_inc;
   if (cur_inc > inc) cur_inc = inc;
   decel     = 0;
   dec_on   = (flags & RAMP_DN) ? 1 : 0;
   acc_steps = 0;
   if (dec_on && !(flags & RAMP_UP)) {
      /* Hizli basliyoruz (yayin son parcasi): yavaslama mesafesini hesapla.
         n ms surer; ortalama artis (cur + min) / 2; 1 ms = 10 tik
         adim = n x (cur + min) / 2 x 10 / 65536                             */
      n = (cur_inc - min_inc) / ACC_DINC;
      t = cur_inc;                  /* her adim ayri satirda (CCS karisik ifadede sasirdi) */
      t = t + min_inc;
      t = mul32(n, t);
      t = mul32(t, 5);
      acc_steps = div32(t, 65536);
   }
   phase   = 0;
   move_ms = 0;
#ifdef LIMIT_FILTER
   lim_cnt = 0;
#endif

   motors_enable(1);
   busy = 1;                        /* en son: ISR artik baslayabilir */
   while (busy) { }                 /* hareket bitene kadar bekle */
}

/* Tek eksende n adim git. stop != 0 ise o PORTB biti 0 olunca erken durur.
   Gercekten atilan adim sayisini dondurur ve konumu gunceller. */
#separate
unsigned int16 jog(char axis, int1 plus, unsigned int16 n, unsigned int16 f, unsigned int8 stop)
{
   unsigned int16 done;
   signed int32 dpos;

   if (n == 0) return 0;
   if (axis == 'X') {
      output_bit(DIR_X_PIN, plus);
      major_mask = STEP_X_MASK;
   } else {
      output_bit(DIR_Y_PIN, plus);
      major_mask = STEP_Y_MASK;
   }
   minor_mask = 0;                  /* tek eksen: Bresenham'in kisa ekseni yok */
   minor_n    = 0;
   major_n    = n;
   diff_n     = n;
   acc        = 0;
   steps_left = n;
   inc        = speed_inc(f);
   stop_on    = stop;

   run_motion(RAMP_UP | RAMP_DN);
   stop_on = 0;

   done = n - steps_left;
   dpos = done;
   if (!plus) dpos = -dpos;
   if (axis == 'X') pos_x += dpos; else pos_y += dpos;
   return done;
}

/* Bir ekseni sifirla. Basarida 1, hatada 0 dondurur. */
#separate
unsigned int8 home_axis(char axis, unsigned int8 lim)
{
   /* 1) Anahtar zaten basiliysa once ondan uzaklas */
   if (!(PORTB & lim)) {
      jog(axis, 1, MM(5), HOME_FAST, 0);
      if (!(PORTB & lim)) return FALSE;            /* hala basili: kablo/anahtar sorunu */
   }

   /* 2) Hizli ara: anahtara dogru (- yon) git, basilinca dur */
   if (jog(axis, 0, MM(HOME_MAX_MM), HOME_FAST, lim) == MM(HOME_MAX_MM)) {
      return FALSE;                                /* 300 mm gidildi, anahtar yok */
   }

   /* 3) Biraz geri cekil */
   jog(axis, 1, MM(HOME_BACK_MM), HOME_FAST, 0);

   /* 4) Yavas yaklas: anahtar tam bu noktada basilir */
   if (jog(axis, 0, MM(HOME_BACK_MM * 2), HOME_SLOW, lim) == MM(HOME_BACK_MM * 2)) {
      return FALSE;
   }

   /* 5) Anahtardan 1 mm uzaklas, burasi bu eksenin sifiri */
   jog(axis, 1, MM(HOME_PULL_MM), HOME_FAST, 0);
   if (axis == 'X') pos_x = 0; else pos_y = 0;
   return TRUE;
}

/* Bulunulan noktadan (tx, ty) noktasina f mm/dk hizla duz cizgiyle git.
   Hareket suresini (ms) dondurur. */
#separate
unsigned int16 move_to(signed int32 tx, signed int32 ty, unsigned int16 f, unsigned int8 flags)
{
   signed int32 dx, dy;
   unsigned int16 ax, ay;
   unsigned int32 a, b, len;
   unsigned int8 sh = 0;

   dx = tx - pos_x;
   dy = ty - pos_y;
   if (dx == 0 && dy == 0) return 0;

   /* Yonler: + yon DIR = 1 */
   output_bit(DIR_X_PIN, dx >= 0);
   output_bit(DIR_Y_PIN, dy >= 0);

   /* Mutlak degerler */
   if (dx < 0) ax = -dx; else ax = dx;
   if (dy < 0) ay = -dy; else ay = dy;

   /* Uzun ekseni ve kisa ekseni sec */
   if (ax >= ay) {
      major_mask = STEP_X_MASK;  major_n = ax;
      minor_mask = STEP_Y_MASK;  minor_n = ay;
   } else {
      major_mask = STEP_Y_MASK;  major_n = ay;
      minor_mask = STEP_X_MASK;  minor_n = ax;
   }

   /* Cizginin boyu (adim): len = karekok(ax^2 + ay^2).
      32 bite sigsin diye buyuk sayilari once kucult, sonra geri buyut. */
   a = ax;
   b = ay;
   while (a > 32767 || b > 32767) {
      a >>= 1;
      b >>= 1;
      sh++;
   }
   len = isqrt32(mac2(a, a, b, b)) << sh;   /* a, b <= 32767: 16 bite sigar */
   if (len < major_n) len = major_n;

   /* Hiz: f mm/dk -> v adim/s = f / 60 x 80 = f x 4 / 3
      Kalem cizgi boyunca v ile gitsin -> uzun eksen v x major_n / len ile gider.
      Faz artisi: inc = (adim/s) x 65536 / 10000 tik/s                       */
   a = div32(mul32(f, 4), 3);       /* a burada tekrar kullaniliyor: adim/s */
   a = div32(mul32(a, 65536), 10000);   /* tek eksen icin faz artisi */
   a = div32(mul32(a, major_n), len);   /* uzun eksenin faz artisi */
   if (a < 1) a = 1;
   if (a > 32768) a = 32768;        /* en fazla iki tikte bir adim (5000 adim/s) */

   diff_n     = major_n - minor_n;
   acc        = major_n / 2;        /* yarim adimdan basla: yuvarlama ortalansin */
   steps_left = major_n;
   inc        = a;

   run_motion(flags);

   pos_x = tx;
   pos_y = ty;
   return move_ms;
}

#ifdef ARC_ENABLE
/* ------------------------------------------------------------------ */
/* Yay (G2 / G3)
   Yay kisa duz parcalara bolunur, her parca move_to ile cizilir.
   Merkezden baslangica giden vektor (r0) her adimda dtheta kadar dondurulur.
   Dondurme acisinin cos/sin degerleri Q14 tam sayi bicimindedir
   (16384 = 1,0); kayan nokta ve sin() kullanilmaz.                      */
#define Q14           16384
#define TWO_PI_Q14    102944        /* 2 x pi x 16384 */
#define ARC_N_MIN     12            /* tam dairede en az 12 parca */
#define ARC_N_MAX     400           /* tam dairede en fazla 400 parca */
#define ARC_IJ_MAX    20000         /* I, J en fazla 250 mm (32 bit tasmasin) */
#define ARC_TOL       80            /* bitis noktasi daireden en fazla 1 mm sapabilir */

unsigned int32 arc_ms = 0;          /* son yayin toplam suresi */

/* Yay hesabi 16 bit ile yapiliyor: yay koordinatlari (arc_prepare'deki kontrolle
   0..32766 adim; config.h ARC_X_HALF / ARC_Y_HALF) ve cos/sin
   (Q14, en fazla ~16400) 16 bite sigiyor. Sadece carpimlar 32 bit; onlar
   mathx.c'deki mac2 ve div32 ile. */

#ifndef ARC_TAYLOR
/* Parca sayisi tablosu ve parca acisinin (2 x pi / n) cos/sin degerleri, Q14.
   Python ile hesaplandi: c = yuvarla(16384 x cos(2pi/n)), s = yuvarla(16384 x sin(2pi/n))
   Ornek: n = 12 -> aci 30 derece -> cos 0,8660 x 16384 = 14189, sin 0,5 x 16384 = 8192 */
#define ARC_TAB_LEN 11
const signed int16 arc_tab_n[ARC_TAB_LEN] = {   12,    16,    24,    32,    48,    64,    96,   128,   192,   256,   384};
const signed int16 arc_tab_c[ARC_TAB_LEN] = {14189, 15137, 15826, 16069, 16244, 16305, 16349, 16364, 16375, 16379, 16382};
const signed int16 arc_tab_s[ARC_TAB_LEN] = { 8192,  6270,  4240,  3196,  2139,  1606,  1072,   804,   536,   402,   268};
#endif

/* Yayin durumu: arc_prepare doldurur, arc_rotate ve arc_to kullanir */
signed int16 arc_cx, arc_cy;        /* merkez */
signed int16 arc_r0x, arc_r0y;      /* merkezden baslangica */
signed int16 arc_rex, arc_rey;      /* merkezden bitise */
signed int16 arc_cs, arc_sn;        /* bir parcalik donus: cos, sin (Q14) */
signed int16 arc_ck, arc_sk;        /* toplam donus: cos, sin (Q14) */
signed int16 arc_rx, arc_ry;        /* merkezden o anki parca ucuna */
unsigned int16 arc_n;               /* tam dairedeki parca sayisi */

/* Kontroller, parca sayisi, cos/sin degerleri.
   Donus: 0 tamam, 1 parametre hatasi, 2 sinir hatasi */
#separate
unsigned int8 arc_prepare(signed int32 tx, signed int32 ty, signed int32 ci, signed int32 cj,
                          int1 ccw)
{
   signed int32 cx, cy, ex, ey;     /* kontrol icin 32 bit; sonra 16 bite iner */
   signed int16 rad, tmp;
#ifdef ARC_TAYLOR
   signed int16 t2;
#else
   unsigned int8 i;
#endif

   /* Merkez ofseti: 16 bitte guvenli olsun diye en fazla 250 mm */
   if (ci == 0 && cj == 0) return 1;
   if (out_of(ci, ARC_IJ_MAX) || out_of(cj, ARC_IJ_MAX)) return 1;
   arc_r0x = -ci;                   /* merkezden baslangica */
   arc_r0y = -cj;
   rad = isqrt32(mac2(arc_r0x, arc_r0x, arc_r0y, arc_r0y));

   /* Dairenin tamami calisma alaninda mi (B12):
        0 <= merkez - yaricap  ve  merkez + yaricap <= 2 x HALF
      <=>  |merkez - HALF| <= HALF - yaricap
      (B11'deki |merkez| <= POS_LIMIT - yaricap kontrolunun ortalanmis hali.)
      ARC_*_HALF <= 16383 oldugu icin merkez de 16 bite sigar. */
   cx = pos_x + ci;
   cy = pos_y + cj;
   if (out_of(cx - ARC_X_HALF, ARC_X_HALF - rad) ||
       out_of(cy - ARC_Y_HALF, ARC_Y_HALF - rad)) return 2;

   /* Bitis noktasi merkezden 16 bite sigacak uzaklikta mi.
      (Bitis daireden biraz saparsa son parca onu tam bitise goturur.) */
   ex = tx - cx;
   ey = ty - cy;
   if (out_of(ex, 32767) || out_of(ey, 32767)) return 1;
   arc_cx  = cx;
   arc_cy  = cy;
   arc_rex = ex;
   arc_rey = ey;

   /* Ideal parca sayisi: tam dairede yaklasik 1 mm'lik parcalar.
      cevre / 80 adim = 2 x pi x rad / 80 = rad x 0,0785 = rad x 157 / 2000 */
   tmp = div32(mac2(rad, 157, 0, 0), 2000);

#ifdef ARC_TAYLOR
   /* --- Eski yontem: parca sayisi serbest, cos/sin Taylor serisiyle ---
      ROM'da tablodan ~250 kelime fazla tutar. Acmak icin config.h'de
      ARC_TAYLOR'u tanimla. */
   if (tmp < ARC_N_MIN) tmp = ARC_N_MIN;
   if (tmp > ARC_N_MAX) tmp = ARC_N_MAX;
   arc_n = tmp;
   /* Parca acisi ve cos/sin degerleri (Taylor serisi, Q14)
      sin(a) = a - a^3/6 + a^5/120,  cos(a) = 1 - a^2/2 + a^4/24
      tmp sirayla a^2, a^3, a^4, a^5 olur.
      Not: "arc_sn = rad - div32(tmp, 6)" gibi 16 bitlik bir degiskeni 32 bit
      donduren bir cagriyla tek ifadede birlestirince, bu CCS surumunun urettigi
      kod rad / arc_cs yerine baska bir RAM adresini okudu (main.lst'te goruldu,
      daire 2,5 kat uzun surdu). Bu yuzden her bolme once t2'ye aliniyor. */
   rad    = div32(TWO_PI_Q14, arc_n);            /* artik rad = parca acisi a */
   tmp    = mq14(rad, rad, 0, 0);               /* a^2 */
   t2     = tmp / 2;
   arc_cs = Q14 - t2;
   tmp    = mq14(tmp, rad, 0, 0);               /* a^3 */
   t2     = tmp / 6;
   arc_sn = rad - t2;
   tmp    = mq14(tmp, rad, 0, 0);               /* a^4 */
   t2     = tmp / 24;
   arc_cs = arc_cs + t2;
   tmp    = mq14(tmp, rad, 0, 0);               /* a^5 */
   t2     = tmp / 120;
   arc_sn = arc_sn + t2;
#else
   /* --- Tablo yontemi: ideal sayiya esit ya da ondan kucuk en buyuk tablo
      degeri secilir (parcalar 1 mm ile ~1,5 mm arasi olur). cos/sin
      degerleri onceden hesaplanip ROM'a yazildi. */
   for (i = ARC_TAB_LEN - 1; i > 0; i--) {
      if (arc_tab_n[i] <= tmp) break;
   }
   arc_n  = arc_tab_n[i];
   arc_cs = arc_tab_c[i];
   arc_sn = arc_tab_s[i];
#endif
   if (!ccw) arc_sn = -arc_sn;      /* G2: saat yonu = negatif aci */

   arc_ck = Q14;                    /* toplam donus: 0 derece */
   arc_sk = 0;
   return 0;
}

/* Bir parca daha dondur, yeni ucu (arc_rx, arc_ry) hesapla */
#separate
void arc_rotate(unsigned int16 k)
{
   signed int16 tmp;

   tmp    = mq14(arc_ck, arc_cs, -arc_sk, arc_sn);
   arc_sk = mq14(arc_sk, arc_cs,  arc_ck, arc_sn);
   arc_ck = tmp;
   if ((k & 15) == 0) {             /* yuvarlama birikmesin: boyu tekrar 1,0 yap */
      tmp    = isqrt32(mac2(arc_ck, arc_ck, arc_sk, arc_sk));
      arc_ck = div32(mac2(arc_ck, Q14, 0, 0), tmp);
      arc_sk = div32(mac2(arc_sk, Q14, 0, 0), tmp);
   }
   arc_rx = mq14(arc_r0x, arc_ck, -arc_r0y, arc_sk);
   arc_ry = mq14(arc_r0x, arc_sk,  arc_r0y, arc_ck);
}

/* Parcalari ciz, bitis cizgisini gecince dur.
   cr = r x re (capraz carpim): isareti, bitisin o anki noktanin hangi
   yaninda kaldigini soyler. G3'te + iken 0 ya da -'ye dondugu ve
   r . re > 0 oldugu (bitis onumuzde, arkamizda degil) an bitise vardik. */
#separate
unsigned int8 arc_to(signed int32 tx, signed int32 ty, signed int32 ci, signed int32 cj,
                     int1 ccw, unsigned int16 f)
{
   signed int32 cr_prev, cr_now;
   unsigned int16 k;
   unsigned int8 e, fl;

   arc_ms = 0;
   e = arc_prepare(tx, ty, ci, cj, ccw);
   if (e != 0) return e;

   cr_prev = mac2(arc_r0x, arc_rey, -arc_r0y, arc_rex);
   fl = RAMP_UP;                    /* ilk parca hizlanarak baslar, araliklar tam hizda */
   for (k = 1; k <= arc_n + 4; k++) {
      arc_rotate(k);
      cr_now = mac2(arc_rx, arc_rey, -arc_ry, arc_rex);
      if (mac2(arc_rx, arc_rex, arc_ry, arc_rey) > 0) {    /* bitis onumuzde */
         if ( ccw && cr_prev > 0 && cr_now <= 0) break;
         if (!ccw && cr_prev < 0 && cr_now >= 0) break;
      }
      arc_ms += move_to((signed int32)arc_cx + arc_rx, (signed int32)arc_cy + arc_ry, f, fl);
      fl = 0;
      cr_prev = cr_now;
   }
   arc_ms += move_to(tx, ty, f, fl | RAMP_DN);   /* son parca: tam bitise, yavaslayarak */
   return 0;
}
#endif   /* ARC_ENABLE */
