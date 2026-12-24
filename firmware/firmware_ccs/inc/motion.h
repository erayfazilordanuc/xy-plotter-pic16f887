/* motion.h - eksen hareketi: Bresenham, hiz (faz biriktirici), sifirlama */
#ifndef MOTION_H
#define MOTION_H

void           motion_init(void);

/* #separate: src/'deki tanimda #separate varsa, CCS bildirimde de ister;
   yoksa ikisini farkli (asiri yuklenmis) fonksiyon sayar. */
/* move_to / run_motion bayraklari */
#define RAMP_UP   1                 /* durgun hizdan hizlanarak basla */
#define RAMP_DN   2                 /* sona dogru yavaslayarak dur */

#separate
unsigned int16 move_to(signed int32 tx, signed int32 ty, unsigned int16 f,
                       unsigned int8 flags);   /* sure (ms) dondurur */
#ifdef ARC_ENABLE
#separate
unsigned int8  arc_to(signed int32 tx, signed int32 ty, signed int32 ci, signed int32 cj,
                      int1 ccw, unsigned int16 f);  /* 0 tamam, 1 parametre, 2 sinir */
#endif
#separate
unsigned int8  home_axis(char axis, unsigned int8 lim);   /* 1 basarili, 0 hata */

void           motors_enable(int1 on);

signed int32   pos_x_get(void);
signed int32   pos_y_get(void);
void           pos_set(signed int32 x, signed int32 y);

#endif
