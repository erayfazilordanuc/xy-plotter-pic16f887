/*
 * ui.c - kullanici arayuzu
 *   Butonlar: okunan deger 20 ms boyunca hic degismeden kalirsa kabul edilir
 *             (temas sekmesi / titresim suzme).
 *             Kisa basis birakinca, uzun basis 1 s dolunca olay uretir.
 *             Hareket sirasinda baslayan basislar yok sayilir.
 *   LED (RD7): bosta 1 Hz, hareket sirasinda 5 Hz,
 *              son komut hataliysa surekli yanik (dogru komut gelince duzelir).
 */

#define DEBOUNCE_MS  20             /* bu kadar ms sabit kalan okuma kabul edilir */
#define LONG_MS      1000           /* uzun basis esigi */
#define LED_IDLE_MS  500            /* bosta yari periyot -> 1 Hz */
#define LED_BUSY_MS  100            /* harekette yari periyot -> 5 Hz */

unsigned int8  btn_stable[2] = {1, 1};      /* kabul edilmis durum: 1 acik, 0 basili */
unsigned int8  btn_cnt[2]    = {0, 0};      /* farkli okuma kac ms surdu */
unsigned int16 btn_hold[2]   = {0, 0};      /* basili kalma suresi (ms) */
unsigned int8  btn_used[2]   = {0, 0};      /* 1: bu basis icin artik olay uretme */
volatile unsigned int8 btn_evt[2] = {0, 0}; /* ISR yazar, main okuyup 0 yapar */

int1 led_err = 0;
unsigned int16 led_ms = 0;

/* Bir butonun 1 ms'lik okumasi. raw: 1 acik, 0 basili.
   Iki buton icin iki kez cagriliyor; #inline olsaydi kod iki kez
   kopyalanirdi (B9 olcumunde tick_isr 181'den 429 kelimeye cikmisti). */
void btn_sample(unsigned int8 i, unsigned int8 raw)
{
   if (raw != btn_stable[i]) {                  /* farkli deger: suzme sayaci */
      if (++btn_cnt[i] < DEBOUNCE_MS) return;
      btn_cnt[i] = 0;
      btn_stable[i] = raw;                      /* yeni durum kabul */
      if (raw == 0) {                           /* basildi */
         btn_hold[i] = 0;
         btn_used[i] = busy;                    /* hareket varken basildiysa yok say */
      } else if (!btn_used[i]) {                /* birakildi, uzun olay olmadan */
         btn_evt[i] = BTN_SHORT;
      }
      return;
   }

   btn_cnt[i] = 0;                              /* ayni deger: sekme yok */
   if (raw == 0 && !btn_used[i]) {              /* basili tutuluyor */
      if (++btn_hold[i] >= LONG_MS) {
         btn_used[i] = 1;                       /* birakinca kisa olay uretme */
         btn_evt[i]  = BTN_LONG;
      }
   }
}

/* Her 1 ms'de Timer2 kesmesinden cagrilir */
#inline
void ui_isr_ms(void)
{
   unsigned int16 half;

   btn_sample(BTN_HOME, (PORTB & BTN_HOME_MASK) ? 1 : 0);
   btn_sample(BTN_PEN,  (PORTB & BTN_PEN_MASK)  ? 1 : 0);

   if (led_err) {                   /* hata: surekli yanik */
      output_high(LED_PIN);
      led_ms = 0;
      return;
   }
   half = busy ? LED_BUSY_MS : LED_IDLE_MS;
   if (++led_ms >= half) {
      led_ms = 0;
      output_toggle(LED_PIN);
   }
}

unsigned int8 btn_take(unsigned int8 i)
{
   unsigned int8 e;
   e = btn_evt[i];
   if (e != BTN_NONE) btn_evt[i] = BTN_NONE;
   return e;
}

void ui_set_error(int1 on)
{
   led_err = on;
}
