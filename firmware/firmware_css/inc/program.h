/* program.h - ROM'da sakli hazir cizim (demo) */
#ifndef PROGRAM_H
#define PROGRAM_H

/* #separate: tanimdakiyle ayni olmali (CCS bunu ister) */
#separate
void demo_start(void);
void demo_stop(void);
int1 demo_load_next(void);          /* siradaki satiri line[]'a yazar */

#endif
