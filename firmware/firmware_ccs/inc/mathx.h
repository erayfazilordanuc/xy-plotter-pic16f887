/* mathx.h - 32 bit carpma/bolme yardimcilari */
#ifndef MATHX_H
#define MATHX_H

/* #separate: tanimdakiyle ayni olmali (CCS bunu ister) */
#separate
signed int32 mul32(signed int32 a, signed int32 b);
#separate
signed int32 div32(signed int32 num, signed int32 den);
#separate
signed int32 mac2(signed int16 x1, signed int16 y1, signed int16 x2, signed int16 y2);
#separate
signed int16 mq14(signed int16 x1, signed int16 y1, signed int16 x2, signed int16 y2);
#separate
unsigned int8 out_of(signed int32 v, signed int32 lim);

#endif
