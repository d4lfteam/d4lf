import ctypes
from functools import cache, partial
from itertools import count
from threading import RLock
from time import monotonic
from typing import TYPE_CHECKING
from weakref import finalize

import numpy as np
from win32event import WAIT_OBJECT_0, CreateEvent, WaitForSingleObject
from win32more.Windows.Win32.Graphics.Direct3D import D3D_DRIVER_TYPE_UNKNOWN
from win32more.Windows.Win32.Graphics.Direct3D11 import (
    D3D11_BOX,
    D3D11_CPU_ACCESS_READ,
    D3D11_MAP_READ,
    D3D11_MAPPED_SUBRESOURCE,
    D3D11_SDK_VERSION,
    D3D11_TEXTURE2D_DESC,
    D3D11_USAGE_DEFAULT,
    D3D11_USAGE_STAGING,
    D3D11CreateDevice,
    ID3D11Device,
    ID3D11DeviceContext,
    ID3D11Resource,
    ID3D11Texture2D,
)
from win32more.Windows.Win32.Graphics.Dxgi import (
    DXGI_ERROR_NOT_FOUND,
    DXGI_ERROR_WAIT_TIMEOUT,
    DXGI_OUTDUPL_FRAME_INFO,
    DXGI_OUTPUT_DESC,
    CreateDXGIFactory1,
    IDXGIAdapter,
    IDXGIDevice2,
    IDXGIFactory,
    IDXGIFactory1,
    IDXGIOutput,
    IDXGIOutput1,
    IDXGIOutputDuplication,
    IDXGIResource,
)
from win32more.Windows.Win32.Graphics.Dxgi.Common import (
    DXGI_FORMAT_B8G8R8A8_UNORM,
    DXGI_MODE_ROTATION,
    DXGI_MODE_ROTATION_ROTATE90,
    DXGI_MODE_ROTATION_ROTATE180,
    DXGI_MODE_ROTATION_ROTATE270,
    DXGI_SAMPLE_DESC,
)

from src.perception.roi import intersect

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.perception.roi import Rectangle

    from .core import WindowROI

MAX_IDLE_TEXTURES = 4
DIRECT_READ_FRACTION = 0.01


def _check(hr: int) -> None:
    if hr < 0:
        raise ctypes.WinError(hr)


class Desktop:
    def __init__(self) -> None:
        factory = IDXGIFactory(own=True)
        _check(CreateDXGIFactory1(IDXGIFactory._iid_, factory))
        self.factory = factory.as_(IDXGIFactory1)
        self.displays: list[_Display] = []
        for i in count():
            adapter = IDXGIAdapter(own=True)
            hr = factory.EnumAdapters(i, adapter)
            if hr == DXGI_ERROR_NOT_FOUND:
                break
            _check(hr)
            device = cache(partial(_Readback, adapter))
            for j in count():
                output = IDXGIOutput(own=True)
                hr = adapter.EnumOutputs(j, output)
                if hr == DXGI_ERROR_NOT_FOUND:
                    break
                _check(hr)
                desc = DXGI_OUTPUT_DESC()
                _check(output.GetDesc(desc))
                if desc.AttachedToDesktop:
                    self.displays.append(_Display(device, output, desc))

    def prepare(self, roi: WindowROI) -> None:
        for display in self.displays:
            if intersect(display.bounds, _rect(roi)):
                display.prepare()

    def suspend(self) -> None:
        for display in self.displays:
            display.suspend()

    def grab(self, roi: WindowROI) -> np.ndarray:
        if not self.factory.IsCurrent():
            msg = "Display configuration changed"
            raise OSError(msg)
        region = _rect(roi)
        left, top, width, height = region
        combined = None
        for display in self.displays:
            part = intersect(region, display.bounds)
            if part is None:
                continue
            pixels = display.grab(part)
            if part == region:
                return pixels
            # Only a window crossing a display edge needs a composite buffer.
            if combined is None:
                combined = np.zeros((height, width, 4), np.uint8)
            x, y, w, h = part
            combined[y - top : y - top + h, x - left : x - left + w] = pixels
        if combined is None:
            msg = "Capture region is outside the desktop"
            raise OSError(msg)
        combined.flags.writeable = False
        return combined


def _rect(roi: WindowROI) -> Rectangle:
    return roi["left"], roi["top"], roi["width"], roi["height"]


class _Readback:
    def __init__(self, adapter: IDXGIAdapter) -> None:
        self.device = ID3D11Device(own=True)
        self.context = ID3D11DeviceContext(own=True)
        _check(
            D3D11CreateDevice(
                adapter, D3D_DRIVER_TYPE_UNKNOWN, None, 0, None, 0, D3D11_SDK_VERSION, self.device, None, self.context
            )
        )
        self.fence = self.device.as_(IDXGIDevice2)
        self.ready = CreateEvent(None, 0, 0, None)
        self.lock = RLock()
        self.idle: dict[tuple[int, int], ID3D11Texture2D] = {}

    def texture(self, width: int, height: int, *, staging: bool) -> ID3D11Texture2D:
        desc = D3D11_TEXTURE2D_DESC(
            Width=width,
            Height=height,
            MipLevels=1,
            ArraySize=1,
            Format=DXGI_FORMAT_B8G8R8A8_UNORM,
            SampleDesc=DXGI_SAMPLE_DESC(1, 0),
            Usage=D3D11_USAGE_STAGING if staging else D3D11_USAGE_DEFAULT,
            CPUAccessFlags=D3D11_CPU_ACCESS_READ if staging else 0,
        )
        texture = ID3D11Texture2D(own=True)
        _check(self.device.CreateTexture2D(desc, None, texture))
        return texture

    def read(self, source: ID3D11Texture2D, x: int, y: int, width: int, height: int) -> np.ndarray:
        size = (width, height)
        target = self.idle.pop(size, None)
        if target is None:
            target = self.texture(width, height, staging=True)
        box = D3D11_BOX(x, y, 0, x + width, y + height, 1)
        self.context.CopySubresourceRegion(target, 0, 0, 0, 0, source, 0, box)
        # Blocking Map can spin on the CPU while the game is using the GPU.
        _check(self.fence.EnqueueSetEvent(int(self.ready)))
        if WaitForSingleObject(self.ready, 250) != WAIT_OBJECT_0:
            raise TimeoutError
        mapped = D3D11_MAPPED_SUBRESOURCE()
        _check(self.context.Map(target, 0, D3D11_MAP_READ, 0, mapped))
        pitch = int(mapped.RowPitch)
        buffer = (ctypes.c_ubyte * (pitch * height)).from_address(int(mapped.pData))
        # NumPy views retain this buffer, even after the worker switches displays.
        finalize(buffer, self._recycle, size, target)
        return np.ndarray((height, width, 4), np.uint8, memoryview(buffer).toreadonly(), strides=(pitch, 4, 1))

    def _recycle(self, size: tuple[int, int], target: ID3D11Texture2D) -> None:
        # A consumer can drop the last view on another thread.
        with self.lock:
            self.context.Unmap(target, 0)
            self.idle[size] = target
            if len(self.idle) > MAX_IDLE_TEXTURES:
                del self.idle[next(iter(self.idle))]


def _bounds(desc: DXGI_OUTPUT_DESC) -> Rectangle:
    rect = desc.DesktopCoordinates
    x, y = int(rect.left), int(rect.top)
    return x, y, int(rect.right) - x, int(rect.bottom) - y


class _Display:
    def __init__(self, device: Callable[[], _Readback], output: IDXGIOutput, desc: DXGI_OUTPUT_DESC) -> None:
        self._device = device
        self.output = output.as_(IDXGIOutput1)
        self.bounds = _bounds(desc)
        self.rotation = desc.Rotation
        self.readback: _Readback | None = None
        self.duplication: IDXGIOutputDuplication | None = None
        self.snapshot: ID3D11Texture2D | None = None
        self._mapped: tuple[Rectangle, np.ndarray] | None = None

    def prepare(self) -> _Readback:
        if self.readback is None:
            self.readback = self._device()
        return self.readback

    def suspend(self) -> None:
        self.duplication = None
        self._mapped = None
        self.snapshot = None
        if self.readback is not None:
            with self.readback.lock:
                self.readback.idle.clear()

    def grab(self, region: Rectangle) -> np.ndarray:
        readback = self.prepare()
        with readback.lock:
            self._update(readback, region)
            if self._mapped is not None:
                bounds, image = self._mapped
                if intersect(bounds, region) == region:
                    x, y, width, height = region
                    dx, dy = x - bounds[0], y - bounds[1]
                    return image[dy : dy + height, dx : dx + width]
            if self.snapshot is None:
                msg = "No desktop image covering the requested region"
                raise TimeoutError(msg)
            image = self._read_region(readback, self.snapshot, region)
            self._mapped = region, image
            return image

    def _read_region(self, readback: _Readback, texture: ID3D11Texture2D, region: Rectangle) -> np.ndarray:
        x, y, width, height = region
        left, top, w, h = self.bounds
        rect, turns = _texture_region((x - left, y - top, width, height), w, h, self.rotation)
        image = readback.read(texture, *rect)
        if turns:
            image = np.ascontiguousarray(np.rot90(image, turns))
            image.flags.writeable = False
        return image

    def _update(self, readback: _Readback, region: Rectangle) -> None:
        if self.duplication is None:
            # A mode change during idle cannot invalidate a session we already released.
            desc = DXGI_OUTPUT_DESC()
            _check(self.output.GetDesc(desc))
            if not desc.AttachedToDesktop or self.bounds != _bounds(desc) or self.rotation != desc.Rotation:
                msg = "Display geometry changed"
                raise OSError(msg)
            self.duplication = IDXGIOutputDuplication(own=True)
            _check(self.output.DuplicateOutput(readback.device, self.duplication))
        # A previous direct read only covers its own rectangle. Wait for a present when leaving it.
        need_frame = self.snapshot is None and (self._mapped is None or intersect(self._mapped[0], region) != region)
        deadline = monotonic() + 0.05
        while True:
            frame = IDXGIResource(own=True)
            info = DXGI_OUTDUPL_FRAME_INFO()
            timeout = max(0, round((deadline - monotonic()) * 1000)) if need_frame else 0
            hr = self.duplication.AcquireNextFrame(timeout, info, frame)
            if hr == DXGI_ERROR_WAIT_TIMEOUT:
                return
            _check(hr)
            try:
                # Multiple pointer notifications can precede the first real desktop image.
                if not info.LastPresentTime:
                    if need_frame and monotonic() < deadline:
                        continue
                    return
                _, _, w, h = self.bounds
                self._mapped = None
                if region[2] * region[3] <= w * h * DIRECT_READ_FRACTION:
                    # The acquired texture is valid only until ReleaseFrame.
                    self.snapshot = None
                    image = self._read_region(readback, frame.as_(ID3D11Texture2D), region)
                    self._mapped = region, image
                    return
                if self.snapshot is None:
                    if self.rotation in (DXGI_MODE_ROTATION_ROTATE90, DXGI_MODE_ROTATION_ROTATE270):
                        w, h = h, w
                    self.snapshot = readback.texture(w, h, staging=False)
                readback.context.CopyResource(self.snapshot, frame.as_(ID3D11Resource))
                return
            finally:
                _check(self.duplication.ReleaseFrame())


def _texture_region(rect: Rectangle, width: int, height: int, rotation: DXGI_MODE_ROTATION) -> tuple[Rectangle, int]:
    # DXGI returns an unrotated surface. Transform the requested box before readback.
    x, y, w, h = rect
    if rotation == DXGI_MODE_ROTATION_ROTATE90:
        return (y, width - x - w, h, w), -1
    if rotation == DXGI_MODE_ROTATION_ROTATE180:
        return (width - x - w, height - y - h, w, h), 2
    if rotation == DXGI_MODE_ROTATION_ROTATE270:
        return (height - y - h, x, h, w), 1
    return rect, 0
