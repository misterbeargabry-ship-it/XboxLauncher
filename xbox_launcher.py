"""
Xbox Launcher - configurazione iniziale stile Xbox, home con i tuoi giochi e scelta controller.
Avvia i dump dei giochi (Xbox 360 / Xbox originale) tramite un emulatore gia' installato
(Xenia, xemu...). Il launcher non include ne' giochi ne' emulatori.

Requisiti: Python 3.9+ su Windows. Avvio: python xbox_launcher.py
Comandi: frecce + Invio / Esc / Canc, oppure controller (XInput). F11 = schermo intero.
"""
import ctypes
import json
import os
import queue
import socket
import subprocess
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launcher_config.json")
BG, PANEL, TEXT, DIM, GREEN = "#0f1311", "#1c221e", "#eaf0ec", "#8c978f", "#107C10"
ACC = ["#2fd13f", "#2d7df6", "#a24dff", "#8fd61a"]
PAL = ["#1f6f43", "#7a2e8e", "#a34a1d", "#1d5fa3", "#8a1f3d", "#4a5d23"]
GL = {"xbox": dict(ok="A", back="B", x="X", y="Y", menu="☰"),
      "ps5": dict(ok="✕", back="○", x="□", y="△", menu="≡")}
EXT = (".iso", ".xex", ".xbe", ".zar", ".xiso")
N_VIS = 7


def F(n, b=False):
    return ("Segoe UI", n, "bold" if b else "normal")


def load():
    try:
        with open(CFG, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    for k, v in dict(setup=False, lang="Italiano", region="Italia", tz="(UTC+01:00) Roma, Madrid, Parigi",
                     net="Wi-Fi", wifi="TP-Link_5GHz", privacy="Consenti solo le funzionalità essenziali",
                     theme=0, ctrl="xbox", emulator="", args="", conv="", conv_args="-r {file}", games=[]).items():
        d.setdefault(k, v)
    return d


class XS(ctypes.Structure):
    _fields_ = [("pk", ctypes.c_uint32), ("btn", ctypes.c_uint16), ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                ("lx", ctypes.c_short), ("ly", ctypes.c_short), ("rx", ctypes.c_short), ("ry", ctypes.c_short)]


class App(tk.Tk):
    def __init__(s):
        super().__init__()
        s.title("Xbox Launcher")
        s.geometry("1180x660")
        s.minsize(980, 600)
        s.configure(bg=BG)
        s.cfg = load()
        s.accent = ACC[s.cfg["theme"]]
        s.rows, s.pos, s.back, s.tok, s.gr, s.hs, s.proc = [], [0, 0], None, 0, -1, None, None
        s.q = queue.Queue()
        s.body = tk.Frame(s, bg=BG)
        s.body.pack(fill="both", expand=True)
        s.foot = tk.Label(s, bg=BG, fg=DIM, anchor="e", font=F(10))
        s.foot.pack(fill="x", padx=24, pady=8)
        for key, k in {"<Up>": "up", "<Down>": "down", "<Left>": "left", "<Right>": "right",
                       "<Return>": "ok", "<Escape>": "back", "<Delete>": "x", "<c>": "y"}.items():
            s.bind(key, lambda e, k=k: s.nav(k))
        s.bind("<F11>", lambda e: s.attributes("-fullscreen", not s.attributes("-fullscreen")))
        threading.Thread(target=s.pad, daemon=True).start()
        s.tick()
        s.w_boot() if not s.cfg["setup"] else s.home()

    # ---------- infrastruttura ----------
    def save(self):
        with open(CFG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2, ensure_ascii=False)

    def tick(s):
        try:
            while True:
                try:
                    s.q.get_nowait()()
                except queue.Empty:
                    break
                except Exception:
                    pass
        finally:
            s.after(30, s.tick)

    def pad(s):
        try:
            dll = ctypes.windll.xinput1_4
        except Exception:
            return
        prev = 0
        masks = [(1, "up"), (2, "down"), (4, "left"), (8, "right"), (0x1000, "ok"), (0x2000, "back"), (0x4000, "x"), (0x8000, "y")]
        while True:
            try:
                st = XS()
                if dll.XInputGetState(0, ctypes.byref(st)) == 0:
                    b = st.btn
                    b |= (1 if st.ly > 16000 else 0) | (2 if st.ly < -16000 else 0)
                    b |= (4 if st.lx < -16000 else 0) | (8 if st.lx > 16000 else 0)
                    new = b & ~prev
                    for m, k in masks:
                        if new & m:
                            s.q.put(lambda k=k: s.nav(k))
                    prev = b
            except Exception:
                pass
            time.sleep(0.03)

    def later(s, ms, fn):
        t = s.tok
        s.after(ms, lambda: fn() if s.tok == t else None)

    def page(s, title, sub=None, back=None):
        for w in s.body.winfo_children():
            w.destroy()
        s.rows, s.pos, s.back, s.gr, s.hs = [], [0, 0], back, -1, None
        s.tok += 1
        f = tk.Frame(s.body, bg=BG)
        f.pack(fill="both", expand=True, padx=70, pady=36)
        if title:
            tk.Label(f, text=title, bg=BG, fg=TEXT, font=F(26, True)).pack(anchor="w")
        if sub:
            tk.Label(f, text=sub, bg=BG, fg=DIM, font=F(12), justify="left").pack(anchor="w", pady=(2, 16))
        s.hint()
        return f

    def hint(s, extra=""):
        g = GL[s.cfg["ctrl"]]
        s.foot.config(text=f"{g['back']}  Indietro        {g['ok']}  Seleziona{extra}")

    def reg(s, w, act, row=True):
        w._act = act
        if row or not s.rows:
            s.rows.append([w])
        else:
            s.rows[-1].append(w)
        w.bind("<Button-1>", lambda e: act())

    def item(s, p, text, act, w=40, acc=False, pack=True):
        l = tk.Label(p, text=text, width=w, anchor="w", padx=14, pady=8, bg=GREEN if acc else PANEL, fg=TEXT,
                     font=F(13), highlightthickness=3, highlightbackground=BG)
        s.reg(l, act)
        if pack:
            l.pack(anchor="w", pady=2)
        return l

    def nextbtn(s, f, fn, text="Avanti  ›"):
        b = s.item(f, text, fn, w=14, acc=True, pack=False)
        b.pack(anchor="w", pady=18)
        return b

    def paint(s):
        for r, row in enumerate(s.rows):
            for c, w in enumerate(row):
                w.configure(highlightbackground="white" if [r, c] == s.pos else BG)

    def nav(s, k):
        if s.proc and s.proc.poll() is None:
            return  # emulatore in esecuzione: ignora input
        if k == "back":
            if s.back:
                s.back()
            return
        if not s.rows:
            return
        r, c = s.pos
        c = min(c, len(s.rows[r]) - 1)
        if k == "ok":
            s.rows[r][c]._act()
            return
        if k in ("x", "y"):
            fn = getattr(s.rows[r][c], "_" + k, None)
            if fn:
                fn()
            return
        if k in ("left", "right") and r == s.gr:
            d = -1 if k == "left" else 1
            if (d < 0 and c == 0) or (d > 0 and c == len(s.rows[r]) - 1):
                if s.hs:
                    s.hs(d)
                return
        if k == "up":
            r = max(0, r - 1)
        elif k == "down":
            r = min(len(s.rows) - 1, r + 1)
        elif k == "left":
            c = max(0, c - 1)
        elif k == "right":
            c = min(len(s.rows[r]) - 1, c + 1)
        s.pos = [r, min(c, len(s.rows[r]) - 1)]
        s.paint()

    # ---------- schermate di avvio ----------
    def logo(s, f, size=110):
        c = tk.Canvas(f, width=size, height=size, bg=BG, highlightthickness=0)
        c.create_oval(4, 4, size - 4, size - 4, fill="white", outline="")
        c.create_text(size // 2, size // 2, text="X", font=F(size // 2, True), fill=BG)
        return c

    def splash(s, main, sub, ms, nxt):
        f = s.page(None)
        s.logo(f).pack(pady=(100, 12))
        tk.Label(f, text=main, bg=BG, fg=TEXT, font=F(30, True)).pack()
        tk.Label(f, text=sub, bg=BG, fg=DIM, font=F(13)).pack(pady=6)
        s.foot.config(text="")
        s.later(ms, nxt)

    def lst(s, title, sub, opts, key, nxt, back):
        f = s.page(title, sub, back)
        if s.cfg.get(key) not in opts:
            s.cfg[key] = opts[0]
        lab = {}

        def mark():
            for o, l in lab.items():
                l.configure(bg=s.accent if o == s.cfg[key] else PANEL)

        def pick(o):
            s.cfg[key] = o
            s.save()
            mark()
            s.pos = [len(opts), 0]
            s.paint()

        for o in opts:
            lab[o] = s.item(f, o, lambda o=o: pick(o))
        mark()
        s.nextbtn(f, nxt)
        s.pos = [opts.index(s.cfg[key]), 0]
        s.paint()

    def w_boot(s):
        s.splash("XBOX", "", 1300, s.w_hi)

    def w_hi(s):
        s.splash("Benvenuto in Xbox", "Prepariamo la console…", 1600, s.w_intro)

    def w_intro(s):
        f = s.page("Configurazione iniziale", "Segui le istruzioni per configurare la tua Xbox.")
        s.nextbtn(f, s.w_lang)

    def w_lang(s):
        s.lst("Scegli la lingua", None, ["Italiano", "English", "Français", "Deutsch", "Español", "Português (Brasil)"],
              "lang", s.w_region, s.w_intro)

    def w_region(s):
        s.lst("Imposta la tua regione", None, ["Italia", "Albania", "Andorra", "Austria", "Belgio",
                                               "Bosnia ed Erzegovina", "Francia", "Germania", "Spagna", "Svizzera"],
              "region", s.w_tz, s.w_lang)

    def w_tz(s):
        s.lst("Imposta il fuso orario", None, ["(UTC+01:00) Roma, Madrid, Parigi", "(UTC+00:00) Londra, Lisbona",
                                               "(UTC+02:00) Atene, Helsinki", "(UTC-05:00) New York"],
              "tz", s.w_net, s.w_region)

    def w_net(s):
        s.lst("Configura la connessione di rete", "Come vuoi connettere la tua Xbox?",
              ["Wi-Fi", "Cavo di rete", "Salta per ora"], "net", s.net_route, s.w_tz)

    def net_route(s):
        {"Wi-Fi": s.w_wifi, "Cavo di rete": s.w_check}.get(s.cfg["net"], s.w_priv)()

    def w_wifi(s):
        s.lst("Seleziona la tua rete Wi-Fi", None, ["TP-Link_5GHz", "Vodafone-3276", "TIM-4G", "FASTWEB-1a2b3c", "Altro…"],
              "wifi", s.w_pass, s.w_net)

    def w_pass(s):
        f = s.page("Inserisci la password", None, s.w_wifi)
        e = tk.Entry(f, show="•", font=F(16), width=28, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat")
        e.pack(anchor="w", pady=8, ipady=8)
        e.focus_set()
        s.item(f, "Mostra password", lambda: e.config(show="" if e.cget("show") else "•"), w=20)
        s.nextbtn(f, s.w_check)
        e.bind("<Return>", lambda ev: (s.w_check(), "break")[1])
        s.pos = [1, 0]
        s.paint()

    def w_check(s):
        f = s.page("Verifica la connessione", None, s.w_net)
        msg = tk.Label(f, text="Verifica in corso…", bg=BG, fg=DIM, font=F(16))
        msg.pack(anchor="w", pady=30)
        t = s.tok

        def work():
            try:
                socket.create_connection(("1.1.1.1", 443), 3).close()
                ok = True
            except OSError:
                ok = False
            s.q.put(lambda: show(ok))

        def show(ok):
            if s.tok != t:
                return
            msg.config(text="✓  Sei connesso a Internet!" if ok else "Nessuna connessione rilevata. Puoi continuare lo stesso.",
                       fg=s.accent if ok else TEXT)
            s.nextbtn(f, s.w_priv)
            s.paint()

        threading.Thread(target=work, daemon=True).start()

    def w_priv(s):
        s.lst("Impostazioni privacy", "Puoi cambiare queste impostazioni in qualsiasi momento.",
              ["Consenti solo le funzionalità essenziali", "Consenti tutte le funzionalità"],
              "privacy", s.w_theme, s.w_net)

    def w_theme(s):
        s.theme(s.w_done, s.w_priv)

    def theme(s, nxt, back):
        f = s.page("Personalizza la tua Xbox", "Scegli un tema per la console.", back)
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=10)
        tiles = []

        def mark():
            for i, t in enumerate(tiles):
                t.config(text="✓" if i == s.cfg["theme"] else "")

        def pick(i):
            s.cfg["theme"], s.accent = i, ACC[i]
            s.save()
            mark()

        for i, col in enumerate(ACC):
            t = tk.Label(row, bg=col, fg="white", font=F(26, True), width=8, height=3,
                         highlightthickness=3, highlightbackground=BG)
            t.pack(side="left", padx=6)
            s.reg(t, lambda i=i: pick(i), row=(i == 0))
            tiles.append(t)
        mark()
        s.nextbtn(f, nxt)
        s.pos = [0, s.cfg["theme"]]
        s.paint()

    def w_done(s):
        f = s.page("Configurazione completata!", "La tua Xbox è pronta per l'uso.")
        c = tk.Canvas(f, width=110, height=110, bg=BG, highlightthickness=0)
        c.create_oval(5, 5, 105, 105, outline=s.accent, width=5)
        c.create_text(55, 55, text="✓", font=F(48, True), fill=s.accent)
        c.pack(anchor="w", pady=10)
        s.cfg["setup"] = True
        s.save()
        s.item(f, "Continua", lambda: s.ctrl_choice(lambda: s.splash(
            "Configurazione completata!", "Buon divertimento con la tua Xbox.", 1800, s.home), None),
            w=14, acc=True)

    # ---------- controller ----------
    def ctrl_choice(s, nxt, back):
        f = s.page("Scegli il controller", "Cambiano solo i simboli dei pulsanti: il launcher resta uguale.", back)
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=10)
        for i, (k, name, sample) in enumerate([("xbox", "Controller Xbox", "A   B   X   Y\nLB  RB  LT  RT"),
                                               ("ps5", "Controller PS5", "✕   ○   □   △\nL1  R1  L2  R2")]):
            t = tk.Label(row, text=f"{name}\n\n{sample}", justify="left", anchor="nw", padx=18, pady=18,
                         bg=s.accent if s.cfg["ctrl"] == k else PANEL, fg=TEXT, font=F(15), width=22, height=6,
                         highlightthickness=3, highlightbackground=BG)
            t.pack(side="left", padx=8)
            s.reg(t, lambda k=k: s.set_ctrl(k, nxt, back), row=(i == 0))
        s.pos = [0, 0 if s.cfg["ctrl"] == "xbox" else 1]
        s.paint()

    def set_ctrl(s, k, nxt, back):
        s.cfg["ctrl"] = k
        s.save()
        g = GL[k]
        f = s.page("Comandi del launcher", None, lambda: s.ctrl_choice(nxt, back))
        for lab, key in [("Seleziona", "ok"), ("Indietro", "back"), ("Rimuovi gioco", "x")]:
            tk.Label(f, text=f"{g[key]}   {lab}", bg=BG, fg=TEXT, font=F(18)).pack(anchor="w", pady=4)
        if k == "ps5":
            tk.Label(f, text="Su Windows il controller PS5 funziona con Steam Input o DS4Windows,\n"
                             "che lo fanno apparire come controller Xbox.", bg=BG, fg=DIM, font=F(12),
                     justify="left").pack(anchor="w", pady=14)
        s.nextbtn(f, nxt)

    # ---------- home ----------
    def home(s, off=0, pos=None):
        f = s.page(None)
        f.pack_configure(padx=50, pady=20)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="●  Xbox", bg=BG, fg=TEXT, font=F(16, True)).pack(side="left")
        clk = tk.Label(top, bg=BG, fg=TEXT, font=F(13))
        clk.pack(side="right")

        def tickclock():
            clk.config(text=time.strftime("%H:%M"))
            s.later(20000, tickclock)

        tickclock()
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=22)
        for i, (sym, name, act, col) in enumerate([("+", "Carica giochi", s.load_games, GREEN),
                                                  ("▣", "Store", s.store, "#1b4fa0"),
                                                  ("◉", "Controller", lambda: s.ctrl_choice(s.home, s.home), "#2a2f2c"),
                                                  ("⚙", "Impostazioni", s.settings, "#2a2f2c")]):
            t = tk.Label(row, text=f"{sym}\n{name}", bg=col, fg="white", font=F(14, True), width=13, height=4,
                         highlightthickness=3, highlightbackground=BG)
            t.pack(side="left", padx=5)
            s.reg(t, act, row=(i == 0))
        games = s.cfg["games"]
        off = max(0, min(off, max(0, len(games) - N_VIS)))
        tk.Label(f, text="I tuoi giochi", bg=BG, fg=TEXT, font=F(15, True)).pack(anchor="w", pady=(0, 8))
        if not games:
            tk.Label(f, text="Nessun gioco: premi “Carica giochi” per aggiungerne.", bg=BG, fg=DIM,
                     font=F(12)).pack(anchor="w")
        else:
            g = tk.Frame(f, bg=BG)
            g.pack(anchor="w")
            s.gr = len(s.rows)
            for i, p in enumerate(games[off:off + N_VIS]):
                name = os.path.splitext(os.path.basename(p))[0]
                t = tk.Label(g, text=f"{name[:1].upper()}\n\n{name}", wraplength=125, bg=PAL[sum(map(ord, name)) % len(PAL)],
                             fg="white", font=F(12, True), width=14, height=7, highlightthickness=3,
                             highlightbackground=BG)
                t.pack(side="left", padx=5)
                s.reg(t, lambda p=p: s.play(p), row=(i == 0))
                t._x = lambda p=p: s.remove(p)
                t._y = lambda p=p: s.convert(p)
            s.hs = lambda d: s.home(off + d, [s.gr, N_VIS - 1 if d > 0 else 0])
            g2 = GL[s.cfg["ctrl"]]
            s.hint(f"        {g2['x']} / Canc  Rimuovi        {g2['y']} / C  Converti")
        if pos:
            s.pos = pos
        s.paint()

    def load_games(s):
        f = s.page("Carica giochi", "Seleziona i file dei giochi (.iso, .xex, .xbe, .zar, .xiso) dal tuo PC.", s.home)
        s.item(f, "Aggiungi file di gioco", s.add_files)
        s.item(f, "Aggiungi un'intera cartella", s.add_folder)
        s.item(f, "Indietro", s.home)

    def _merge(s, paths):
        n = 0
        for p in paths:
            p = os.path.normpath(p)
            if p not in s.cfg["games"]:
                s.cfg["games"].append(p)
                n += 1
        s.cfg["games"].sort(key=lambda x: os.path.basename(x).lower())
        s.save()
        return n

    def add_files(s):
        ps = filedialog.askopenfilenames(title="Seleziona i giochi",
                                         filetypes=[("File Xbox", " ".join("*" + e for e in EXT)), ("Tutti", "*.*")])
        if ps:
            s._merge(ps)
            s.home()

    def add_folder(s):
        d = filedialog.askdirectory(title="Cartella con i giochi")
        if d:
            s._merge(os.path.join(r, f) for r, _, fs in os.walk(d) for f in fs if f.lower().endswith(EXT))
            s.home()

    def remove(s, p):
        if messagebox.askyesno("Xbox Launcher", "Rimuovere dal launcher?\n(il file non viene cancellato)"):
            s.cfg["games"].remove(p)
            s.save()
            s.home()

    def play(s, p):
        emu = s.cfg["emulator"]
        if not os.path.isfile(emu):
            messagebox.showinfo("Xbox Launcher", "Imposta l'emulatore in Impostazioni, o scaricalo dallo Store.")
            return
        if not os.path.isfile(p):
            messagebox.showerror("Xbox Launcher", f"File non trovato:\n{p}")
            return
        target = ["-dvd_path", p] if "xemu" in os.path.basename(emu).lower() else [p]
        try:
            s.proc = subprocess.Popen([emu] + s.cfg["args"].split() + target, cwd=os.path.dirname(emu))
        except OSError as e:
            messagebox.showerror("Xbox Launcher", f"Impossibile avviare:\n{e}")

    # ---------- store e impostazioni ----------
    def store(s):
        f = s.page("Store", "Emulatori ufficiali. Il launcher non include giochi né emulatori.", s.home)
        for name, url in [("Xenia — Xbox 360  (xenia.jp)", "https://xenia.jp"),
                          ("xemu — Xbox originale  (xemu.app)", "https://xemu.app")]:
            s.item(f, name, lambda u=url: webbrowser.open(u))
        s.item(f, "Indietro", s.home)

    def settings(s):
        f = s.page("Impostazioni", "Generali", s.home)
        s.item(f, "Emulatore:  " + (s.cfg["emulator"] or "non impostato"), s.pick_emu, w=70)
        s.item(f, "Argomenti extra:  " + (s.cfg["args"] or "nessuno"), s.ask_args, w=70)
        s.item(f, "Strumento di conversione:  " + (s.cfg["conv"] or "non impostato"), s.pick_conv, w=70)
        s.item(f, "Argomenti conversione:  " + s.cfg["conv_args"], s.ask_conv_args, w=70)
        s.item(f, "Tema", lambda: s.theme(s.settings, s.settings), w=70)
        s.item(f, "Controller:  " + ("Xbox" if s.cfg["ctrl"] == "xbox" else "PS5"),
               lambda: s.ctrl_choice(s.settings, s.settings), w=70)
        s.item(f, "Rifai la configurazione iniziale", s.redo, w=70)
        s.item(f, "Indietro", s.home, w=70)

    def pick_emu(s):
        p = filedialog.askopenfilename(title="Seleziona l'emulatore", filetypes=[("Eseguibili", "*.exe"), ("Tutti", "*.*")])
        if p:
            s.cfg["emulator"] = os.path.normpath(p)
            s.save()
            s.settings()

    def ask_args(s):
        a = simpledialog.askstring("Argomenti extra", "Opzioni da passare all'emulatore (es. --fullscreen):",
                                   initialvalue=s.cfg["args"], parent=s)
        if a is not None:
            s.cfg["args"] = a.strip()
            s.save()
            s.settings()

    def pick_conv(s):
        p = filedialog.askopenfilename(title="Strumento di conversione (es. extract-xiso.exe)",
                                       filetypes=[("Eseguibili", "*.exe"), ("Tutti", "*.*")])
        if p:
            s.cfg["conv"] = os.path.normpath(p)
            s.save()
            s.settings()

    def ask_conv_args(s):
        a = simpledialog.askstring("Argomenti conversione", "Usa {file} al posto del percorso del gioco:",
                                   initialvalue=s.cfg["conv_args"], parent=s)
        if a and "{file}" in a:
            s.cfg["conv_args"] = a.strip()
            s.save()
            s.settings()

    def convert(s, p):
        tool = s.cfg["conv"]
        if not os.path.isfile(tool):
            messagebox.showinfo("Xbox Launcher", "Imposta prima lo strumento di conversione (es. extract-xiso) in Impostazioni.")
            return
        if not p.lower().endswith(".iso"):
            messagebox.showinfo("Xbox Launcher", "La conversione è disponibile per i file .iso.")
            return
        if not messagebox.askyesno("Xbox Launcher", "Convertire questo gioco?\nConsigliato: tieni una copia del file originale."):
            return
        try:
            pr = s.proc = subprocess.Popen([tool] + [a.replace("{file}", p) for a in s.cfg["conv_args"].split()],
                                           cwd=os.path.dirname(p))
        except OSError as e:
            messagebox.showerror("Xbox Launcher", f"Impossibile avviare lo strumento:\n{e}")
            return

        def wait():
            code = pr.wait()
            s.q.put(lambda: messagebox.showinfo("Xbox Launcher", "Conversione terminata." if code == 0
                                                else f"Conversione fallita (codice {code})."))

        threading.Thread(target=wait, daemon=True).start()

    def redo(s):
        s.cfg["setup"] = False
        s.save()
        s.w_boot()


if __name__ == "__main__":
    App().mainloop()
