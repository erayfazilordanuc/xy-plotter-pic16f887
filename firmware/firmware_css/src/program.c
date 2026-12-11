/*
 * program.c - EEPROM'da sakli hazir cizim (demo)
 *   M800 ya da BTN1'e 1 s basili tutmak baslatir. Satirlar sirayla line[]'a
 *   kopyalanir ve terminalden yazilmis gibi calistirilir; her satirdan sonra
 *   "ok" gelir. Bir satir hata verirse demo durur.
 *   Koordinatlar mutlak: once G28 ya da G92 ile sifiri belirle.
 *
 *   Cizim (mm): kare (5,5)-(25,25), ucgen taban (30,5)-(50,5),
 *               daire merkez (65,15) yaricap 10
 */

/* Demo satirlari PIC16F887'nin kendi veri EEPROM'unda (256 bayt) duruyor,
   program bellegi (ROM) dolu oldugu icin. Satirlar 10 ('\n') ile ayrili,
   sonda 0 var. #rom 0x2100: PIC16'larda HEX dosyasinda veri EEPROM'unun
   adresi budur; programlayici bu baytlari EEPROM'a yazar.
   Sayilar harflerin ASCII kodlari (71 = 'G', 48 = '0', 32 = bosluk ...). */
/* Icerik (satir satir):
     G0 X5 Y5
     M3
     G1 X25 Y5 F900
     G1 X25 Y25
     G1 X5 Y25
     G1 X5 Y5
     M5
     G0 X30 Y5
     M3
     G1 X50 Y5
     G1 X40 Y22.32
     G1 X30 Y5
     M5
     G0 X55 Y15
     M3
     G2 I10 J0
     M5
     G0 X0 Y0
   Tek satirda olmali: CCS on islemci yonergeleri satir sonunda biter. */
#rom 0x2100 = {71,48,32,88,53,32,89,53,10,77,51,10,71,49,32,88,50,53,32,89,53,32,70,57,48,48,10,71,49,32,88,50,53,32,89,50,53,10,71,49,32,88,53,32,89,50,53,10,71,49,32,88,53,32,89,53,10,77,53,10,71,48,32,88,51,48,32,89,53,10,77,51,10,71,49,32,88,53,48,32,89,53,10,71,49,32,88,52,48,32,89,50,50,46,51,50,10,71,49,32,88,51,48,32,89,53,10,77,53,10,71,48,32,88,53,53,32,89,49,53,10,77,51,10,71,50,32,73,49,48,32,74,48,10,77,53,10,71,48,32,88,48,32,89,48,10,0}

int1 demo_active = 0;
unsigned int8 demo_pos = 0;          /* EEPROM adresi (0..255) */

#separate
void demo_start(void)
{
   if (demo_active) return;
   demo_active = 1;
   demo_pos = 0;
   printf("DEMO\r\n");
}

void demo_stop(void)
{
   if (!demo_active) return;
   demo_active = 0;
   printf("DEMO hata\r\n");
}

int1 demo_load_next(void)
{
   unsigned int8 k;
   char ch;

   if (!demo_active || line_len != 0) return FALSE;
   if (read_eeprom(demo_pos) == 0) {   /* metnin sonu */
      demo_active = 0;
      printf("DEMO son\r\n");
      return FALSE;
   }

   k = 0;
   while (TRUE) {                   /* EEPROM'dan RAM'e harf harf kopyala */
      ch = read_eeprom(demo_pos++);
      if (ch == '\n' || ch == 0) break;
      if (k < LINE_MAX - 1) line[k++] = ch;
   }
   line[k] = 0;
   line_len = k;
   printf("%s\r\n", line);         /* terminalde gorunsun */
   return TRUE;
}
