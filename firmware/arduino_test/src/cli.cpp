/*
 * cli.cpp - seri terminal komut satırı.
 */
#include "cli.h"
#include <stdlib.h>

static char line[64];
static uint8_t len = 0;

bool cli_read_line(uint8_t* argc, char** argv) {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r' || c == '\n') {
      if (len == 0) continue;            /* "\r\n" ya da boş satır */
      line[len] = 0;
      len = 0;
      /* Kelimelere böl (yerinde: boşluklar 0 yapılır) */
      *argc = 0;
      char* p = line;
      while (*p && *argc < CLI_MAX_ARGS) {
        while (*p == ' ') *p++ = 0;
        if (!*p) break;
        argv[(*argc)++] = p;
        while (*p && *p != ' ') p++;
      }
      return *argc > 0;
    }
    if (c == 0x08 || c == 0x7F) {        /* geri silme */
      if (len) len--;
    } else if (c >= 0x20 && c <= 0x7E && len < sizeof(line) - 1) {
      line[len++] = (c >= 'A' && c <= 'Z') ? c + 32 : c;   /* küçük harfe çevir */
    }
  }
  return false;
}

bool cli_float(const char* text, float* out) {
  if (text == nullptr) return false;
  char* end;
  double v = strtod(text, &end);
  if (end == text || *end != 0) return false;
  *out = (float)v;
  return true;
}

bool cli_long(const char* text, long* out) {
  if (text == nullptr) return false;
  char* end;
  long v = strtol(text, &end, 10);
  if (end == text || *end != 0) return false;
  *out = v;
  return true;
}

bool cli_error(const __FlashStringHelper* msg) {
  Serial.print(F("ERR "));
  Serial.println(msg);
  return false;
}
