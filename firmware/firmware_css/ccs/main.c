/*
 * XY Plotter firmware - PIC16F887 @ 20 MHz, CCS C (PCM)
 *
 * Moduller:
 *   config.h    islemci ayarlari, pinler, sabitler
 *   mathx.c     32 bit carpma/bolme yardimcilari (kod bir kez dursun)
 *   uart.c      UART alimi (kesme + halka tampon)
 *   motion.c    eksen hareketi: Bresenham, hiz, G28
 *   ui.c        butonlar (titresim suzme) ve durum LED'i
 *   timebase.c  Timer2: 100 us tik, 1 ms sayaci, wait_ms
 *   servo.c     SG90 kalem: Timer1 + CCP1
 *   gcode.c     komut satiri ve G-code
 *   program.c   ROM'daki demo cizim (M800)
 *
 * Klasor duzeni:
 *   firmware_css/inc/   arayuzler (.h): diger modullerin gorebildigi her sey
 *   firmware_css/src/   uygulamalar (.c)
 *   firmware_css/ccs/   main.c, main.ccspjt ve CCS ciktilari (hex, cof, lst...)
 *   CCS ciktilarini hep main.c'nin yanina yazar; bu yuzden main.c ayri
 *   bir klasorde, kaynaklar ../src/ altindan alinir.
 *
 * CCS tek bir derleme birimiyle calisir: .c dosyalari main.c'nin icine
 * #include ile alinir. Bu yuzden once tum .h'ler, sonra .c'ler dahil
 * edilir; .c dosyalari kendi .h'lerini ayrica dahil etmez.
 * Sira onemli: bir modul, kullandigi modullerden sonra gelmeli
 * (motion -> ui -> timebase -> servo -> gcode -> program).
 */
#include "../inc/config.h"

#include "../inc/mathx.h"
#include "../inc/uart.h"
#include "../inc/motion.h"
#include "../inc/ui.h"
#include "../inc/timebase.h"
#include "../inc/servo.h"
#include "../inc/gcode.h"
#include "../inc/program.h"

/* Kesme kontrol sirasi: servo darbesi en once (kenar zamani kaymasin) */
#priority ccp1, timer2, rda

#include "../src/mathx.c"
#include "../src/uart.c"
#include "../src/motion.c"
#include "../src/ui.c"
#include "../src/timebase.c"
#include "../src/servo.c"
#include "../src/gcode.c"
#include "../src/program.c"

void main(void)
{
   int1 ready;
   setup_adc_ports(NO_ANALOGS);     /* ANSEL = ANSELH = 0 */
   setup_adc(ADC_OFF);
   setup_ccp2(CCP_OFF);
   port_b_pullups(BTN_HOME_MASK | BTN_PEN_MASK);   /* sadece RB2 ve RB4 dahili pull-up */

   motion_init();
   servo_init();
   timebase_init();
   uart_init();
   enable_interrupts(GLOBAL);

   printf("XY Plotter B11 hazir\r\n");          /* kisa: her harf ROM'da 1 kelime */

   /* Her turda en fazla bir satir calisir. Satiri dolduran kaynaklar:
      terminal, butonlar, demo. gcode_execute() tek yerden cagrilir. */
   while (TRUE) {
      ready = FALSE;

      if (rx_available()) {
         ready = gcode_input(rx_get());
      } else {
         switch (btn_take(BTN_HOME)) {
            case BTN_SHORT: ready = gcode_load_preset(CMD_HOME); break;
            case BTN_LONG:  ready = gcode_load_preset(CMD_DEMO); break;
         }
         if (!ready && btn_take(BTN_PEN) == BTN_SHORT) {
            ready = gcode_load_preset(CMD_PEN);
         }
         if (!ready) ready = demo_load_next();
      }

      if (ready) {
         gcode_execute();
         if (gcode_err != E_OK) demo_stop();
      }
   }
}
