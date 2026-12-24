/* ui.h - kullanici arayuzu: 2 buton ve durum LED'i */
#ifndef UI_H
#define UI_H

#define BTN_HOME   0                /* BTN1, RB2 */
#define BTN_PEN    1                /* BTN2, RB4 */

#define BTN_NONE   0                /* btn_take() donus degerleri */
#define BTN_SHORT  1                /* kisa basis (birakinca) */
#define BTN_LONG   2                /* 1 s basili tutma */

/* ui_isr_ms() #inline oldugu icin burada bildirilmiyor; timebase.c cagirir */
unsigned int8 btn_take(unsigned int8 i);    /* olay varsa dondurur ve siler */
void          ui_set_error(int1 on);

#endif
