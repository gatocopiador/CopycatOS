#include "libpurple.h"

static inline uint8_t io_inb(uint16_t port) {
    uint8_t v;
    __asm__ volatile ("inb %%dx, %%al" : "=a"(v) : "d"(port));
    return v;
}
static inline void io_outb(uint16_t port, uint8_t v) {
    __asm__ volatile ("outb %%al, %%dx" :: "a"(v), "d"(port));
}
static inline uint16_t rd_u16(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}
static inline void wr_u16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xff);
    p[1] = (uint8_t)(v >> 8);
}
static inline uint8_t clamp8(int v) {
    return v < 0 ? 0 : (v > 255 ? 255 : (uint8_t)v);
}

int purple_imc_decode(const uint8_t *data, purple_imc *out) {
    if (data[0] != 'I' || data[1] != 'M' || data[2] != 'C' || data[3] != '1')
        return 0;
    out->width = rd_u16(data + 4);
    out->height = rd_u16(data + 6);
    out->bpp = data[8];
    out->flags = data[9];
    out->colors = rd_u16(data + 10);
    if (out->bpp != 8) return 0;
    for (int i = 0; i < 256; i++) {
        const uint8_t *p = data + PURPLE_IMC_HEADER + i * 4;
        out->palette[i] = (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
                          ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
    }
    out->pixels = (uint8_t *)(data + PURPLE_IMC_HEADER + PURPLE_IMC_PAL);
    return 1;
}

int purple_imc_encode(const purple_imc *im, uint8_t *out, uint32_t capacity) {
    uint32_t need = PURPLE_IMC_HEADER + PURPLE_IMC_PAL + (uint32_t)im->width * im->height;
    if (need > capacity) return 0;
    out[0] = 'I'; out[1] = 'M'; out[2] = 'C'; out[3] = '1';
    wr_u16(out + 4, im->width);
    wr_u16(out + 6, im->height);
    out[8] = 8;
    out[9] = im->flags;
    wr_u16(out + 10, im->colors);
    for (int i = 0; i < 256; i++) {
        uint32_t c = im->palette[i];
        uint8_t *p = out + PURPLE_IMC_HEADER + i * 4;
        p[0] = (uint8_t)(c & 0xff);
        p[1] = (uint8_t)((c >> 8) & 0xff);
        p[2] = (uint8_t)((c >> 16) & 0xff);
        p[3] = (uint8_t)((c >> 24) & 0xff);
    }
    uint32_t off = PURPLE_IMC_HEADER + PURPLE_IMC_PAL;
    uint32_t n = (uint32_t)im->width * im->height;
    for (uint32_t i = 0; i < n; i++) out[off + i] = im->pixels[i];
    return (int)need;
}

void purple_enhance(purple_imc *im, int preserve_white) {
    for (int i = 0; i < 256; i++) {
        uint32_t c = im->palette[i];
        int r = (int)(c & 0xff), g = (int)((c >> 8) & 0xff);
        int b = (int)((c >> 16) & 0xff), a = (int)((c >> 24) & 0xff);
        if (a == 0) continue;
        int maxc = r > g ? (r > b ? r : b) : (g > b ? g : b);
        int minc = r < g ? (r < b ? r : b) : (g < b ? g : b);
        int chroma = maxc - minc;
        if (preserve_white && chroma <= 8) continue;
        int boost = preserve_white ? 112 : 100;
        r = clamp8((r - 128) * boost / 100 + 128);
        g = clamp8((g - 128) * boost / 100 + 128);
        b = clamp8((b - 128) * boost / 100 + 128);
        if (preserve_white && (r > 235 && g > 235 && b > 235)) {
            r = g = b = 255;
        }
        im->palette[i] = (uint32_t)r | ((uint32_t)g << 8) |
                         ((uint32_t)b << 16) | ((uint32_t)a << 24);
    }
}

static void ps2_wait_write(void) {
    for (int i = 0; i < 100000; i++)
        if ((io_inb(0x64) & 2) == 0) return;
}
static void ps2_wait_read(void) {
    for (int i = 0; i < 100000; i++)
        if (io_inb(0x64) & 1) return;
}
static uint8_t ps2_read(void) {
    ps2_wait_read();
    return io_inb(0x60);
}
static void ps2_write(uint8_t v) {
    ps2_wait_write();
    io_outb(0x64, 0xd4);
    ps2_wait_write();
    io_outb(0x60, v);
}

purple_mouse_info purple_mouse_detect(void) {
    purple_mouse_info info = {0, 2, 0};
    ps2_wait_write();
    io_outb(0x64, 0xa8);
    ps2_wait_write();
    io_outb(0x64, 0x20);
    uint8_t cfg = ps2_read();
    cfg |= 2;
    ps2_wait_write();
    io_outb(0x64, 0x60);
    ps2_wait_write();
    io_outb(0x60, cfg);
    ps2_write(0xf6);
    (void)ps2_read();
    ps2_write(0xf2);
    uint8_t id = ps2_read();
    if (id == 3 || id == 4) {
        info.buttons = 3;
        info.has_wheel = (id == 4);
        info.present = 1;
    } else {
        info.present = 1;
    }
    ps2_write(0xf4);
    (void)ps2_read();
    return info;
}

void purple_mouse_init(void) {
    (void)purple_mouse_detect();
}

void purple_mouse_poll(purple_mouse_state *st) {
    static uint8_t pkt[3];
    static int phase = 0;
    st->moved = 0;
    while ((io_inb(0x64) & 0x21) == 0x21) {
        uint8_t b = io_inb(0x60);
        if (phase == 0) {
            if (!(b & 0x08)) continue;
            pkt[0] = b;
            phase = 1;
        } else if (phase == 1) {
            pkt[1] = b;
            phase = 2;
        } else {
            pkt[2] = b;
            phase = 0;
            if (pkt[0] & 0xc0) continue;
            st->buttons = pkt[0] & 0x07;
            int dx = (int8_t)pkt[1], dy = (int8_t)pkt[2];
            if (dx || dy) st->moved = 1;
            st->x += dx;
            st->y -= dy;
            if (st->x < 0) st->x = 0;
            if (st->x > 319) st->x = 319;
            if (st->y < 0) st->y = 0;
            if (st->y > 199) st->y = 199;
        }
    }
}

int purple_usb_detect(void) {
    for (uint32_t dev = 0; dev < 32; dev++) {
        io_outb(0xcf8, 0x80000000u | (dev << 11));
        uint32_t cls = io_inb(0xcfc + 2) | ((uint32_t)io_inb(0xcfc + 3) << 8);
        if ((cls & 0xff00) == 0x0c00) {
            uint32_t ven = (uint32_t)io_inb(0xcfc) | ((uint32_t)io_inb(0xcfc + 1) << 8);
            if (ven && ven != 0xffff) return 1;
        }
    }
    return 0;
}
