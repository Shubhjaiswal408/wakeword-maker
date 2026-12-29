#pragma once
#include <stdint.h>
uint32_t readLines(const uint8_t *p, int lines);
void microInstructions();
void microFlash(const uint8_t *flash, const char *what);
void microPreload(const uint8_t *flash);
void microAutoload(const uint8_t *flash);
