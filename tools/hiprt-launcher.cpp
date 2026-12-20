// Per-user Windows entry point. Keep the bundled DLLs off the global search path.
// Pass the original command line, standard streams, working directory and exit code
// through unchanged, including when a client starts ba.exe directly for stdio MCP.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdio>
#include <string>

int wmain() {
    wchar_t local[32768];
    const DWORD length = GetEnvironmentVariableW(L"LOCALAPPDATA", local, _countof(local));
    if (!length || length >= _countof(local)) {
        std::fputs("ba: missing or invalid LOCALAPPDATA\n", stderr);
        return 1;
    }
    std::wstring exe(local);
    exe += L"\\Programs\\Baku-HIPRT\\bin\\ba.exe";
    if (!GetEnvironmentVariableW(L"BAKU_HIPRT", nullptr, 0))
        SetEnvironmentVariableW(L"BAKU_HIPRT", L"1");

    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION child{};
    std::wstring args(GetCommandLineW());
    if (!CreateProcessW(exe.c_str(), args.data(), nullptr, nullptr, TRUE, 0, nullptr,
                        nullptr, &startup, &child)) {
        const auto error = GetLastError();
        std::fwprintf(stderr, L"ba: cannot start %ls (Windows error %lu)\n", exe.c_str(), error);
        return 1;
    }
    CloseHandle(child.hThread);
    DWORD status = 1;
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess, &status);
    CloseHandle(child.hProcess);
    return static_cast<int>(status);
}
