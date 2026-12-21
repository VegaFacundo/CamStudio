#include <libswscale/swscale.h>

// Only the preview thread owns this context. The camera keeps the original frame.
struct SwsContext *PreviewCreate(int width, int height, int w, int h) {
    return sws_getContext(width, height, AV_PIX_FMT_BGR24,
                          w, h, AV_PIX_FMT_RGB24, SWS_AREA, NULL, NULL, NULL);
}

int PreviewScale(struct SwsContext *ctx, const uint8_t *bgr, int stride,
                 int height, uint8_t *rgb, int preview_stride) {
    const uint8_t *src[4] = {bgr};
    uint8_t *dst[4] = {rgb};
    int src_stride[4] = {stride}, dst_stride[4] = {preview_stride};
    return sws_scale(ctx, src, src_stride, 0, height, dst, dst_stride);
}

void PreviewFree(struct SwsContext *ctx) {
    sws_freeContext(ctx);
}
