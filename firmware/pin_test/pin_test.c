/*
 * PIC16F887 bacak testi (CCS C, 20 MHz, UART 9600) - plotter firmware'inden ayri
 *
 * Kartta sadece PIC + USB-TTL takili olsun: A4988'ler, servo, limit
 * anahtarlari cikarilsin (bacaklar sirayla 5 V verilecek).
 *
 * Komutlar (seri terminal 9600, satir sonu CR ya da LF):
 *   t        tum bacaklari test et: her bacak 1 ve 0 verilip geri okunur
 *   17 h     17. bacagi 5 V yap (multimetreyle olc)
 *   17 l     17. bacagi 0 V yap
 *   17 b     17. bacak 1 Hz yanip soner (bir tusa basinca durur)
 *   ?        yardim
 * RA6/RA7 (kristal), RC6/RC7 (UART), RE3 (MCLR) test edilmez.
 *
 * Kartla birlikte deneme (surucu, motor, servo takili; main.hex'ten bagimsiz):
 *   s 90     servo 90 derece (0..180; 1,0..2,0 ms darbe, bir tusa basinca durur)
 *   x+ x-    X motoru 800 adim ileri/geri (1/16'da ceyrek tur)
 *   y+ y-    Y motoru 800 adim ileri/geri
 * Pinler plotter'la ayni: STEP_X RD0, DIR_X RD1, STEP_Y RD2, DIR_Y RD3,
 * EN RD4 (0 = acik), servo RC2.
 */
#include <16F887.h>
#fuses HS, NOWDT, PUT, MCLR, NOPROTECT, NOCPD, BROWNOUT, BORV40
#fuses NOIESO, NOFCMEN, NOLVP, NOWRT, NODEBUG
#use delay(clock=20000000)
#use rs232(baud=9600, xmit=PIN_C6, rcv=PIN_C7, parity=N, bits=8, stop=1, ERRORS)

#byte PORTA = 0x05
#byte PORTB = 0x06
#byte PORTC = 0x07
#byte PORTD = 0x08
#byte PORTE = 0x09
#byte TRISA = 0x85
#byte TRISB = 0x86
#byte TRISC = 0x87
#byte TRISD = 0x88
#byte TRISE = 0x89

/* port 0..4 = A..E; test edilen bitler ve bacak numaralari (0 = yok) */
const unsigned int8 TMASK[5] = {0x3F, 0xFF, 0x3F, 0xFF, 0x07};
const unsigned int8 PINNO[40] = {
    2,  3,  4,  5,  6,  7,  0,  0,     /* RA0..RA7 */
   33, 34, 35, 36, 37, 38, 39, 40,     /* RB0..RB7 */
   15, 16, 17, 18, 23, 24,  0,  0,     /* RC0..RC7 */
   19, 20, 21, 22, 27, 28, 29, 30,     /* RD0..RD7 */
    8,  9, 10,  0,  0,  0,  0,  0 };   /* RE0..RE7 */

void wr_port(unsigned int8 p, unsigned int8 v)
{
   switch (p) {
      case 0: PORTA = v; break;
      case 1: PORTB = v; break;
      case 2: PORTC = (v & 0x3F) | 0x40; break;   /* RC6 TX bosta 1 */
      case 3: PORTD = v; break;
      default: PORTE = v & 0x07; break;
   }
}

void wr_tris(unsigned int8 p, unsigned int8 v)
{
   switch (p) {
      case 0: TRISA = v | 0xC0; break;            /* RA6/RA7 kristal */
      case 1: TRISB = v; break;
      case 2: TRISC = (v & 0x3F) | 0x80; break;   /* RC6 cikis, RC7 giris */
      case 3: TRISD = v; break;
      default: TRISE = (v & 0x07) | 0x08; break;  /* PSPMODE = 0 */
   }
}

unsigned int8 rd_port(unsigned int8 p)
{
   switch (p) {
      case 0: return PORTA;
      case 1: return PORTB;
      case 2: return PORTC;
      case 3: return PORTD;
      default: return PORTE;
   }
}

void all_low_out(void)
{
   unsigned int8 p;
   for (p = 0; p < 5; p++) { wr_port(p, 0); wr_tris(p, 0); }
}

void print_name(unsigned int8 p, unsigned int8 b)
{
   printf("bacak %2u R%c%u", PINNO[p * 8 + b], 'A' + p, b);
}

void test_all(void)
{
   unsigned int8 p, b, m, k, bad, hi_bad, lo_bad;
   bad = 0;
   printf("\r\nBACAK TESTI (1 ve 0 verip geri okuma, 20 tekrar)\r\n");
   all_low_out();
   for (p = 0; p < 5; p++) {
      for (b = 0; b < 8; b++) {
         m = 1 << b;
         if (!(TMASK[p] & m)) continue;
         hi_bad = 0; lo_bad = 0;
         for (k = 0; k < 20; k++) {
            wr_port(p, m);  delay_us(20);
            if (!(rd_port(p) & m)) hi_bad = 1;
            wr_port(p, 0);  delay_us(20);
            if (rd_port(p) & m) lo_bad = 1;
         }
         print_name(p, b);
         if (hi_bad || lo_bad) {
            bad++;
            printf(" : BOZUK (");
            if (hi_bad) printf("1 verince 0 okundu ");
            if (lo_bad) printf("0 verince 1 okundu");
            printf(")\r\n");
         } else {
            printf(" : tamam\r\n");
         }
      }
   }
   all_low_out();
   printf("Bitti: %u bozuk bacak\r\n", bad);
}

int1 find_pin(unsigned int8 n, unsigned int8 *pp, unsigned int8 *pb)
{
   unsigned int8 i;
   for (i = 0; i < 40; i++) {
      if (PINNO[i] == n && (TMASK[i >> 3] & (1 << (i & 7)))) {
         *pp = i >> 3; *pb = i & 7;
         return 1;
      }
   }
   return 0;
}

void help(void)
{
   printf("\r\nKomutlar: t = hepsini test et | 17 h = 5V | 17 l = 0V | 17 b = 1 Hz yanip son\r\n");
   printf("          s 90 = servo 90 derece | x+ x- y+ y- = motor 800 adim\r\n");
}

void servo_run(unsigned int16 deg)
{
   unsigned int16 us;
   if (deg > 180) deg = 180;
   us = 1000 + deg * 50 / 9;
   all_low_out();
   printf("servo %lu derece (%lu us), durdurmak icin bir tusa bas\r\n", deg, us);
   while (!kbhit()) {
      wr_port(2, 0x04); delay_us(us);
      wr_port(2, 0);    delay_ms(18);
   }
   getc();
   wr_port(2, 0);
}

void motor_run(int1 y, int1 plus)
{
   unsigned int8 st, base;
   unsigned int16 i;
   st   = y ? 0x04 : 0x01;                  /* STEP_X RD0 / STEP_Y RD2 */
   base = plus ? (y ? 0x08 : 0x02) : 0;     /* DIR_X RD1 / DIR_Y RD3; EN RD4 = 0 */
   all_low_out();
   wr_port(3, base);
   delay_ms(5);
   printf("%c motoru %c 800 adim...\r\n", y ? 'Y' : 'X', plus ? '+' : '-');
   for (i = 0; i < 800; i++) {
      wr_port(3, base | st); delay_us(5);
      wr_port(3, base);      delay_us(3300);   /* ~300 adim/s */
   }
   printf("bitti\r\n");
}

void main(void)
{
   char line[12];
   unsigned int8 len, n, i, p, b, m;
   char c, cmd;

   setup_adc_ports(NO_ANALOGS);
   setup_adc(ADC_OFF);
   setup_comparator(NC_NC_NC_NC);
   setup_ccp1(CCP_OFF);
   setup_ccp2(CCP_OFF);
   port_b_pullups(0);
   all_low_out();

   printf("\r\nPIC16F887 bacak testi hazir\r\n");
   help();
   test_all();

   while (TRUE) {
      printf("> ");
      len = 0;
      while (TRUE) {
         c = getc();
         if (c == '\r' || c == '\n') { if (len) break; else continue; }
         if (len < sizeof(line) - 1) line[len++] = c;
      }
      line[len] = 0;
      printf("%s\r\n", line);

      if (line[0] == 't' || line[0] == 'T') { test_all(); continue; }
      if (line[0] == '?') { help(); continue; }
      c = line[0] | 0x20;
      if ((c == 'x' || c == 'y') && (line[1] == '+' || line[1] == '-')) {
         motor_run(c == 'y', line[1] == '+');
         continue;
      }
      if (c == 's') {
         i = 1; n = 0;
         while (line[i] == ' ') i++;
         while (line[i] >= '0' && line[i] <= '9') { n = n * 10 + (line[i] - '0'); i++; }
         servo_run(n);
         continue;
      }

      n = 0; i = 0;
      while (line[i] >= '0' && line[i] <= '9') { n = n * 10 + (line[i] - '0'); i++; }
      while (line[i] == ' ') i++;
      cmd = line[i] | 0x20;
      if (!find_pin(n, &p, &b) || (cmd != 'h' && cmd != 'l' && cmd != 'b')) {
         printf("anlasilmadi (ornek: 17 h)\r\n");
         continue;
      }
      m = 1 << b;
      all_low_out();
      print_name(p, b);
      if (cmd == 'h') { wr_port(p, m); printf(" = 5V (olc)\r\n"); }
      else if (cmd == 'l') { printf(" = 0V (olc)\r\n"); }
      else {
         printf(" 1 Hz yanip soniyor, durdurmak icin bir tusa bas\r\n");
         while (!kbhit()) {
            wr_port(p, m); delay_ms(500);
            if (kbhit()) break;
            wr_port(p, 0); delay_ms(500);
         }
         getc();
         wr_port(p, 0);
      }
   }
}
