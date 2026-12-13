/*
 * XY Plotter - Adim B1/B2: temel devre + UART
 * PIC16F887 @ 20 MHz (HS kristal), MPLAB X + XC8
 *
 * Yaptiklari:
 *   - RD7'deki durum LED'i 1 Hz'de yanip soner (Timer2, 1 ms tik)
 *   - Acilista UART'tan "XY Plotter hazir" yazar (9600 baud, 8N1)
 *   - Gelen her karakteri geri yollar (echo), Enter'da satir atlar
 *   - A4988'ler kapali baslar (MOT_EN = RD4 = 1)
 */

#pragma config FOSC = HS, WDTE = OFF, PWRTE = ON, MCLRE = ON
#pragma config CP = OFF, CPD = OFF, BOREN = ON, IESO = OFF
#pragma config FCMEN = OFF, LVP = OFF
#pragma config BOR4V = BOR40V, WRT = OFF

#include <xc.h>
#include <stdint.h>

#define _XTAL_FREQ 20000000UL

/* Pin atamalari (sema Rev 0.2) */
#define LED      PORTDbits.RD7      /* durum LED'i                         */
#define MOT_EN   PORTDbits.RD4      /* A4988 ENABLE: 0 = aktif, 1 = kapali */

/* UART alim tamponu (halka tampon) */
#define RX_BUF_SIZE 32u             /* 2'nin kuvveti olmali */
static volatile uint8_t  rx_buf[RX_BUF_SIZE];
static volatile uint8_t  rx_head = 0;   /* ISR yazar  */
static volatile uint8_t  rx_tail = 0;   /* main okur  */
static volatile uint16_t led_ms  = 0;

/* ------------------------------------------------------------------ */
void __interrupt() isr(void)
{
    /* UART: gelen karakteri tampona koy */
    if (PIR1bits.RCIF) {
        uint8_t c = RCREG;
        if (RCSTAbits.OERR) {           /* tasma olduysa alicinin kilidini ac */
            RCSTAbits.CREN = 0;
            RCSTAbits.CREN = 1;
        }
        uint8_t next = (uint8_t)((rx_head + 1u) & (RX_BUF_SIZE - 1u));
        if (next != rx_tail) {          /* tampon doluysa karakter atilir */
            rx_buf[rx_head] = c;
            rx_head = next;
        }
    }

    /* Timer2: her 1 ms'de bir */
    if (PIR1bits.TMR2IF) {
        PIR1bits.TMR2IF = 0;
        if (++led_ms >= 500u) {         /* 500 ms yanik + 500 ms sonuk = 1 Hz */
            led_ms = 0;
            LED = !LED;
        }
    }
}

/* ------------------------------------------------------------------ */
static void io_init(void)
{
    ANSEL  = 0x00;                  /* butun pinler dijital (varsayilan analog!) */
    ANSELH = 0x00;

    PORTD  = 0x10;                  /* RD4 (MOT_EN) = 1 -> suruculer kapali */
    TRISD  = 0x00;                  /* RD0-RD3 STEP/DIR, RD4 EN, RD7 LED: cikis */

    TRISB  = 0xFF;                  /* RB0/RB1 limit, RB2/RB4 buton, RB6/RB7 ICSP */
    WPUB   = 0x14;                  /* sadece RB2 ve RB4 dahili pull-up */
    OPTION_REGbits.nRBPU = 0;       /* PORTB pull-up'larini ac */

    PORTC  = 0x00;
    TRISC  = 0xBB;                  /* RC2 servo cikis, RC6 TX cikis, RC7 RX giris */
}

static void uart_init(void)
{
    BAUDCTLbits.BRG16 = 0;
    SPBRGH = 0;
    SPBRG  = 129;                   /* 20 MHz / (16 x (129+1)) = 9615 baud, hata %0,16 */
    TXSTA  = 0x24;                  /* TXEN = 1, BRGH = 1, asenkron mod */
    RCSTA  = 0x90;                  /* SPEN = 1, CREN = 1 */
    PIE1bits.RCIE = 1;
}

static void timer2_init(void)
{
    /* Fosc/4 = 5 MHz; on bolucu 4 x (PR2+1 = 250) x son bolucu 5 = 5000 cevrim = 1 ms */
    PR2   = 249;
    T2CON = 0x25;                   /* TOUTPS = 1:5, TMR2ON = 1, T2CKPS = 1:4 */
    PIE1bits.TMR2IE = 1;
}

/* ------------------------------------------------------------------ */
static void uart_putc(char c)
{
    while (!PIR1bits.TXIF) { }      /* gonderim tamponu bosalana kadar bekle */
    TXREG = (uint8_t)c;
}

static void uart_puts(const char *s)
{
    while (*s) {
        uart_putc(*s++);
    }
}

static uint8_t uart_available(void)
{
    return (uint8_t)(rx_head != rx_tail);
}

static uint8_t uart_getc(void)
{
    uint8_t c = rx_buf[rx_tail];
    rx_tail = (uint8_t)((rx_tail + 1u) & (RX_BUF_SIZE - 1u));
    return c;
}

/* ------------------------------------------------------------------ */
void main(void)
{
    io_init();
    uart_init();
    timer2_init();

    INTCONbits.PEIE = 1;            /* cevre birimi kesmeleri (UART, Timer2) */
    INTCONbits.GIE  = 1;            /* genel kesme */

    uart_puts("XY Plotter hazir\r\n");

    while (1) {
        if (uart_available()) {
            uint8_t c = uart_getc();
            uart_putc((char)c);     /* echo */
            if (c == '\r') {
                uart_putc('\n');
            }
        }
    }
}