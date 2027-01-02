import cython
import numpy as np
from libc.stdint cimport uint8_t, int32_t, uint32_t
from libc.math cimport nearbyint
from libc.string cimport memcmp


@cython.boundscheck(False)
@cython.wraparound(False)
def brightness(const uint8_t[:, :, :] image, const int32_t[:, :] boxes):
    cdef Py_ssize_t i, x, y, left, top, width, height
    cdef uint32_t total
    cdef uint8_t peak, value
    cdef const uint8_t *pixel
    cdef Py_ssize_t step = image.strides[1]
    if image.shape[2] < 3 or image.strides[2] != 1 or boxes.shape[1] != 4:
        raise ValueError("Expected BGR(A) pixels and xywh rectangles")
    result = np.empty((boxes.shape[0], 2), dtype=np.uint32)
    cdef uint32_t[:, :] stats = result
    for i in range(boxes.shape[0]):
        left, top = boxes[i, 0], boxes[i, 1]
        width, height = boxes[i, 2], boxes[i, 3]
        if (min(left, top) < 0 or min(width, height) <= 0 or
                left + width > image.shape[1] or top + height > image.shape[0] or
                width * height > 0xffffffff // 255):
            raise ValueError("Invalid slot interior")
        total = peak = 0
        # The HSV value channel is the maximum of B, G and R.
        for y in range(top, top + height):
            for x in range(width):
                pixel = &image[y, left, 0] + x * step
                value = max(pixel[0], pixel[1], pixel[2])
                total += value
                peak = max(peak, value)
        stats[i, 0] = total
        stats[i, 1] = peak
    return result


@cython.boundscheck(False)
@cython.wraparound(False)
def red_counts(const uint8_t[:, :, :] image, int count, int threshold):
    cdef Py_ssize_t h = image.shape[0], w = image.shape[1]
    cdef Py_ssize_t i, x, y, left = 0, right
    cdef uint32_t hits
    if image.shape[2] < 3 or count <= 0 or count > w or h * w > 0xffffffff:
        raise ValueError("Invalid tab strip")
    result = np.empty(count, dtype=np.uint32)
    cdef uint32_t[:] counts = result
    for i in range(count):
        right = left + w // count + (i < w % count)
        hits = 0
        for y in range(h):
            for x in range(left, right):
                hits += <int>image[y, x, 2] - <int>image[y, x, 0] > threshold
        counts[i] = hits
        left = right
    return result


@cython.boundscheck(False)
@cython.wraparound(False)
def same_pixels(const uint8_t[:, :, :] a, const uint8_t[:, :, :] b):
    cdef Py_ssize_t y, channels = a.shape[2], row_bytes = a.shape[1] * channels
    if a.shape[0] != b.shape[0] or a.shape[1] != b.shape[1] or channels != b.shape[2]:
        return False
    if a.strides[2] != 1 or b.strides[2] != 1 or a.strides[1] != channels or b.strides[1] != channels:
        raise ValueError("Expected packed pixels within each row")
    if row_bytes == 0 or a.shape[0] == 0:
        return True
    if &a[0, 0, 0] == &b[0, 0, 0] and a.strides[0] == b.strides[0]:
        return True
    for y in range(a.shape[0]):
        if memcmp(&a[y, 0, 0], &b[y, 0, 0], row_bytes) != 0:
            return False
    return True


@cython.boundscheck(False)
@cython.wraparound(False)
cdef inline int spread(const uint8_t[:, :] panel, Py_ssize_t y, Py_ssize_t step) noexcept:
    cdef int i, low = 255, high = 0, value
    for i in range(4, 12):
        value = panel[y, i * step]
        low = min(low, value)
        high = max(high, value)
    return high - low


@cython.boundscheck(False)
@cython.wraparound(False)
cdef inline int row_contrast(const uint8_t[:, :] panel, Py_ssize_t y, Py_ssize_t step,
                             Py_ssize_t gap, int threshold) noexcept:
    cdef Py_ssize_t x
    cdef int i, contrast, total = 0
    for i in range(4, 12):
        x = i * step
        contrast = max(0, <int>panel[y, x] - max(panel[y - gap, x], panel[y + gap, x]))
        if contrast <= threshold:
            return 0
        total += contrast
    # Match the nearest-even rounding of OpenCV's uint8 REDUCE_AVG.
    return <int>nearbyint(total / 8.0)


@cython.boundscheck(False)
@cython.wraparound(False)
def divider(const uint8_t[:, :] panel, Py_ssize_t step, int min_contrast, int min_mean):
    cdef Py_ssize_t y, x, line, gap = max(2, step // 5)
    cdef int i, mean, peak
    cdef Py_ssize_t right = 0
    cdef double brightness = 0
    if step <= 0 or step > panel.shape[1] // 25:
        raise ValueError("Invalid divider sampling step")
    for line in range(gap, panel.shape[0] - gap):
        peak = row_contrast(panel, line, step, gap, min_contrast)
        # Text is uneven along its row. Preserve uint8 arithmetic for the spread threshold.
        if peak > min_mean and spread(panel, line, step) < <uint8_t>(2 * peak):
            break
    else:
        return None

    # Only the start of the band needs eight strong samples. Rank the rest by mean alone.
    for y in range(line + 1, min(line + gap, panel.shape[0] - gap)):
        mean = row_contrast(panel, y, step, gap, -1)
        if mean > peak:
            peak = mean
            line = y
    if max(spread(panel, line - gap, step), spread(panel, line + gap, step)) > peak / 2.0:
        return None
    for i in range(4, 12):
        brightness += panel[line, i * step]
    brightness /= 8.0
    # Grid lines continue past the midpoint. The header divider does not.
    for x in range(18 * step, 25 * step):
        right += panel[line, x]
    if brightness - right / (7.0 * step) < peak / 2.0:
        return None
    return line, brightness
