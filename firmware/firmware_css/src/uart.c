/*
 * uart.c - UART alimi: her gelen karakter kesmede halka tampona yazilir,
 *          ana dongu tampondan okur. Gonderme CCS'in printf/putc'u ile.
 */

#define RX_BUF_SIZE 32              /* 2'nin kuvveti olmali */
volatile unsigned int8 rx_buf[RX_BUF_SIZE];
volatile unsigned int8 rx_head = 0; /* ISR yazar  */
volatile unsigned int8 rx_tail = 0; /* main okur  */

#int_rda
void rda_isr(void)
{
   unsigned int8 c;
   unsigned int8 next;

   c = getc();                      /* RCREG'i okur; ERRORS -> OERR'i temizler */
   next = (rx_head + 1) & (RX_BUF_SIZE - 1);
   if (next != rx_tail) {           /* tampon doluysa karakter atilir */
      rx_buf[rx_head] = c;
      rx_head = next;
   }
}

void uart_init(void)
{
   enable_interrupts(INT_RDA);
}

int1 rx_available(void)
{
   return (rx_head != rx_tail);
}

char rx_get(void)
{
   char c;
   c = rx_buf[rx_tail];
   rx_tail = (rx_tail + 1) & (RX_BUF_SIZE - 1);
   return c;
}
