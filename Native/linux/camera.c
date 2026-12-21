#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <linux/videodev2.h>

// A single producer owns the camera. Calls must be serialized.
static int fd = -1, pixels;
static uint8_t *buffer;

void CamStudioShutdown(void) {
    if (fd >= 0) close(fd);
    free(buffer);
    buffer = NULL;
    fd = -1;
    pixels = 0;
}

static bool fail(const char *stage) {
    perror(stage);
    CamStudioShutdown();
    return false;
}

bool CamStudioInitialize(int width, int height, int fps) {
    CamStudioShutdown();
    if (width <= 0 || height <= 0 || width % 2 || fps <= 0 ||
        width > INT_MAX / 3 / height) {
        errno = EINVAL;
        return fail("Invalid dimensions or fps");
    }
    const char *path = getenv("CAMSTUDIO_DEVICE");
    if (!path) path = "/dev/video42";
    fd = open(path, O_RDWR | O_CLOEXEC);
    if (fd < 0) return fail(path);
    struct v4l2_capability cap = {0};
    if (ioctl(fd, VIDIOC_QUERYCAP, &cap) < 0) return fail("VIDIOC_QUERYCAP");
    unsigned caps = cap.capabilities & V4L2_CAP_DEVICE_CAPS ?
                    cap.device_caps : cap.capabilities;
    if (!(caps & V4L2_CAP_VIDEO_OUTPUT) || !(caps & V4L2_CAP_READWRITE)) {
        errno = ENOTSUP;
        return fail("Expected an available V4L2 output device");
    }
    pixels = width * height;
    struct v4l2_format fmt = {.type = V4L2_BUF_TYPE_VIDEO_OUTPUT};
    struct v4l2_pix_format *p = &fmt.fmt.pix;
    p->width = width;
    p->height = height;
    p->pixelformat = V4L2_PIX_FMT_YUYV;
    p->field = V4L2_FIELD_NONE;
    p->colorspace = V4L2_COLORSPACE_SMPTE170M;
    p->bytesperline = width * 2;
    p->sizeimage = pixels * 2;
    if (ioctl(fd, VIDIOC_S_FMT, &fmt) < 0) return fail("VIDIOC_S_FMT");
    if (p->pixelformat != V4L2_PIX_FMT_YUYV || p->width != (unsigned)width ||
        p->height != (unsigned)height || p->bytesperline != (unsigned)width*2 ||
        p->sizeimage != (unsigned)pixels*2) {
        errno = ENOTSUP;
        return fail("Unexpected V4L2 format");
    }
    struct v4l2_streamparm rate = {.type = V4L2_BUF_TYPE_VIDEO_OUTPUT};
    rate.parm.output.timeperframe = (struct v4l2_fract){1, (unsigned)fps};
    if (ioctl(fd, VIDIOC_S_PARM, &rate) < 0)
        perror("VIDIOC_S_PARM (using device default)");
    buffer = malloc(pixels * 2);
    if (!buffer) return fail("malloc");
    return true;
}

// Packed BGR24 to limited-range BT.601 with chroma shared by each pair.
bool CamStudioWriteFrame(const uint8_t *data, int size) {
    if (fd < 0 || !data || size != pixels * 3) {
        errno = EINVAL;
        return false;
    }
    for (int i = 0; i < pixels; i += 2, data += 6) {
        int b = data[0]+data[3], g = data[1]+data[4], r = data[2]+data[5];
        uint8_t *out = buffer + i*2;
        out[0] = 16 + (66*data[2] + 129*data[1] + 25*data[0] + 128)/256;
        out[1] = (128*512 - 38*r - 74*g + 112*b + 256)/512;
        out[2] = 16 + (66*data[5] + 129*data[4] + 25*data[3] + 128)/256;
        out[3] = (128*512 + 112*r - 94*g - 18*b + 256)/512;
    }
    ssize_t n;
    do {
        n = write(fd, buffer, pixels * 2);
    } while (n < 0 && errno == EINTR);
    if (n == pixels * 2) return true;
    if (n >= 0) errno = EIO;
    return false;
}
