/*
 * mathx.c - 32 bit carpma ve bolme yardimcilari
 *
 *   PIC16 8 bitlik bir islemci: 32 bit carpma ya da bolme tek komut degil,
 *   yuzlerce komutluk bir kod parcasi (CCS'te @MUL3232, @DIVS3232).
 *   Yigin (8 seviye) darken CCS bu parcalari cagirmak yerine kullanildigi
 *   HER yere kopyalayabiliyor; B8'in istatistiginde move_to tek basina
 *   1099 kelimeydi. Butun 32 bit carpma/bolmeler bu fonksiyonlardan
 *   gecince kod ROM'da bir kez duruyor, digerleri sadece cagiriyor.
 *
 *   Kural: baska dosyalarda 32 bitlik sayilarla * / % yazma; bunlari kullan.
 */

#separate
signed int32 mul32(signed int32 a, signed int32 b)
{
   return a * b;
}

/* Sifira dogru yuvarlar (C gibi): -7 / 2 = -3 */
#separate
signed int32 div32(signed int32 num, signed int32 den)
{
   return num / den;
}

/* x1*y1 + x2*y2 (16 bit girisler, 32 bit sonuc) */
#separate
signed int32 mac2(signed int16 x1, signed int16 y1, signed int16 x2, signed int16 y2)
{
   return mul32(x1, y1) + mul32(x2, y2);
}

/* (x1*y1 + x2*y2) / 16384: Q14 bicimindeki carpim (16384 = 1,0).
   Yay hesabinda 8 yerde kullaniliyor; her yerde mac2 + div32 yazmak
   parametre kopyalariyla ROM'u sisiriyordu. */
#separate
signed int16 mq14(signed int16 x1, signed int16 y1, signed int16 x2, signed int16 y2)
{
   return div32(mac2(x1, y1, x2, y2), 16384);
}

/* v, -lim..+lim araliginin disindaysa 1 dondurur.
   32 bit karsilastirma her yazildigi yerde ~45 kelime tutuyor; bir kez burada. */
#separate
unsigned int8 out_of(signed int32 v, signed int32 lim)
{
   if (v > lim) return 1;
   if (v < -lim) return 1;
   return 0;
}
