"""Minimal ctypes wrapper around KiCad's bundled libngspice (the same
engine the KiCad simulator uses).  Run with the KiCad flatpak's python:

    flatpak run --command=python org.kicad.KiCad <script.py>
"""
import ctypes as C
import os
import numpy as np

LIB_CANDIDATES = ["/app/lib/libngspice.so.0", "libngspice.so.0", "libngspice.so"]


class _VecInfo(C.Structure):
    _fields_ = [("vname", C.c_char_p), ("vtype", C.c_int), ("vflags", C.c_short),
                ("vrealdata", C.POINTER(C.c_double)),
                ("vcompdata", C.POINTER(C.c_double)), ("vlength", C.c_int)]


_SendChar = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_SendStat = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_Exit = C.CFUNCTYPE(C.c_int, C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_void_p)
_BGRun = C.CFUNCTYPE(C.c_int, C.c_bool, C.c_int, C.c_void_p)


class NgSpice:
    def __init__(self, verbose=False, behavior="ltpsa"):
        # behavior: what KiCad 10 sends for the project's model_mode
        # (4 = LTspice/PSpice compatible -> "set ngbehavior=ltpsa"); None = ngspice default
        for name in LIB_CANDIDATES:
            try:
                self.lib = C.CDLL(name)
                break
            except OSError:
                continue
        else:
            raise OSError("libngspice not found")
        self.verbose = verbose
        self.behavior = behavior
        self.log = []

        def send_char(msg, ident, user):
            s = msg.decode(errors="replace")
            self.log.append(s)
            if self.verbose:
                print(s)
            return 0

        self._cbs = (_SendChar(send_char), _SendStat(lambda m, i, u: 0),
                     _Exit(lambda *a: 0), _BGRun(lambda *a: 0))
        self.lib.ngSpice_Init(self._cbs[0], self._cbs[1], self._cbs[2],
                              None, None, self._cbs[3], None)
        self.lib.ngGet_Vec_Info.restype = C.POINTER(_VecInfo)
        self.lib.ngSpice_CurPlot.restype = C.c_char_p
        self.lib.ngSpice_AllVecs.restype = C.POINTER(C.c_char_p)

    def cmd(self, s):
        return self.lib.ngSpice_Command(s.encode())

    def load(self, netlist_text, keep_plots=False):
        """keep_plots=True is what KiCad does when a tab is run: earlier plots stay
        (an FFT tab works on the TRAN tab's plot)."""
        lines = [l for l in netlist_text.splitlines()]
        if not lines[-1].strip().lower().startswith(".end"):
            lines.append(".end")
        arr = (C.c_char_p * (len(lines) + 1))()
        arr[:-1] = [l.encode() for l in lines]
        arr[-1] = None
        if not keep_plots:
            self.cmd("destroy all")
            self.cmd("reset")
        # same sequence as KiCad's NGSPICE::Init/Attach/LoadNetlist
        self.cmd("set ngbehavior=%s" % self.behavior if self.behavior else "unset ngbehavior")
        self.cmd("set noaskquit")
        self.cmd("set nomoremode")
        self.cmd("remcirc")
        rc = self.lib.ngSpice_Circ(arr)
        if rc != 0:
            raise RuntimeError("netlist load failed:\n" + "".join(self.log[-30:]))

    def run(self):
        self.log.clear()
        self.cmd("run")
        errs = [l for l in self.log if "error" in l.lower() and "stderr" in l.lower()]
        if errs:
            raise RuntimeError("\n".join(self.log[-40:]))

    def vectors(self):
        plot = self.lib.ngSpice_CurPlot()
        p = self.lib.ngSpice_AllVecs(plot)
        names, i = [], 0
        while p[i]:
            names.append(p[i].decode())
            i += 1
        out = {}
        for n in names:
            info = self.lib.ngGet_Vec_Info(f"{plot.decode()}.{n}".encode()).contents
            ln = info.vlength
            if info.vrealdata:
                out[n.lower()] = np.ctypeslib.as_array(info.vrealdata, (ln,)).copy()
            elif info.vcompdata:
                a = np.ctypeslib.as_array(info.vcompdata, (ln * 2,)).copy()
                out[n.lower()] = a[0::2] + 1j * a[1::2]
        return out

    def cur_plot(self):
        """Name of ngspice's current plot (KiCad's CurrentPlotName())."""
        return self.lib.ngSpice_CurPlot().decode()

    def vec(self, name):
        """Fetch one vector by name exactly as KiCad does (ngGet_Vec_Info(name),
        current plot, no plot prefix).  Returns None when ngspice does not know it."""
        p = self.lib.ngGet_Vec_Info(name.encode())
        if not p:
            return None
        info = p.contents
        ln = info.vlength
        if info.vrealdata:
            return np.ctypeslib.as_array(info.vrealdata, (ln,)).copy()
        if info.vcompdata:
            a = np.ctypeslib.as_array(info.vcompdata, (ln * 2,)).copy()
            return a[0::2] + 1j * a[1::2]
        return None
