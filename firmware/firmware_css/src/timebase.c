/*
 * timebase.c - Timer2 = 100 us'lik temel tik (10 kHz)
 *   Her tikte: motion_isr_step()   (adim zamani mi?)
 *   10 tikte bir (1 ms): motion_isr_ms(), wait_ms sayaci, ui_isr_ms()
 */

unsigned int8  ms_div = 0;
volatile unsigned int16 wait_left = 0;      /* wait_ms() icin geri sayac */

#int_timer2
void tick_isr(void)                 /* her 100 us; TMR2IF'i CCS temizler */
{
   motion_isr_step();

   if (++ms_div >= 10) {
      ms_div = 0;
      motion_isr_ms();
      if (wait_left) wait_left--;
      ui_isr_ms();                  /* butonlar ve LED */
   }
}

void timebase_init(void)
{
   /* Fosc/4 = 5 MHz; on bolucu 4 x (124+1) x son bolucu 1 = 500 cevrim = 100 us */
   setup_timer_2(T2_DIV_BY_4, 124, 1);
   enable_interrupts(INT_TIMER2);
}

/* n ms bekle (kesmeler calismaya devam eder) */
void wait_ms(unsigned int16 n)
{
   disable_interrupts(INT_TIMER2);  /* 16 bit yazma yarida kesilmesin */
   wait_left = n;
   enable_interrupts(INT_TIMER2);
   while (wait_left) { }
}
