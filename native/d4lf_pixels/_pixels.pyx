import cython
import numpy as np
from libc.stdint cimport uint8_t, int32_t, uint32_t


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
