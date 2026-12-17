/* SPDX-License-Identifier: GPL-3.0-or-later
 * The GUI and device logic live in mmc.py. Here we only prepare its environment.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <strsafe.h>
#include <wchar.h>

#ifdef HAVE_VERSION_GEN_H
#include "version_gen.h"
#endif
#ifndef MMC_VERSION
#define MMC_VERSION "0.9.7-dev"
#endif

#define CAP 32768
static wchar_t app[CAP], python[CAP], command[CAP], local[CAP], log_path[CAP];
static HANDLE log_file = INVALID_HANDLE_VALUE;

static BOOL has_flag(const char *args, const char *flag) {
    if (!args)
        return FALSE;
    int n = lstrlenA(flag);
    const char *p = args;
    while (*p) {
        while (*p == ' ' || *p == '\t')
            p++;
        if (!*p)
            break;
        const char *start = p;
        while (*p && *p != ' ' && *p != '\t')
            p++;
        if ((int)(p - start) == n &&
            CompareStringA(LOCALE_INVARIANT, 0, start, n, flag, n) == CSTR_EQUAL)
            return TRUE;
    }
    return FALSE;
}

static int failure(const wchar_t *reason, DWORD code) {
    static wchar_t message[CAP + 512];
    StringCchPrintfW(message, ARRAYSIZE(message),
                     L"%ls\r\n错误代码 0x%08lX\r\n"
                     L"请保留并发送完整诊断日志，以定位发生异常的组件。%ls%ls",
                     reason, code, *log_path ? L"\r\n启动日志路径\r\n" : L"", log_path);
    if (log_file != INVALID_HANDLE_VALUE) {
        static char encoded[sizeof(message) * 2];
        int len = WideCharToMultiByte(CP_UTF8, 0, message, -1, encoded, sizeof(encoded), NULL, NULL);
        DWORD written;
        if (len > 0)
            WriteFile(log_file, encoded, (DWORD)len - 1, &written, NULL);
        CloseHandle(log_file);
    }
    MessageBoxW(NULL, message, L"MMC", MB_OK | MB_ICONERROR | MB_SETFOREGROUND);
    return 1;
}

static BOOL configure(BOOL self_test) {
    static wchar_t old_path[CAP], path[CAP], plugins[CAP], platforms[CAP], mpl[CAP];
    DWORD size = GetModuleFileNameW(NULL, app, CAP);
    if (!size || size >= CAP)
        return FALSE;
    wchar_t *end = wcsrchr(app, L'\\');
    if (!end) {
        SetLastError(ERROR_BAD_PATHNAME);
        return FALSE;
    }
    *end = L'\0';
    size = GetEnvironmentVariableW(L"PATH", old_path, CAP);
    if (size >= CAP)
        return FALSE;
    if (FAILED(StringCchCatW(app, CAP, L"\\app")) ||
        FAILED(StringCchPrintfW(python, CAP, L"%ls\\runtime\\python.exe", app)) ||
        FAILED(StringCchPrintfW(command, CAP,
            L"\"%ls\" -u -X utf8 -X faulthandler -B mmc.py%ls",
            python, self_test ? L" --self-test" : L"")) ||
        FAILED(StringCchPrintfW(plugins, CAP, L"%ls\\runtime\\PyQt5\\Qt5\\plugins", app)) ||
        FAILED(StringCchPrintfW(platforms, CAP, L"%ls\\platforms", plugins)) ||
        FAILED(StringCchPrintfW(path, CAP, L"%ls\\runtime;%ls\\runtime\\PyQt5\\Qt5\\bin%ls%ls",
                                app, app, size ? L";" : L"", old_path)) ||
        FAILED(StringCchPrintfW(mpl, CAP, L"%ls\\matplotlib", local))) {
        SetLastError(ERROR_FILENAME_EXCED_RANGE);
        return FALSE;
    }
    return SetEnvironmentVariableW(L"PATH", path) &&
           SetEnvironmentVariableW(L"QT_QPA_PLATFORM", self_test ? L"offscreen" : L"windows") &&
           SetEnvironmentVariableW(L"QT_PLUGIN_PATH", plugins) &&
           SetEnvironmentVariableW(L"QT_QPA_PLATFORM_PLUGIN_PATH", platforms) &&
           SetEnvironmentVariableW(L"QT_API", L"PyQt5") &&
           SetEnvironmentVariableW(L"MPLCONFIGDIR", mpl);
}

static BOOL open_log(SECURITY_ATTRIBUTES *inherit) {
    DWORD size = GetEnvironmentVariableW(L"LOCALAPPDATA", local, CAP);
    if (!size || size >= CAP)
        return FALSE;
    if (FAILED(StringCchCatW(local, CAP, L"\\MMC")) ||
        FAILED(StringCchPrintfW(log_path, CAP, L"%ls\\startup.log", local))) {
        SetLastError(ERROR_FILENAME_EXCED_RANGE);
        return FALSE;
    }
    if (!CreateDirectoryW(local, NULL) && GetLastError() != ERROR_ALREADY_EXISTS)
        return FALSE;

    /* Do not replace a log used by a running instance. QLockFile belongs to MMC. */
    WIN32_FILE_ATTRIBUTE_DATA info;
    if (GetFileAttributesExW(log_path, GetFileExInfoStandard, &info) &&
        (info.nFileSizeHigh || info.nFileSizeLow >= 8 * 1024 * 1024)) {
        static wchar_t previous[CAP];
        if (FAILED(StringCchPrintfW(previous, CAP, L"%ls\\startup.previous.log", local))) {
            SetLastError(ERROR_FILENAME_EXCED_RANGE);
            return FALSE;
        }
        if (!MoveFileExW(log_path, previous, MOVEFILE_REPLACE_EXISTING) &&
            GetLastError() != ERROR_SHARING_VIOLATION)
            return FALSE;
    }
    log_file = CreateFileW(log_path, GENERIC_READ | FILE_APPEND_DATA,
                           FILE_SHARE_READ | FILE_SHARE_WRITE, inherit,
                           OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (log_file == INVALID_HANDLE_VALUE)
        return FALSE;
    SYSTEMTIME current;
    GetLocalTime(&current);
    char stamp[128];
    StringCchPrintfA(stamp, ARRAYSIZE(stamp), "\r\n[%04u-%02u-%02u %02u:%02u:%02u] MMCS %s\r\n",
                     current.wYear, current.wMonth, current.wDay,
                     current.wHour, current.wMinute, current.wSecond, MMC_VERSION);
    DWORD written;
    return WriteFile(log_file, stamp, (DWORD)lstrlenA(stamp), &written, NULL);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR arguments, int show) {
    (void)instance; (void)previous; (void)show;
    BOOL self_test = has_flag(arguments, "--self-test");
    SECURITY_ATTRIBUTES inherit = {sizeof(SECURITY_ATTRIBUTES), NULL, TRUE};
    if (!open_log(&inherit))
        return failure(L"MMC 无法创建启动日志，请检查本地用户目录权限。", GetLastError());
    if (!configure(self_test))
        return failure(L"MMC 无法设置运行目录。", GetLastError());

    STARTUPINFOW start = {0};
    PROCESS_INFORMATION child = {0};
    start.cb = sizeof(start);
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdInput = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                 &inherit, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (start.hStdInput == INVALID_HANDLE_VALUE)
        return failure(L"MMC 无法初始化标准输入。", GetLastError());
    start.hStdOutput = start.hStdError = log_file;
    BOOL ok = CreateProcessW(python, command, NULL, NULL, TRUE, CREATE_NO_WINDOW,
                             NULL, app, &start, &child);
    DWORD error = GetLastError();
    CloseHandle(start.hStdInput);
    if (!ok)
        return failure(L"MMC 无法启动内置运行环境。", error);
    CloseHandle(child.hThread);
    DWORD status;
    if (WaitForSingleObject(child.hProcess, INFINITE) != WAIT_OBJECT_0 ||
        !GetExitCodeProcess(child.hProcess, &status)) {
        error = GetLastError();
        CloseHandle(child.hProcess);
        return failure(L"无法读取 MMC 运行状态，请确认主窗口是否仍在运行。", error);
    }
    CloseHandle(child.hProcess);
    /* Exit code 2 means QLockFile already warned about an active instance. */
    if (status == 2) {
        CloseHandle(log_file);
        return 2;
    }
    if (self_test) {
        CloseHandle(log_file);
        return (int)status;
    }
    if (status != 0)
        return failure(L"MMC 异常退出，请保留启动日志。", status);
    CloseHandle(log_file);
    return 0;
}
