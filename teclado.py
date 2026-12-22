"""Detecção de campos editáveis e teclado virtual direcional para controle facial."""

import ctypes
import math
import os
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from statistics import median

if sys.platform == "win32":
    from ctypes import wintypes
    _POINT = wintypes.POINT
    _RECT = wintypes.RECT
    _USER32 = ctypes.WinDLL("user32")
    _GDI32 = ctypes.WinDLL("gdi32")
    _KERNEL32 = ctypes.WinDLL("kernel32")
    _SHELL32 = ctypes.WinDLL("shell32")
    _OLE32 = ctypes.WinDLL("ole32")
    _OLEAUT32 = ctypes.WinDLL("oleaut32")
else:
    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    _USER32 = _GDI32 = _KERNEL32 = _SHELL32 = _OLE32 = _OLEAUT32 = None


MODOS_TECLADO = ("grade", "osk", "tabtip", "desligado")
CLASSES_TECLADO = {"OSKMainClass", "IPTip_Main_Window", "ControleFacialTecladoGrade"}

# IDs oficiais do Windows UI Automation (verificados em UIAutomationCore.dll).
_CLSID_CUIAUTOMATION = "{FF48DBA4-60EF-4201-AA87-54103EEF594E}"
_IID_IUIAUTOMATION = "{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}"
_IID_IUIAUTOMATION_TEXT_PATTERN = "{32EBA289-3583-42C9-9C59-3B6D9A1E9B6A}"

UIA_CONTROL_COMBOBOX = 50003
UIA_CONTROL_EDIT = 50004
UIA_CONTROL_DOCUMENT = 50030
_PATTERN_TEXT = 10014

_PROP_CONTROL_TYPE = 30003
_PROP_IS_ENABLED = 30010
_PROP_IS_PASSWORD = 30019
_PROP_IS_VALUE_AVAIL = 30043
_PROP_VALUE_IS_READONLY = 30046
_PROP_ARIA_ROLE = 30101
_PROP_IS_TEXT_EDIT_AVAIL = 30149
_ATTR_IS_READONLY = 40015

_VT_I4 = 3
_VT_BSTR = 8
_VT_BOOL = 11
_CLSCTX_INPROC_SERVER = 1
_COINIT_MULTITHREADED = 0
_SW_SHOWNOACTIVATE = 4
_SW_HIDE = 0
_GA_ROOT = 2

# SendInput
_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004

# Janela Win32
_WS_POPUP = 0x80000000
_WS_BORDER = 0x00800000
_WS_EX_TOPMOST = 0x00000008
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_NOACTIVATE = 0x08000000
_WM_CLOSE = 0x0010
_WM_ERASEBKGND = 0x0014
_WM_PAINT = 0x000F
_WM_MOUSEACTIVATE = 0x0021
_WM_LBUTTONDOWN = 0x0201
_WM_TIMER = 0x0113
_WM_USER = 0x0400
_WM_MSG_SHOW = _WM_USER + 1
_WM_MSG_HIDE = _WM_USER + 2
_WM_MSG_REDRAW = _WM_USER + 3
_MA_NOACTIVATE = 3
_DT_CENTER = 0x0001
_DT_VCENTER = 0x0004
_DT_SINGLELINE = 0x0020
_TRANSPARENT = 1
_SPI_GETWORKAREA = 0x0030
_HWND_TOPMOST = -1
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_PS_SOLID = 0
_TIMER_FLASH = 1

# Teclas virtuais Windows
_VK_MAPA = {
    "BACK": (0x08, False),
    "ENTER": (0x0D, False),
    "LEFT": (0x25, True),
    "UP": (0x26, True),
    "RIGHT": (0x27, True),
    "DOWN": (0x28, True),
}

# Grade 5x11 uniforme (navegação previsível para esquerda/direita/cima/baixo).
_CAMADAS = (
    (
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "FECHAR"),
        ("q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "BACK"),
        ("a", "s", "d", "f", "g", "h", "j", "k", "l", "ç", "ENTER"),
        ("SHIFT", "z", "x", "c", "v", "b", "n", "m", ",", ".", "?"),
        ("ACENTOS", "ESP", "LEFT", "RIGHT", "UP", "DOWN", "-", "@", "/", ":", "!"),
    ),
    (
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "FECHAR"),
        ("á", "é", "í", "ó", "ú", "â", "ê", "ô", "ã", "õ", "BACK"),
        ("à", "ä", "ë", "ï", "ö", "ü", "'", ";", "(", ")", "ENTER"),
        ("SHIFT", "+", "=", "*", "_", "#", "%", "&", '"', ".", "?"),
        ("ABC", "ESP", "LEFT", "RIGHT", "UP", "DOWN", "-", "@", "/", ":", "!"),
    ),
)

_ROTULOS = {
    "FECHAR": "X",
    "BACK": "APG",
    "ENTER": "ENT",
    "SHIFT": "MAI",
    "ACENTOS": "ÁÉ",
    "ABC": "ABC",
    "ESP": "ESP",
    "LEFT": "←",
    "RIGHT": "→",
    "UP": "↑",
    "DOWN": "↓",
}

_ESPECIAIS = {"BACK", "ENTER", "SHIFT", "ACENTOS", "ABC", "ESP", "LEFT", "RIGHT", "UP", "DOWN"}


def _rgb(r, g, b):
    """Converte RGB em COLORREF (0x00BBGGRR) usado pela GDI do Windows."""
    return (b << 16) | (g << 8) | r


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("hwndActive", ctypes.c_void_p),
        ("hwndFocus", ctypes.c_void_p),
        ("hwndCapture", ctypes.c_void_p),
        ("hwndMenuOwner", ctypes.c_void_p),
        ("hwndMoveSize", ctypes.c_void_p),
        ("hwndCaret", ctypes.c_void_p),
        ("rcCaret", _RECT),
    ]


class _VARIANT_DATA(ctypes.Union):
    _fields_ = [
        ("lVal", ctypes.c_int32),
        ("boolVal", ctypes.c_int16),
        ("ptr", ctypes.c_void_p),
        ("pad", ctypes.c_byte * 16),
    ]


class _VARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_uint16),
        ("wReserved1", ctypes.c_uint16),
        ("wReserved2", ctypes.c_uint16),
        ("wReserved3", ctypes.c_uint16),
        ("data", _VARIANT_DATA),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUT_UNION)]


class _PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", ctypes.c_void_p),
        ("fErase", ctypes.c_int),
        ("rcPaint", _RECT),
        ("fRestore", ctypes.c_int),
        ("fIncUpdate", ctypes.c_int),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_uint32),
        ("pt", _POINT),
    ]


_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t
)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", ctypes.c_uint),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", ctypes.c_void_p),
        ("hIcon", ctypes.c_void_p),
        ("hCursor", ctypes.c_void_p),
        ("hbrBackground", ctypes.c_void_p),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
    ]


def _guid(texto):
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), uuid.UUID(texto).bytes_le, 16)
    return g


def _vcall(ptr, indice, restype, argtypes, *args):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    func = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[indice])
    return func(ptr, *args)


def elemento_editavel(info):
    """Decide se o foco atual aceita digitação com base em propriedades UIA/Win32."""
    if not info:
        return False
    if info.get("janela_ignorada"):
        return False
    if info.get("is_enabled") is False:
        return False
    if info.get("is_password") is True:
        return False

    tipo = info.get("control_type")
    aria_role = (info.get("aria_role") or "").strip().lower()
    tem_caret = bool(info.get("tem_caret"))
    tem_value = info.get("is_value_avail") is True
    somente_leitura = info.get("value_readonly")
    texto_leitura = info.get("text_readonly")
    tem_text_edit = info.get("is_text_edit_avail") is True

    if tipo == UIA_CONTROL_EDIT:
        return somente_leitura is not True and texto_leitura is not True
    if aria_role in ("textbox", "searchbox"):
        return somente_leitura is not True and texto_leitura is not True
    if tipo == UIA_CONTROL_DOCUMENT:
        if texto_leitura is False:
            return True
        if texto_leitura is True or somente_leitura is True:
            return False
        return tem_text_edit or (tem_value and somente_leitura is False) or tem_caret
    if tipo == UIA_CONTROL_COMBOBOX:
        return (somente_leitura is not True) and (tem_text_edit or tem_caret or texto_leitura is False)
    return tem_caret or texto_leitura is False


def _classe_janela(user32, hwnd):
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(128)
    n = user32.GetClassNameW(hwnd, buf, len(buf))
    return buf.value if n > 0 else ""


def _pid_janela(user32, hwnd):
    if not hwnd:
        return 0
    pid = ctypes.c_uint32(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _janela_e_ignorada(user32, hwnd):
    if not hwnd:
        return False
    if _pid_janela(user32, hwnd) == os.getpid():
        return True
    raiz = user32.GetAncestor(hwnd, _GA_ROOT) or hwnd
    return _classe_janela(user32, raiz) in CLASSES_TECLADO


def clique_em_teclado(ponto=None):
    """Retorna True se a posição apontada está sobre um teclado virtual."""
    if sys.platform != "win32":
        return False
    user32 = _USER32
    user32.WindowFromPoint.argtypes = [_POINT]
    user32.WindowFromPoint.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
    user32.GetCursorPos.restype = ctypes.c_int
    if ponto is None:
        pt = _POINT()
        user32.GetCursorPos(ctypes.byref(pt))
    else:
        pt = _POINT(int(ponto[0]), int(ponto[1]))
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return False
    raiz = user32.GetAncestor(hwnd, _GA_ROOT) or hwnd
    return _classe_janela(user32, raiz) in CLASSES_TECLADO


def _ler_variant(oleaut32, var):
    try:
        if var.vt == _VT_I4:
            return int(var.data.lVal)
        if var.vt == _VT_BOOL:
            return var.data.boolVal != 0
        if var.vt == _VT_BSTR and var.data.ptr:
            return ctypes.wstring_at(var.data.ptr)
        return None
    finally:
        oleaut32.VariantClear(ctypes.byref(var))


def _ler_propriedade(oleaut32, elem, prop_id):
    var = _VARIANT()
    hr = _vcall(elem, 10, ctypes.c_long, [ctypes.c_int32, ctypes.POINTER(_VARIANT)],
                prop_id, ctypes.byref(var))
    if hr != 0:
        oleaut32.VariantClear(ctypes.byref(var))
        return None
    return _ler_variant(oleaut32, var)


def _ler_text_readonly(oleaut32, elem):
    """Consulta UIA_IsReadOnlyAttributeId na seleção atual (útil em contenteditable)."""
    iid_tp = _guid(_IID_IUIAUTOMATION_TEXT_PATTERN)
    tp = ctypes.c_void_p()
    sel = ctypes.c_void_p()
    faixa = ctypes.c_void_p()
    try:
        hr = _vcall(
            elem, 14, ctypes.c_long,
            [ctypes.c_int32, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)],
            _PATTERN_TEXT, ctypes.byref(iid_tp), ctypes.byref(tp),
        )
        if hr != 0 or not tp.value:
            return None
        hr_sel = _vcall(tp, 5, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(sel))
        if hr_sel != 0 or not sel.value:
            return None
        tamanho = ctypes.c_int32(0)
        hr_len = _vcall(sel, 3, ctypes.c_long, [ctypes.POINTER(ctypes.c_int32)], ctypes.byref(tamanho))
        if hr_len != 0 or tamanho.value <= 0:
            return None
        hr_el = _vcall(sel, 4, ctypes.c_long, [ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p)],
                       0, ctypes.byref(faixa))
        if hr_el != 0 or not faixa.value:
            return None
        var = _VARIANT()
        hr_attr = _vcall(faixa, 9, ctypes.c_long, [ctypes.c_int32, ctypes.POINTER(_VARIANT)],
                         _ATTR_IS_READONLY, ctypes.byref(var))
        if hr_attr != 0:
            oleaut32.VariantClear(ctypes.byref(var))
            return None
        valor = _ler_variant(oleaut32, var)
        return valor if isinstance(valor, bool) else None
    finally:
        if faixa.value:
            _vcall(faixa, 2, ctypes.c_ulong, [])
        if sel.value:
            _vcall(sel, 2, ctypes.c_ulong, [])
        if tp.value:
            _vcall(tp, 2, ctypes.c_ulong, [])


def _identidade(elem, ole):
    # UI Automation GetRuntimeId devolve um SAFEARRAY de inteiros.
    arr = ctypes.c_void_p()
    if _vcall(elem, 4, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(arr)) or not arr:
        return None
    try:
        lo, hi = ctypes.c_long(), ctypes.c_long()
        if ole.SafeArrayGetLBound(arr, 1, ctypes.byref(lo)) or ole.SafeArrayGetUBound(arr, 1, ctypes.byref(hi)):
            return None
        if not 0 <= hi.value - lo.value < 128:
            return None
        ids = []
        for i in range(lo.value, hi.value + 1):
            n = ctypes.c_int()
            if ole.SafeArrayGetElement(arr, ctypes.byref(ctypes.c_long(i)), ctypes.byref(n)):
                return None
            ids.append(n.value)
        return tuple(ids)
    finally:
        ole.SafeArrayDestroy(arr)


def inspecionar_foco_windows():
    """Coleta metadados seguros (sem ler texto) do elemento com foco atual."""
    if sys.platform != "win32":
        return None
    user32 = _USER32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
    user32.GetGUIThreadInfo.argtypes = [ctypes.c_uint32, ctypes.POINTER(_GUITHREADINFO)]
    user32.GetGUIThreadInfo.restype = ctypes.c_int

    fg = user32.GetForegroundWindow()
    if _janela_e_ignorada(user32, fg):
        return {"janela_ignorada": True}

    gui = _GUITHREADINFO()
    gui.cbSize = ctypes.sizeof(_GUITHREADINFO)
    tem_caret = bool(user32.GetGUIThreadInfo(0, ctypes.byref(gui)) and gui.hwndCaret)
    info = {"janela_ignorada": False, "tem_caret": tem_caret}

    ole32 = _OLE32
    oleaut32 = _OLEAUT32
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    oleaut32.VariantClear.argtypes = [ctypes.POINTER(_VARIANT)]
    oleaut32.VariantClear.restype = ctypes.c_long

    hr_init = ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
    deve_finalizar = hr_init in (0, 1)
    uia = ctypes.c_void_p()
    elem = ctypes.c_void_p()
    try:
        clsid = _guid(_CLSID_CUIAUTOMATION)
        iid = _guid(_IID_IUIAUTOMATION)
        hr = ole32.CoCreateInstance(
            ctypes.byref(clsid), None, _CLSCTX_INPROC_SERVER,
            ctypes.byref(iid), ctypes.byref(uia),
        )
        if hr != 0 or not uia.value:
            return info
        hr_elem = _vcall(uia, 8, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)],
                         ctypes.byref(elem))
        if hr_elem != 0 or not elem.value:
            return info
        rid = _identidade(elem, oleaut32)
        info["destino"] = (fg, gui.hwndFocus, rid) if rid else None
        info["control_type"] = _ler_propriedade(oleaut32, elem, _PROP_CONTROL_TYPE)
        info["is_enabled"] = _ler_propriedade(oleaut32, elem, _PROP_IS_ENABLED)
        info["is_password"] = _ler_propriedade(oleaut32, elem, _PROP_IS_PASSWORD)
        info["is_value_avail"] = _ler_propriedade(oleaut32, elem, _PROP_IS_VALUE_AVAIL)
        info["value_readonly"] = _ler_propriedade(oleaut32, elem, _PROP_VALUE_IS_READONLY)
        info["aria_role"] = _ler_propriedade(oleaut32, elem, _PROP_ARIA_ROLE)
        info["is_text_edit_avail"] = _ler_propriedade(oleaut32, elem, _PROP_IS_TEXT_EDIT_AVAIL)
        if info["control_type"] in (UIA_CONTROL_DOCUMENT, UIA_CONTROL_COMBOBOX) or info["is_text_edit_avail"]:
            info["text_readonly"] = _ler_text_readonly(oleaut32, elem)
        return info
    finally:
        if elem.value:
            _vcall(elem, 2, ctypes.c_ulong, [])
        if uia.value:
            _vcall(uia, 2, ctypes.c_ulong, [])
        if deve_finalizar:
            ole32.CoUninitialize()


def _caminho_teclado(modo):
    if modo == "osk":
        raiz = os.environ.get("SystemRoot", r"C:\Windows")
        return Path(raiz) / "System32" / "osk.exe", "OSKMainClass"
    if modo == "tabtip":
        comuns = os.environ.get("CommonProgramFiles", r"C:\Program Files\Common Files")
        return Path(comuns) / "microsoft shared" / "ink" / "TabTip.exe", "IPTip_Main_Window"
    return None, None


def abrir_teclado(modo="osk"):
    """Abre ou restaura o teclado virtual externo do Windows sem roubar o foco."""
    if sys.platform != "win32" or modo not in ("osk", "tabtip"):
        return False
    caminho, classe = _caminho_teclado(modo)
    if caminho is None or not caminho.is_file():
        return False
    user32 = _USER32
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.IsIconic.restype = ctypes.c_int
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_int
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.ShowWindow.restype = ctypes.c_int

    hwnd = user32.FindWindowW(classe, None)
    if hwnd:
        if user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
            user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
        return True

    shell32 = _SHELL32
    shell32.ShellExecuteW.argtypes = [
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
        ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
    ]
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    res = shell32.ShellExecuteW(None, "open", str(caminho), None, None, _SW_SHOWNOACTIVATE)
    if res and res > 32:
        return True
    try:
        os.startfile(str(caminho))
        return True
    except OSError:
        return False


def enviar_tecla_windows(acao, valor):
    """Digita texto Unicode ou tecla especial no aplicativo em foco via SendInput."""
    if sys.platform != "win32":
        return False
    eventos = []
    if acao == "texto":
        for ch in valor:
            code = ord(ch)
            for flags in (_KEYEVENTF_UNICODE, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP):
                inp = _INPUT()
                inp.type = _INPUT_KEYBOARD
                inp.u.ki = _KEYBDINPUT(0, code, flags, 0, 0)
                eventos.append(inp)
    elif acao == "vk":
        vk, estendida = valor
        base = _KEYEVENTF_EXTENDEDKEY if estendida else 0
        for flags in (base, base | _KEYEVENTF_KEYUP):
            inp = _INPUT()
            inp.type = _INPUT_KEYBOARD
            inp.u.ki = _KEYBDINPUT(vk, 0, flags, 0, 0)
            eventos.append(inp)
    if not eventos:
        return False
    vetor = (_INPUT * len(eventos))(*eventos)
    user32 = _USER32
    user32.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = ctypes.c_uint
    return user32.SendInput(len(eventos), vetor, ctypes.sizeof(_INPUT)) == len(eventos)


class ModeloTeclado:
    """Estado da grade 5x11 de teclas, camada de acentos e maiúsculas."""

    def __init__(self):
        self.prefixo = ""
        self.confirmar = 0
        self.linhas = len(_CAMADAS[0])
        self.colunas = len(_CAMADAS[0][0])
        self.linha = 2
        self.coluna = 5
        self.camada = 0
        self.maiusculas = False
        self.flash_celula = None
        self.joystick = (0.0, 0.0)
        self.centralizando = False
        self.direcao_ativa = (0, 0)

    def reiniciar_posicao(self):
        self.linha = 2
        self.coluna = 5
        self.flash_celula = None
        self.joystick = (0.0, 0.0)
        self.centralizando = False
        self.direcao_ativa = (0, 0)

    def mover(self, d_linha, d_coluna):
        if d_linha or d_coluna:
            self.confirmar = 0
        if d_linha:
            self.linha = (self.linha + d_linha) % self.linhas
        if d_coluna:
            self.coluna = (self.coluna + d_coluna) % self.colunas
        return self.linha, self.coluna

    def definir_posicao(self, linha, coluna):
        if (linha,coluna) != (self.linha,self.coluna):
            self.confirmar = 0
        self.linha = max(0, min(self.linhas - 1, linha))
        self.coluna = max(0, min(self.colunas - 1, coluna))

    def sugestoes(self):
        palavras = ("obrigado obrigada obrigada agora ajuda água alimentação amanhã amor amigo amiga "
                    "banheiro bem boa bom casa chamar como consigo descansar desconforto desejo dia dor "
                    "estou está falar família favor fome frio gostaria hoje hora importante levantar "
                    "mãe médico melhor mensagem mudar muito não noite obrigado olá pai para pode por "
                    "posição preciso quando quero saúde sede sim tarde telefone tenho tudo você voltar").split()
        if not self.prefixo or self.camada:
            return []
        return [p for p in dict.fromkeys(palavras) if p.startswith(self.prefixo) and p != self.prefixo][:3]

    def codigo_em(self, linha, coluna):
        if linha == 0 and coluna < 3 and coluna < len(self.sugestoes()):
            return self.sugestoes()[coluna]
        return _CAMADAS[self.camada][linha][coluna]

    def rotulo_em(self, linha, coluna):
        cod = self.codigo_em(linha, coluna)
        if cod in self.sugestoes() and len(cod)>6:
            return cod[:5]+"…"
        if cod == "ENTER" and time.monotonic() < self.confirmar:
            return "OK?"
        if cod in _ROTULOS:
            return _ROTULOS[cod]
        return cod.upper() if self.maiusculas else cod

    def ativar(self, enviar):
        """Executa a tecla atual. Retorna True quando o botão X (fechar) é acionado."""
        cod = self.codigo_em(self.linha, self.coluna)
        self.flash_celula = (self.linha, self.coluna)
        if cod == "ENTER" and time.monotonic() >= self.confirmar:
            self.confirmar = time.monotonic() + 4
            return False
        self.confirmar = 0
        if cod in self.sugestoes():
            resto = cod[len(self.prefixo):]
            enviar("texto", (resto.upper() if self.maiusculas else resto) + " ")
            self.prefixo = ""
            return False
        if cod == "FECHAR":
            return True
        if cod == "SHIFT":
            self.maiusculas = not self.maiusculas
            return False
        if cod == "ACENTOS":
            self.camada = 1
            return False
        if cod == "ABC":
            self.camada = 0
            return False
        if cod == "BACK":
            self.prefixo = self.prefixo[:-1]
        elif cod.isalpha() and len(cod) == 1:
            self.prefixo = (self.prefixo + cod)[-24:]
        else:
            self.prefixo = ""
        if cod == "ESP":
            enviar("texto", " ")
            return False
        if cod in _VK_MAPA:
            enviar("vk", _VK_MAPA[cod])
            return False
        texto = cod.upper() if self.maiusculas else cod
        enviar("texto", texto)
        return False


class NavegadorDirecional:
    """Movimento direto (virar a cabeça move 1 tecla) com bloqueio de retorno para frente."""

    def __init__(self, atraso_centro=0.25, cooldown_passo=0.28,
                 bloqueio_oposto=0.65, suavizacao=0.05):
        self.atraso_centro = atraso_centro
        self.cooldown_passo = cooldown_passo
        self.bloqueio_oposto = bloqueio_oposto
        self.suavizacao = suavizacao
        self.reiniciar()

    def reiniciar(self):
        self.centro = None
        self.ancora = None
        self._inicio_centro = None
        self._amostras_centro = []
        self._amostras = deque(maxlen=5)
        self._filtro = None
        self._tempo = None
        self._vel = (0.0, 0.0)
        self._ultima_dir = None
        self._ultimo_passo = -1e9
        self._bloqueio_oposto_ate = -1e9
        self._parado_desde = None
        self.direcao = None
        self.vetor = (0.0, 0.0)

    def pausar_gesto(self):
        # Mantém self.centro (frente) e self._ultima_dir para não voltar ao relaxar pós-clique.
        self.ancora = None
        self._amostras.clear()
        self._filtro = None
        self._tempo = None
        self._vel = (0.0, 0.0)
        self._parado_desde = None
        self.direcao = None
        self.vetor = (0.0, 0.0)

    def centralizando(self):
        return self.atraso_centro > 0 and self.centro is None

    def _atualizar_filtro(self, nariz, agora):
        self._amostras.append((nariz.x, nariz.y))
        med = (median(a[0] for a in self._amostras), median(a[1] for a in self._amostras))
        if self._filtro is None or self._tempo is None or agora - self._tempo > 0.35:
            self._filtro = med
            self._tempo = agora
            self._vel = (0.0, 0.0)
            return med
        dt = min(0.05, max(0.0, agora - self._tempo))
        self._tempo = agora
        if dt > 0:
            peso = 1.0 - math.exp(-dt / max(0.01, self.suavizacao))
            novo = (
                self._filtro[0] + peso * (med[0] - self._filtro[0]),
                self._filtro[1] + peso * (med[1] - self._filtro[1]),
            )
            vx = (novo[0] - self._filtro[0]) / dt
            vy = (novo[1] - self._filtro[1]) / dt
            pv = 1.0 - math.exp(-dt / 0.06)
            self._vel = (
                self._vel[0] + pv * (vx - self._vel[0]),
                self._vel[1] + pv * (vy - self._vel[1]),
            )
            self._filtro = novo
        return self._filtro

    def atualizar(self, nariz, origem, ganho, agora):
        mx, my = self._atualizar_filtro(nariz, agora)
        # Define a posição neutra "olhando para frente" ao abrir o teclado.
        if self.centro is None:
            if self.atraso_centro <= 0:
                self.centro = self.ancora = (mx, my)
                self.vetor = (0.0, 0.0)
                return (0, 0)
            if self._inicio_centro is None:
                self._inicio_centro = agora
            self._amostras_centro.append((mx, my))
            if agora - self._inicio_centro < self.atraso_centro:
                self.vetor = (0.0, 0.0)
                return (0, 0)
            self.centro = self.ancora = (
                median(p[0] for p in self._amostras_centro),
                median(p[1] for p in self._amostras_centro),
            )
            self._amostras_centro.clear()
            self.vetor = (0.0, 0.0)
            return (0, 0)

        if self.ancora is None:
            self.ancora = (mx, my)

        # Após 1s bem parado, atualiza a âncora sem apagar a proteção anti-retorno.
        if math.hypot(*self._vel) < 0.018:
            if self._parado_desde is None:
                self._parado_desde = agora
            elif agora - self._parado_desde >= 1.0:
                self.ancora = (mx, my)
        else:
            self._parado_desde = None

        lim_x = max(0.020, 0.13 / max(0.5, ganho))   # ~0.026 com ganho 5.0
        lim_y = max(0.016, 0.10 / max(0.5, ganho))   # ~0.020 com ganho 5.0
        dx = mx - self.ancora[0]
        dy = my - self.ancora[1]
        nx = dx / lim_x
        ny = dy / lim_y
        self.vetor = (max(-1.5, min(1.5, nx)), max(-1.5, min(1.5, ny)))

        if max(abs(nx), abs(ny)) < 1.0:
            self.direcao = None
            return (0, 0)

        candidato = (0, 1 if nx > 0 else -1) if abs(nx) >= abs(ny) else (1 if ny > 0 else -1, 0)
        v_eixo = abs(self._vel[0]) if candidato[1] != 0 else abs(self._vel[1])
        v_min = 0.055 if candidato[1] != 0 else 0.042

        # Anti-retorno: movimento no sentido oposto ao último passo voltando para frente é ignorado.
        if self._ultima_dir is not None and candidato == (-self._ultima_dir[0], -self._ultima_dir[1]):
            eixo = 0 if candidato[1] != 0 else 1
            atual_e = mx if eixo == 0 else my
            frente_e = self.centro[eixo]
            lim_e = lim_x if eixo == 0 else lim_y
            sinal_volta = -1 if self._ultima_dir[1 if eixo == 0 else 0] > 0 else 1
            passou_frente = (atual_e - frente_e) * sinal_volta >= lim_e * 0.85
            if agora < self._bloqueio_oposto_ate or (not passou_frente and v_eixo < v_min * 4.0):
                self.ancora = (mx, my)
                self.vetor = (0.0, 0.0)
                self.direcao = None
                return (0, 0)

        # Deriva lenta (relaxar devagar) não dispara tecla.
        if v_eixo < v_min:
            self.ancora = (mx, my)
            return (0, 0)

        if agora - self._ultimo_passo < self.cooldown_passo:
            return (0, 0)

        self.ancora = (mx, my)
        self.direcao = candidato
        self._ultima_dir = candidato
        self._ultimo_passo = agora
        self._bloqueio_oposto_ate = agora + self.bloqueio_oposto
        self.vetor = (0.0, 0.0)
        return candidato


class JanelaTecladoWin32:
    """Overlay nativo Win32 sempre visível e sem roubar foco do campo em edição."""

    _MARGEM = 16
    _CABECALHO = 42
    _CEL_L = 64
    _CEL_A = 56
    _GAP = 6

    def __init__(self, modelo, ao_clicar_celula, ao_fechar):
        self.modelo = modelo
        self._ao_clicar_celula = ao_clicar_celula
        self._ao_fechar = ao_fechar
        self.largura = self._MARGEM * 2 + modelo.colunas * self._CEL_L + (modelo.colunas - 1) * self._GAP
        self.altura = self._CABECALHO + self._MARGEM * 2 + modelo.linhas * self._CEL_A + (modelo.linhas - 1) * self._GAP
        self._hwnd = None
        self._pronto = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._wndproc_ref = None

    def _garantir_janela(self):
        if sys.platform != "win32":
            return False
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._hwnd is not None
            self._pronto.clear()
            self._thread = threading.Thread(target=self._loop_gui, daemon=True)
            self._thread.start()
        self._pronto.wait(timeout=2.0)
        return self._hwnd is not None

    def mostrar(self):
        if not self._garantir_janela():
            return False
        user32 = _USER32
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.PostMessageW(self._hwnd, _WM_MSG_SHOW, 0, 0)
        return True

    def esconder(self):
        if not self._hwnd:
            return
        user32 = _USER32
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.PostMessageW(self._hwnd, _WM_MSG_HIDE, 0, 0)

    def atualizar(self, flash=False):
        if not self._hwnd:
            return
        user32 = _USER32
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.PostMessageW(self._hwnd, _WM_MSG_REDRAW, 1 if flash else 0, 0)

    def _retangulo_celula(self, linha, coluna):
        x = self._MARGEM + coluna * (self._CEL_L + self._GAP)
        y = self._CABECALHO + self._MARGEM + linha * (self._CEL_A + self._GAP)
        return x, y, x + self._CEL_L, y + self._CEL_A

    def _celula_em(self, px, py):
        for r in range(self.modelo.linhas):
            for c in range(self.modelo.colunas):
                x0, y0, x1, y1 = self._retangulo_celula(r, c)
                if x0 <= px <= x1 and y0 <= py <= y1:
                    return r, c
        return None

    def _loop_gui(self):
        user32 = _USER32
        gdi32 = _GDI32
        kernel32 = _KERNEL32

        kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p
        user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
        user32.RegisterClassW.restype = ctypes.c_uint16
        user32.CreateWindowExW.argtypes = [
            ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ]
        user32.CreateWindowExW.restype = ctypes.c_void_p
        user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.LoadCursorW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.LoadCursorW.restype = ctypes.c_void_p
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.ShowWindow.restype = ctypes.c_int
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_int
        user32.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        user32.SystemParametersInfoW.restype = ctypes.c_int
        user32.InvalidateRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        user32.InvalidateRect.restype = ctypes.c_int
        user32.BeginPaint.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PAINTSTRUCT)]
        user32.BeginPaint.restype = ctypes.c_void_p
        user32.EndPaint.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PAINTSTRUCT)]
        user32.EndPaint.restype = ctypes.c_int
        user32.FillRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT), ctypes.c_void_p]
        user32.FillRect.restype = ctypes.c_int
        user32.DrawTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(_RECT), ctypes.c_uint]
        user32.DrawTextW.restype = ctypes.c_int
        user32.SetTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_void_p]
        user32.SetTimer.restype = ctypes.c_size_t
        user32.KillTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        user32.KillTimer.restype = ctypes.c_int
        user32.GetMessageW.argtypes = [ctypes.POINTER(_MSG), ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
        user32.GetMessageW.restype = ctypes.c_int
        user32.TranslateMessage.argtypes = [ctypes.POINTER(_MSG)]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(_MSG)]

        gdi32.CreateSolidBrush.argtypes = [ctypes.c_uint32]
        gdi32.CreateSolidBrush.restype = ctypes.c_void_p
        gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
        gdi32.CreatePen.restype = ctypes.c_void_p
        gdi32.CreateFontW.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_wchar_p,
        ]
        gdi32.CreateFontW.restype = ctypes.c_void_p
        gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        gdi32.SelectObject.restype = ctypes.c_void_p
        gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
        gdi32.DeleteObject.restype = ctypes.c_int
        gdi32.SetBkMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
        gdi32.SetTextColor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        gdi32.RoundRect.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ]
        gdi32.Ellipse.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ]

        fonte_tecla = gdi32.CreateFontW(-20, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI")
        fonte_esp = gdi32.CreateFontW(-16, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI")
        fonte_topo = gdi32.CreateFontW(-15, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI")
        fonte_sub = gdi32.CreateFontW(-11, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI")

        def pintar(hwnd):
            ps = _PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            try:
                fundo = gdi32.CreateSolidBrush(_rgb(22, 26, 34))
                rc_all = _RECT(0, 0, self.largura, self.altura)
                user32.FillRect(hdc, ctypes.byref(rc_all), fundo)
                gdi32.DeleteObject(fundo)

                barra = gdi32.CreateSolidBrush(_rgb(32, 38, 50))
                rc_top = _RECT(0, 0, self.largura, self._CABECALHO)
                user32.FillRect(hdc, ctypes.byref(rc_top), barra)
                gdi32.DeleteObject(barra)

                gdi32.SetBkMode(hdc, _TRANSPARENT)
                gdi32.SetTextColor(hdc, _rgb(215, 224, 240))
                old_f = gdi32.SelectObject(hdc, fonte_topo)
                atual_rot = self.modelo.rotulo_em(self.modelo.linha, self.modelo.coluna)
                if self.modelo.centralizando:
                    info_topo = "Preparando teclado..."
                else:
                    atual_rot = self.modelo.codigo_em(self.modelo.linha,self.modelo.coluna) if atual_rot.endswith("…") else atual_rot
                    info_topo = f"Tecla: [{atual_rot}]  |  Vire p/ o lado: 1 tecla  |  Boca: escolher  |  X: fechar"
                rc_txt = _RECT(16, 0, self.largura - 140, self._CABECALHO)
                user32.DrawTextW(hdc, info_topo, -1, ctypes.byref(rc_txt), _DT_VCENTER | _DT_SINGLELINE)

                # Mini-joystick visual: mostra o centro neutro e a inclinação atual.
                jx0, jy0, jx1, jy1 = self.largura - 126, 7, self.largura - 16, self._CABECALHO - 7
                jcx, jcy = (jx0 + jx1) // 2, (jy0 + jy1) // 2
                br_j = gdi32.CreateSolidBrush(_rgb(20, 24, 32))
                pen_j = gdi32.CreatePen(_PS_SOLID, 1, _rgb(76, 88, 112))
                ob = gdi32.SelectObject(hdc, br_j)
                op = gdi32.SelectObject(hdc, pen_j)
                gdi32.RoundRect(hdc, jx0, jy0, jx1, jy1, 14, 14)
                gdi32.SelectObject(hdc, ob)
                gdi32.SelectObject(hdc, op)
                gdi32.DeleteObject(br_j)
                gdi32.DeleteObject(pen_j)
                # Zona neutra central
                br_z = gdi32.CreateSolidBrush(_rgb(30, 40, 56))
                pen_z = gdi32.CreatePen(_PS_SOLID, 1, _rgb(90, 110, 140))
                ob = gdi32.SelectObject(hdc, br_z)
                op = gdi32.SelectObject(hdc, pen_z)
                gdi32.RoundRect(hdc, jcx - 26, jcy - 7, jcx + 26, jcy + 7, 6, 6)
                gdi32.SelectObject(hdc, ob)
                gdi32.SelectObject(hdc, op)
                gdi32.DeleteObject(br_z)
                gdi32.DeleteObject(pen_z)
                vx, vy = self.modelo.joystick
                dx_px = max(-42, min(42, round(vx * 26)))
                dy_px = max(-9, min(9, round(vy * 6)))
                ativo_dir = self.modelo.direcao_ativa != (0, 0)
                cor_dot = _rgb(0, 229, 255) if ativo_dir else (_rgb(255, 200, 60) if self.modelo.centralizando else _rgb(160, 180, 210))
                br_d = gdi32.CreateSolidBrush(cor_dot)
                pen_d = gdi32.CreatePen(_PS_SOLID, 1, cor_dot)
                ob = gdi32.SelectObject(hdc, br_d)
                op = gdi32.SelectObject(hdc, pen_d)
                gdi32.Ellipse(hdc, jcx + dx_px - 5, jcy + dy_px - 5, jcx + dx_px + 5, jcy + dy_px + 5)
                gdi32.SelectObject(hdc, ob)
                gdi32.SelectObject(hdc, op)
                gdi32.DeleteObject(br_d)
                gdi32.DeleteObject(pen_d)

                for r in range(self.modelo.linhas):
                    for c in range(self.modelo.colunas):
                        x0, y0, x1, y1 = self._retangulo_celula(r, c)
                        cod = self.modelo.codigo_em(r, c)
                        rot = self.modelo.rotulo_em(r, c)
                        ativo = (r == self.modelo.linha and c == self.modelo.coluna)
                        flash = (self.modelo.flash_celula == (r, c))

                        if flash:
                            cor_bg, cor_bd, esp_bd, cor_tx = _rgb(46, 155, 76), _rgb(160, 255, 180), 3, _rgb(255, 255, 255)
                        elif cod == "FECHAR":
                            cor_bg = _rgb(235, 65, 65) if ativo else _rgb(185, 42, 42)
                            cor_bd = _rgb(0, 229, 255) if ativo else _rgb(225, 90, 90)
                            esp_bd = 4 if ativo else 1
                            cor_tx = _rgb(255, 255, 255)
                        elif ativo:
                            cor_bg, cor_bd, esp_bd, cor_tx = _rgb(22, 82, 114), _rgb(0, 229, 255), 4, _rgb(255, 255, 255)
                        elif (cod == "SHIFT" and self.modelo.maiusculas) or (cod == "ABC" and self.modelo.camada == 1):
                            cor_bg, cor_bd, esp_bd, cor_tx = _rgb(32, 95, 175), _rgb(110, 175, 255), 2, _rgb(255, 255, 255)
                        elif cod in _ESPECIAIS:
                            cor_bg, cor_bd, esp_bd, cor_tx = _rgb(45, 54, 70), _rgb(72, 84, 106), 1, _rgb(220, 232, 248)
                        else:
                            cor_bg, cor_bd, esp_bd, cor_tx = _rgb(36, 42, 54), _rgb(60, 69, 86), 1, _rgb(244, 247, 252)

                        br = gdi32.CreateSolidBrush(cor_bg)
                        pen = gdi32.CreatePen(_PS_SOLID, esp_bd, cor_bd)
                        old_b = gdi32.SelectObject(hdc, br)
                        old_p = gdi32.SelectObject(hdc, pen)
                        gdi32.RoundRect(hdc, x0, y0, x1, y1, 10, 10)
                        gdi32.SelectObject(hdc, old_b)
                        gdi32.SelectObject(hdc, old_p)
                        gdi32.DeleteObject(br)
                        gdi32.DeleteObject(pen)

                        gdi32.SetTextColor(hdc, cor_tx)
                        if cod == "FECHAR":
                            gdi32.SelectObject(hdc, fonte_tecla)
                            rc_x = _RECT(x0, y0 + 2, x1, y1 - 14)
                            user32.DrawTextW(hdc, "X", -1, ctypes.byref(rc_x), _DT_CENTER | _DT_VCENTER | _DT_SINGLELINE)
                            gdi32.SelectObject(hdc, fonte_sub)
                            rc_s = _RECT(x0, y1 - 18, x1, y1 - 3)
                            user32.DrawTextW(hdc, "sair", -1, ctypes.byref(rc_s), _DT_CENTER | _DT_VCENTER | _DT_SINGLELINE)
                        else:
                            gdi32.SelectObject(hdc, fonte_esp if len(rot) > 1 else fonte_tecla)
                            rc_c = _RECT(x0, y0, x1, y1)
                            user32.DrawTextW(hdc, rot, -1, ctypes.byref(rc_c), _DT_CENTER | _DT_VCENTER | _DT_SINGLELINE)

                gdi32.SelectObject(hdc, old_f)
            finally:
                user32.EndPaint(hwnd, ctypes.byref(ps))

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == _WM_MOUSEACTIVATE:
                return _MA_NOACTIVATE
            if msg == _WM_ERASEBKGND:
                return 1
            if msg == _WM_PAINT:
                pintar(hwnd)
                return 0
            if msg == _WM_LBUTTONDOWN:
                px = lparam & 0xFFFF
                py = (lparam >> 16) & 0xFFFF
                cel = self._celula_em(px, py)
                if cel is not None:
                    self._ao_clicar_celula(*cel)
                return 0
            if msg == _WM_MSG_SHOW:
                area = _RECT()
                user32.SystemParametersInfoW(_SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
                x = area.left + (area.right - area.left - self.largura) // 2
                y = area.bottom - self.altura - 18
                user32.SetWindowPos(
                    hwnd, ctypes.c_void_p(_HWND_TOPMOST), x, y,
                    self.largura, self.altura, _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
                )
                user32.InvalidateRect(hwnd, None, 0)
                return 0
            if msg == _WM_MSG_HIDE:
                user32.KillTimer(hwnd, _TIMER_FLASH)
                user32.ShowWindow(hwnd, _SW_HIDE)
                return 0
            if msg == _WM_MSG_REDRAW:
                if wparam:
                    user32.SetTimer(hwnd, _TIMER_FLASH, 180, None)
                user32.InvalidateRect(hwnd, None, 0)
                return 0
            if msg == _WM_TIMER and wparam == _TIMER_FLASH:
                user32.KillTimer(hwnd, _TIMER_FLASH)
                self.modelo.flash_celula = None
                user32.InvalidateRect(hwnd, None, 0)
                return 0
            if msg == _WM_CLOSE:
                self._ao_fechar()
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = _WNDPROC(wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        classe = "ControleFacialTecladoGrade"
        wc = _WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = classe
        user32.RegisterClassW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(
            _WS_EX_TOPMOST | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE,
            classe, "Teclado Facial",
            _WS_POPUP | _WS_BORDER,
            0, 0, self.largura, self.altura,
            None, None, hinst, None,
        )
        self._hwnd = hwnd
        self._pronto.set()
        if not hwnd:
            return
        msg = _MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        for obj in (fonte_tecla, fonte_esp, fonte_topo, fonte_sub):
            if obj:
                gdi32.DeleteObject(obj)


class TecladoVirtual:
    """Coordena detecção de campo editável, teclado direcional e teclados externos."""

    def __init__(self, modo="grade", atraso=0.18, intervalo=1.2,
                 inspecionar=inspecionar_foco_windows, abrir=abrir_teclado,
                 em_teclado=clique_em_teclado, enviar=enviar_tecla_windows,
                 criar_janela=JanelaTecladoWin32):
        self.modo = modo if modo in MODOS_TECLADO else "grade"
        self.ativo = self.modo != "desligado"
        self.ultimo_modo = "grade" if self.modo == "desligado" else self.modo
        self.atraso = atraso
        self.intervalo = intervalo
        self.destino = None
        self._inspecionar = inspecionar
        self._abrir = abrir
        self._em_teclado = em_teclado
        self._enviar = enviar
        self._lock = threading.Lock()
        self._pendente = False
        self._ultimo_disparo = -1e9
        self._aberto = False
        self.modelo = ModeloTeclado()
        self.navegador = NavegadorDirecional()
        self._ultimo_desenho_joy = -1e9
        self._janela = criar_janela(self.modelo, self._clicar_celula_janela, self.fechar) if criar_janela else None

    def em_modo_teclado(self):
        return self.ativo and self.modo == "grade" and self._aberto

    def alternar(self):
        self.ativo = not self.ativo
        if not self.ativo and self._aberto:
            self.fechar()
        elif self.ativo and self.modo == "desligado":
            self.modo = self.ultimo_modo

    def abrir_grade(self):
        if self.modo != "grade":
            return False
        self.modelo.prefixo = ""
        self.modelo.confirmar = 0
        self.modelo.reiniciar_posicao()
        self.navegador.reiniciar()
        with self._lock:
            self._aberto = True
        if self._janela is not None:
            ok = self._janela.mostrar()
            if not ok:
                with self._lock:
                    self._aberto = False
                return False
        return True

    def fechar(self):
        with self._lock:
            estava_aberto = self._aberto
            self._aberto = False
        self.modelo.prefixo = ""
        self.navegador.reiniciar()
        self.modelo.flash_celula = None
        if self._janela is not None and estava_aberto:
            self._janela.esconder()

    def navegar_limpar(self, recalibrar=False):
        if recalibrar:
            self.navegador.reiniciar()
        else:
            self.navegador.pausar_gesto()
        self.modelo.direcao_ativa = (0, 0)
        self.modelo.joystick = (0.0, 0.0)

    def atualizar_navegacao(self, nariz, origem, ganho, agora):
        if not self.em_modo_teclado():
            return (0, 0)
        estava_centralizando = self.navegador.centralizando()
        dl, dc = self.navegador.atualizar(nariz, origem, ganho, agora)
        agora_centralizando = self.navegador.centralizando()
        self.modelo.joystick = self.navegador.vetor
        self.modelo.centralizando = agora_centralizando
        self.modelo.direcao_ativa = self.navegador.direcao or (0, 0)
        mudou_estado = (estava_centralizando != agora_centralizando)
        if dl or dc:
            self.modelo.mover(dl, dc)
            self._ultimo_desenho_joy = agora
            if self._janela is not None:
                self._janela.atualizar(flash=False)
        elif self._janela is not None and (mudou_estado or agora - self._ultimo_desenho_joy >= 0.07):
            self._ultimo_desenho_joy = agora
            self._janela.atualizar(flash=False)
        return (dl, dc)

    def selecionar_atual(self):
        """Aciona a tecla destacada. Retorna True se o usuário selecionou X (fechar)."""
        def protegido(acao, valor):
            if self.destino or self._enviar is enviar_tecla_windows:
                info = self._inspecionar()
                if (not self.destino or not elemento_editavel(info) or info.get("is_password") != False
                        or info.get("destino") != self.destino):
                    raise PermissionError
            if self._enviar(acao, valor) is False:
                raise PermissionError
        try:
            fechar = self.modelo.ativar(protegido)
        except (OSError, ValueError, ctypes.COMError):
            fechar = True
        if fechar:
            self.fechar()
            return True
        if self._janela is not None:
            self._janela.atualizar(flash=True)
        return False

    def _clicar_celula_janela(self, linha, coluna):
        if not self.em_modo_teclado():
            return
        self.modelo.definir_posicao(linha, coluna)
        self.selecionar_atual()

    def agendar_verificacao(self):
        if not self.ativo or self.modo == "desligado" or self._aberto:
            return False
        try:
            if self._em_teclado():
                return False
        except OSError:
            pass
        with self._lock:
            if self._pendente:
                return False
            self._pendente = True
        worker = threading.Thread(target=self._verificar_e_abrir, daemon=True)
        worker.start()
        return True

    def _verificar_e_abrir(self):
        try:
            for espera in (self.atraso, 0.25 if self.atraso > 0 else 0.0):
                if espera > 0:
                    time.sleep(espera)
                if not self.ativo or self.modo == "desligado" or self._aberto:
                    return
                info = self._inspecionar()
                if elemento_editavel(info):
                    agora = time.monotonic()
                    with self._lock:
                        if agora - self._ultimo_disparo < self.intervalo:
                            return
                        self._ultimo_disparo = agora
                    if self.modo == "grade":
                        self.destino = info.get("destino")
                        if self.destino and info.get("is_password") == False:
                            self.abrir_grade()
                    else:
                        self._abrir(self.modo)
                    return
                if self.atraso <= 0:
                    return
        except Exception:
            pass
        finally:
            with self._lock:
                self._pendente = False
