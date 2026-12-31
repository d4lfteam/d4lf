#include "saapi.h"

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

namespace {
HANDLE pipeHandle = INVALID_HANDLE_VALUE;
SRWLOCK pipeLock = SRWLOCK_INIT;

void ClosePipe() {
    if (pipeHandle != INVALID_HANDLE_VALUE) {
        CloseHandle(pipeHandle);
        pipeHandle = INVALID_HANDLE_VALUE;
    }
}

bool SendText(const wchar_t* text, DWORD size) {
    for (int attempt = 0; attempt < 2; ++attempt) {
        if (pipeHandle == INVALID_HANDLE_VALUE) {
            pipeHandle = CreateFileW(LR"(\\.\pipe\d4lf-utf16)", GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
            if (pipeHandle == INVALID_HANDLE_VALUE) return false;
        }
        DWORD written = 0;
        if (WriteFile(pipeHandle, text, size, &written, nullptr)) return written == size;
        ClosePipe();
    }
    return false;
}
}  // namespace

BOOL APIENTRY DllMain(HMODULE, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_DETACH) ClosePipe();
    return TRUE;
}

extern "C" bool SA_SayW(const wchar_t* str) {
    if (!str) return false;
    const DWORD size = static_cast<DWORD>(lstrlenW(str) * sizeof(wchar_t));
    if (!size) return true;
    AcquireSRWLockExclusive(&pipeLock);
    const bool sent = SendText(str, size);
    ReleaseSRWLockExclusive(&pipeLock);
    return sent;
}

extern "C" bool SA_BrlShowTextW(const wchar_t* str) { return true; }

extern "C" bool SA_IsRunning() { return true; }

extern "C" bool SA_StopAudio() { return true; }
