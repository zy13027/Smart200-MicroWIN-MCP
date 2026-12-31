"""Read Windows locale settings and test explicit text-encoding hypotheses."""

import ctypes
import os


LOCALE_IDEFAULTANSICODEPAGE = 0x1004


def _windows_code_pages():
    if os.name != "nt":
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    def locale_settings(get_name):
        name = ctypes.create_unicode_buffer(85)
        page = ctypes.create_unicode_buffer(16)
        if not get_name(name, len(name)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not kernel.GetLocaleInfoEx(name.value, LOCALE_IDEFAULTANSICODEPAGE, page, len(page)):
            raise ctypes.WinError(ctypes.get_last_error())
        return {"locale": name.value, "ansi_code_page": int(page.value)}

    return {
        "system": locale_settings(kernel.GetSystemDefaultLocaleName),
        "user": locale_settings(kernel.GetUserDefaultLocaleName),
        "current_process_ansi_code_page": kernel.GetACP(),
    }


def diagnose(expected_text=None, displayed_text=None):
    if (expected_text is None) != (displayed_text is None):
        raise ValueError("Provide both the expected text and the text observed in Micro/WIN.")
    result = {
        "windows": _windows_code_pages(),
        "comparison": None,
        "scope": "The current process is this MCP server. The ladder's actual code page and setting are not measured.",
    }
    if expected_text is None:
        return result

    candidates = {}
    try:
        candidates["gbk_bytes_read_as_windows_1252"] = expected_text.encode("cp936").decode(
            "cp1252", errors="replace"
        )
    except UnicodeEncodeError:
        pass
    candidates["windows_1252_question_mark_replacement"] = expected_text.encode(
        "cp1252", errors="replace"
    ).decode("cp1252")
    changed = expected_text != displayed_text
    result["comparison"] = {
        "same_text": not changed,
        "matches": [name for name, text in candidates.items() if changed and text == displayed_text],
        "candidates": candidates,
        "question_marks_present": "?" in displayed_text,
        "unicode_replacement_present": "\ufffd" in displayed_text,
    }
    return result
