/*
 * servo.c - RC2'de 20 ms'de bir 1,0-2,0 ms darbe
 *   Timer1 serbest sayar (0,4 us/sayi). CCP1 sadece zamani olcer (mod 1010,
 *   pine dokunmaz); her eslemede kesme RC2'yi yazilimla degistirir ve bir
 *   sonraki eslemeyi kurar. Arduino Servo kutuphanesi de boyle calisir.
 */

volatile unsigned int16 servo_pulse = US2TICKS(SERVO_UP_US);  /* main yazar */
unsigned int16 servo_cur = 0;               /* bu periyotta kullanilan darbe (ISR) */
int1           pen_down  = 0;
/* B12: 0 ise servo M280 ile pen_set'in bilmedigi bir aciya goturuldu.
   B11'de M280 pen_down'i guncellemiyordu: "M280 S90" ile indirilen kalem
   ardindan gelen M5'te yukari kalkmiyordu (pen_set "zaten yukarida" sanip
   donuyordu), G28'in kalemi kaldirmasi da ayni nedenle calismiyordu.
   Acilista servo_pulse SERVO_UP_US ile basladigi icin durum biliniyor (1). */
int1           pen_known = 1;

#int_ccp1
void servo_isr(void)
{
   if (!SERVO_OUT) {                /* darbe baslasin */
      SERVO_OUT = 1;
      servo_cur = servo_pulse;      /* bu periyodun darbe genisligi */
      CCP_1 += servo_cur;           /* darbe bitince tekrar kesme */
   } else {                         /* darbe bitsin */
      SERVO_OUT = 0;
      CCP_1 += SERVO_PERIOD - servo_cur;   /* 20 ms dolunca tekrar kesme */
   }
}

void servo_init(void)
{
   output_low(SERVO_PIN);           /* RC2 cikis, baslangicta 0 */
   setup_timer_1(T1_INTERNAL | T1_DIV_BY_2);
   set_timer1(0);
   CCP_1 = 1000;                    /* ilk darbe 0,4 ms sonra */
   CCP1CON = CCP_SOFT_INT;
   clear_interrupt(INT_CCP1);
   enable_interrupts(INT_CCP1);
}

/* Not: CCS buyuk-kucuk harf ayirmaz; parametre adi makro adlariyla cakismasin */
void servo_set_us(unsigned int16 pulse_us)
{
   if (pulse_us < SERVO_MIN_US) pulse_us = SERVO_MIN_US;
   if (pulse_us > SERVO_MAX_US) pulse_us = SERVO_MAX_US;
   disable_interrupts(INT_CCP1);    /* ISR yarim yazilmis degeri okumasin */
   servo_pulse = US2TICKS(pulse_us);
   enable_interrupts(INT_CCP1);
}

#separate
void servo_set_deg(unsigned int8 deg)
{
   servo_set_us(SERVO_MIN_US + (unsigned int16)deg * 50 / 9);   /* 1000 us / 180 derece */
   pen_known = 0;                   /* sonraki M3/M5 servoyu mutlaka hareket ettirsin */
   wait_ms(SERVO_WAIT_MS);
}

#separate
void pen_set(int1 down)
{
   if (pen_known && down == pen_down) return;   /* zaten o konumda: beklemeye gerek yok */
   servo_set_us(down ? SERVO_DOWN_US : SERVO_UP_US);
   pen_down  = down;
   pen_known = 1;
   wait_ms(SERVO_WAIT_MS);          /* kalem yerine oturmadan hareket etme */
}
