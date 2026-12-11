/* servo.h - SG90 ile kalem kaldirma: Timer1 + CCP1 */
#ifndef SERVO_H
#define SERVO_H

void servo_init(void);
void servo_set_us(unsigned int16 pulse_us);
/* #separate: tanimdakiyle ayni olmali (CCS bunu ister) */
#separate
void servo_set_deg(unsigned int8 deg);      /* 0..180 -> 1,0..2,0 ms */
#separate
void pen_set(int1 down);

#endif
