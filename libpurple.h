#ifndef LIBPURPLE_C_H
#define LIBPURPLE_C_H

#include <stdint.h>

#define PURPLE_IMC_MAGIC "IMC1"
#define PURPLE_IMC_HEADER 12
#define PURPLE_IMC_PAL 1024

typedef struct {
    uint16_t width;
    uint16_t height;
    uint8_t bpp;
    uint8_t flags;
    uint16_t colors;
    uint32_t palette[256];
    uint8_t *pixels;
} purple_imc;

typedef struct {
    int present;
    int buttons;
    int has_wheel;
} purple_mouse_info;

typedef struct {
    int x;
    int y;
    uint8_t buttons;
    int moved;
} purple_mouse_state;

int purple_imc_decode(const uint8_t *data, purple_imc *out);
int purple_imc_encode(const purple_imc *im, uint8_t *out, uint32_t capacity);
void purple_enhance(purple_imc *im, int preserve_white);

purple_mouse_info purple_mouse_detect(void);
void purple_mouse_init(void);
void purple_mouse_poll(purple_mouse_state *st);
int purple_usb_detect(void);

#endif
