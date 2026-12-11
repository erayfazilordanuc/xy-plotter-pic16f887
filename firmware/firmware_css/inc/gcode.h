/* gcode.h - komut satiri: karakter toplama, G-code cozumleme ve calistirma */
#ifndef GCODE_H
#define GCODE_H

/* gcode_load_preset() icin hazir komutlar */
#define CMD_HOME  1                 /* G28 */
#define CMD_PEN   2                 /* kalem asagidaysa M5, yukaridaysa M3 */
#define CMD_DEMO  3                 /* M800 */

/* gcode_execute() #inline oldugu icin burada bildirilmiyor (main cagirir) */
#separate
int1 gcode_input(char c);
int1 gcode_load_preset(unsigned int8 id);

#endif
