/* uart.h - UART alimi: kesme + halka tampon */
#ifndef UART_H
#define UART_H

void  uart_init(void);
int1  rx_available(void);
char  rx_get(void);

#endif
