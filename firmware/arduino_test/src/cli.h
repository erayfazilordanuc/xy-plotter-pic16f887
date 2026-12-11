/*
 * cli.h - seri terminal komut satırı: satır toplama, kelimelere bölme, sayı okuma.
 */
#pragma once
#include <Arduino.h>

constexpr uint8_t CLI_MAX_ARGS = 6;

/* Bir komutun işleyicisi. argv[0] komutun adıdır. Başarılıysa true döndürür
   (ana döngü "ok" yazar); hatada nedenini cli_error ile yazıp false döndürür. */
typedef bool (*CommandFn)(uint8_t argc, char** argv);

struct Command {
  const char* name;
  CommandFn fn;
  const char* usage;      /* "move <x|y> <mm> [mm/s]" */
  const char* help;       /* kısa açıklama */
};

/* Seri porttan karakter topla. Tam bir satır gelince kelimelere böler ve
   true döndürür. */
bool cli_read_line(uint8_t* argc, char** argv);

bool cli_float(const char* text, float* out);   /* "12.5" -> 12.5, hatalıysa false */
bool cli_long(const char* text, long* out);
bool cli_error(const __FlashStringHelper* msg); /* "ERR <msg>" yazar, false döndürür */
