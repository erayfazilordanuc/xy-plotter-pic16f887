/* timebase.h - Timer2: 100 us'lik temel tik, 1 ms sayaci, LED, bekleme */
#ifndef TIMEBASE_H
#define TIMEBASE_H

void timebase_init(void);
void wait_ms(unsigned int16 n);

#endif
