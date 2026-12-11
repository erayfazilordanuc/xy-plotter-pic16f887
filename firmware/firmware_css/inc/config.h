/*
 * config.h - islemci ayarlari, pinler ve sabitler
 * XY Plotter, PIC16F887 @ 20 MHz (HS kristal), CCS C (PCM)
 *
 * Mekanik: 1/16 mikro adim, GT2 kayis, 20 disli kasnak -> 80 adim/mm
 */
#ifndef CONFIG_H
#define CONFIG_H

#include <16F887.h>

#fuses HS, NOWDT, PUT, MCLR, NOPROTECT, NOCPD, BROWNOUT, BORV40
#fuses NOIESO, NOFCMEN, NOLVP, NOWRT, NODEBUG

#use delay(clock=20000000)
#use rs232(baud=9600, xmit=PIN_C6, rcv=PIN_C7, parity=N, bits=8, stop=1, ERRORS)

#use fast_io(D)                     /* PORTD'nin TRIS'ini biz yonetiyoruz */

/* Dogrudan yazmac erisimi (ISR'lerde hizli) */
#byte PORTB   = 0x06
#byte PORTC   = 0x07
#byte PORTD   = 0x08
#byte CCP1CON = 0x17
#bit  SERVO_OUT = PORTC.2           /* RC2: servo sinyali */

/* Pin atamalari (sema Rev 0.2) */
#define STEP_X_MASK 0x01            /* RD0 */
#define DIR_X_PIN   PIN_D1
#define STEP_Y_MASK 0x04            /* RD2 */
#define DIR_Y_PIN   PIN_D3
#define MOT_EN_PIN  PIN_D4          /* A4988 ENABLE: 0 = aktif, 1 = kapali */
#define LED_PIN     PIN_D7
#define SERVO_PIN   PIN_C2

/* Limit anahtarlari: 10k pull-up, anahtar GND'ye ceker -> basili = 0 */
#define LIM_X_MASK  0x01            /* RB0 */
#define LIM_Y_MASK  0x02            /* RB1 */

/* Butonlar: dahili pull-up, buton GND'ye ceker -> basili = 0 */
#define BTN_HOME_MASK 0x04          /* RB2: BTN1 -> G28 */
#define BTN_PEN_MASK  0x10          /* RB4: BTN2 -> kalem indir/kaldir */

/* Yay (G2/G3) kodunu derlemeye katmak icin alttaki satiri yorumdan cikar.
   Tanimli degilken G2/G3 "ERR 1" verir (ROM olcumu icin kapatilabilir).
   (#if ARC_ENABLE seklinde 1/0 ile denedik; bu CCS surumu "Expression must
   evaluate to a constant" verdi, #ifdef ise calisiyor.) */
#define ARC_ENABLE

/* Yay parca acisinin cos/sin degerleri: varsayilan ROM'daki tablodan okunur.
   Tanimliysa eski yontem (Taylor serisi, parca sayisi serbest) derlenir;
   yaklasik 110 kelime daha fazla ROM tutar (B10: 8062, B11: 7954 kelime). */
/* #define ARC_TAYLOR */

/* Hareket */
#define MM(x)       ((x) * 80)      /* mm -> adim */

/* Calisma alani (B12): X 420 mm x Y 360 mm. X, X motorundan X avara kulesine
   uzanan cift destekli raylar; Y, kalemi tasiyan kol (tek taraftan tutuldugu
   icin kisa eksen o). Sifir noktasi G28'de limit anahtarlarinin
   oldugu kose (anahtardan 1 mm iceride); koordinatlar 0..X_MAX_MM, 0..Y_MAX_MM.
   Anahtarlar eksenlerin eksi ucunda oldugu icin negatif hedef kabul edilmez:
   kalem anahtara carpmasin. Hedef bu araligin disindaysa ERR 4.
   Not: B11'de sinir iki eksende +-375 mm idi (POS_LIMIT = 30000). 420 mm'lik
   eksene sigmiyordu, negatif koordinatlara da izin veriyordu. */
#define X_MAX_MM    420
#define Y_MAX_MM    360
/* Kontrol 0..L araligi icin |v - L/2| <= L/2 seklinde, mathx.c'deki out_of ile
   yapiliyor (ayri bir "0..L" fonksiyonu ROM'a sigmadi). Bu yuzden yarim
   degerler tanimli. L = mm x 80 cift sayi oldugu icin bolme tam. */
#define X_HALF      ((signed int32)X_MAX_MM * 40)  /* 16800 adim = 210 mm */
#define Y_HALF      ((signed int32)Y_MAX_MM * 40)  /* 14400 adim = 180 mm */
/* Yay hesabi koordinatlari 16 bit (signed int16, en fazla 32767 adim = 409,6 mm)
   tutuyor. Bu yuzden G2/G3'te dairenin tamami her eksende 0..32766 adim
   (409,575 mm) icinde kalmali. 420 mm'lik X ekseninde ust kenara ~10 mm'den
   yakin yaylar ERR 4 verir (PC uygulamasi o yaylari G1 parcalarina boler).
   Sinir eksen boyundan kisaysa eksenin kendisi gecerli: 410 mm ve uzun
   eksende ARC_*_HALF = ARC_HALF_MAX, kisa eksende = *_HALF olmali. Eksen
   boylari degisirse bu iki satiri elle guncelle (CCS'in #if'i bu kiyasi
   yapamadi). */
#define ARC_HALF_MAX 16383                         /* 0..32766 adim */
#define ARC_X_HALF  ARC_HALF_MAX                   /* X 420 mm -> yay 0..409,575 mm */
#define ARC_Y_HALF  Y_HALF                         /* Y 360 mm, tam eksen */
#define F_MIN       10              /* mm/dk */
#define F_MAX       3000            /* mm/dk = 50 mm/s = 4000 adim/s */
#define F_DEFAULT   1500            /* mm/dk = 25 mm/s */

/* Ivme (hizlanma / yavaslama rampasi)
   Step motor yuk altinda aniden yuksek hiza cikamaz, adim kacirir. Bu yuzden
   hareket START_MM_S hizindan baslar, ACCEL_MM_S2 ivmesiyle hedef hiza cikar,
   sona yaklasinca ayni ivmeyle yavaslar.
   Faz artisi birimi: adim/s = artis x 10000 / 65536 -> artis = adim/s x 6,5536
   ACC_DINC  = her 1 ms'de artisa eklenen miktar
             = ACCEL_MM_S2 x 80 adim/mm x 0,001 s x 6,5536
             = 500 x 80 x 0,001 x 6,5536 = 262
   START_INC = START_MM_S x 80 x 6,5536 = 5 x 80 x 6,5536 = 2621
   (Sayilar elle hesaplandi; ACCEL_MM_S2 ya da START_MM_S degisirse bunlari da
    ayni formulle yeniden hesapla.)                                           */
#define ACCEL_MM_S2    500          /* mm/s^2 (bilgi icin; ACC_DINC'i bu belirler) */
#define START_MM_S     5            /* mm/s   (bilgi icin; START_INC'i bu belirler) */
#define ACC_DINC       262
#define START_INC      2621

/* Limit anahtari icin yazilimsal suzme.
   Anahtar kablosu motor kablolarinin yanindan gectigi icin parazit toplayabilir.
   Tanimliysa: anahtar ancak LIMIT_FILTER_TICKS tik (x 100 us) ust uste basili
   okunursa "basildi" sayilir. Ilk cozum donanimda (RC filtre); gerekirse ac.
   Acmak icin alttaki satiri yorumdan cikar. */
/* #define LIMIT_FILTER */
#define LIMIT_FILTER_TICKS  3       /* 3 x 100 us = 0,3 ms */

/* Sifirlama (G28) */
#define HOME_FAST      600          /* mm/dk: anahtari arama hizi (10 mm/s) */
#define HOME_SLOW      60           /* mm/dk: hassas yaklasma hizi (1 mm/s) */
#define HOME_MAX_MM    450          /* bu kadar gidip anahtar bulunamazsa hata
                                       (B12: 300 -> 450; X ekseni 420 mm, kalem en
                                       uzak uctayken de anahtar bulunsun.
                                       MM(450) = 36000 adim, unsigned int16'ya sigar) */
#define HOME_BACK_MM   2            /* hizli aramadan sonra geri cekilme */
#define HOME_PULL_MM   1            /* sifir noktasi anahtardan bu kadar uzakta */

/* Servo (SG90). Timer1: 5 MHz / 2 = 2,5 MHz -> 1 sayi = 0,4 us */
#define US2TICKS(x)    ((unsigned int16)(x) * 5 / 2)   /* 16 bit yeter: x <= 13107 */
#define SERVO_PERIOD   50000        /* 20 ms = 50000 sayi (50 Hz) */
#define SERVO_MIN_US   1000         /* SG90: 1,0 ms = bir uc  (Proteus: -90) */
#define SERVO_MAX_US   2000         /* SG90: 2,0 ms = obur uc (Proteus: +90) */
#define SERVO_UP_US    1000         /* kalem yukari (mekanige gore ayarla) */
#define SERVO_DOWN_US  1500         /* kalem asagi  (mekanige gore ayarla) */
#define SERVO_WAIT_MS  250          /* servonun yerine oturmasi icin bekleme */
#define CCP_SOFT_INT   0x0A         /* CCP1CON: eslesince sadece CCP1IF, pine dokunma */

/* Not: CCS, yigin (stack) yetmeyecegini dusundugu ya da tek yerden cagrilan
   fonksiyonlari kendiliginden cagiranin icine kopyalar (inline). PIC16'da
   bir fonksiyon 2048 kelimelik ROM sayfasini asamaz; bu yuzden buyuk
   fonksiyonlarin onune #separate yazildi. Yigin kullanimini her derlemede
   main.lst'teki "Stack used" satirindan kontrol et (en fazla 8). */

#endif
