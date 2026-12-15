import tkinter as tk
import tkinter.font

import customtkinter as ctk

import joust
from npc import TENDENCY_ORDER

from . import presenter

HIGHLIGHT = "#e0a800"
ERROR = "tomato"
AUTO_ROLL_CAP = 5000  # stops a match that can never end (e.g. both AC unreachable) from freezing the UI


def show_text(master, title, text):
    window = ctk.CTkToplevel(master)
    window.title(title)
    window.geometry("520x420")
    box = ctk.CTkTextbox(window)
    box.pack(fill="both", expand=True, padx=8, pady=8)
    box.insert("1.0", text)
    box.configure(state="disabled")
    window.after(100, window.lift)


class BracketCanvas(ctk.CTkFrame):
    """Single-elimination bracket drawn left to right; clicking a match box calls `on_click(cell)`."""

    CELL_W, CELL_H = 290, 54
    GAP_X, UNIT = 52, 72
    PAD, HEADER = 20, 30
    MAX_CHARS = 18

    PALETTES = {
        "Dark": dict(bg="#2b2b2b", box="#333333", line="#6b6b6b", text="#e6e6e6", dim="#8a8a8a", win="#4d4215"),
        "Light": dict(bg="#ebebeb", box="#ffffff", line="#9a9a9a", text="#1a1a1a", dim="#8a8a8a", win="#fff0b8"),
    }

    def __init__(self, master, on_click):
        super().__init__(master)
        self._on_click = on_click
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        v_bar = ctk.CTkScrollbar(self, orientation="vertical", command=self.canvas.yview)
        v_bar.grid(row=0, column=1, sticky="ns")
        h_bar = ctk.CTkScrollbar(self, orientation="horizontal", command=self.canvas.xview)
        h_bar.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(yscrollcommand=v_bar.set, xscrollcommand=h_bar.set)
        base = tk.font.nametofont("TkDefaultFont")
        self.font = base.copy()
        self.font.configure(size=10)
        self.bold = base.copy()
        self.bold.configure(size=10, weight="bold")
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self.canvas.xview_scroll(-1 if e.delta > 0 else 1, "units"))

    def _short(self, text):
        return text if len(text) <= self.MAX_CHARS else text[: self.MAX_CHARS - 1] + "..."

    def draw(self, tournament):
        canvas = self.canvas
        canvas.delete("all")
        colors = self.PALETTES["Dark" if ctk.get_appearance_mode() == "Dark" else "Light"]
        canvas.configure(bg=colors["bg"])
        rounds, third = presenter.bracket_layout(tournament)
        w, h = self.CELL_W, self.CELL_H

        def left(r):
            return self.PAD + r * (w + self.GAP_X)

        centers = []
        for r, cells in enumerate(rounds):
            if r == 0:
                centers.append([self.PAD + self.HEADER + i * self.UNIT + h / 2 for i in range(len(cells))])
            else:
                prev = centers[r - 1]
                centers.append([(prev[2 * i] + prev[2 * i + 1]) / 2 for i in range(len(cells))])

        for r, cells in enumerate(rounds):
            canvas.create_text(
                left(r) + w / 2, self.PAD, text=tournament.round_name(r), fill=colors["dim"], font=self.bold,
            )
            for i, cell in enumerate(cells):
                if r > 0:
                    x_feed = left(r - 1) + w
                    x_mid = x_feed + self.GAP_X / 2
                    y_top, y_bottom = centers[r - 1][2 * i], centers[r - 1][2 * i + 1]
                    for y in (y_top, y_bottom):
                        canvas.create_line(x_feed, y, x_mid, y, fill=colors["line"])
                    canvas.create_line(x_mid, y_top, x_mid, y_bottom, fill=colors["line"])
                    canvas.create_line(x_mid, centers[r][i], left(r), centers[r][i], fill=colors["line"])
                self._draw_cell(cell, left(r), centers[r][i] - h / 2, colors)

        final_y = centers[-1][0]
        if tournament.champion is not None:
            x = left(len(rounds) - 1) + w + self.GAP_X
            canvas.create_line(x - self.GAP_X, final_y, x, final_y, fill=colors["line"])
            canvas.create_rectangle(x, final_y - h / 2, x + w, final_y + h / 2, fill=colors["win"], outline=HIGHLIGHT, width=2)
            canvas.create_text(x + w / 2, final_y - 11, text="CHAMPION", fill=colors["dim"], font=self.font)
            canvas.create_text(
                x + w / 2, final_y + 9, text=self._short(tournament.champion.name), fill=colors["text"], font=self.bold,
            )

        bottom = centers[0][-1] + h / 2
        if third is not None:
            y = max(final_y + 1.5 * self.UNIT, final_y + h)
            canvas.create_text(
                left(len(rounds) - 1) + w / 2, y - h / 2 - 12, text="Third place", fill=colors["dim"], font=self.bold,
            )
            self._draw_cell(third, left(len(rounds) - 1), y - h / 2, colors)
            bottom = max(bottom, y + h / 2)

        right = left(len(rounds) - 1) + w + (self.GAP_X + w if tournament.champion is not None else 0)
        canvas.configure(scrollregion=(0, 0, right + self.PAD, bottom + self.PAD))

    def _draw_cell(self, cell, x, y, colors):
        canvas, w, h = self.canvas, self.CELL_W, self.CELL_H
        tag = f"cell-{cell.round}-{cell.index}-{id(cell)}"
        clickable = cell.playable or (cell.match is not None and cell.match.result is not None)
        outline, width = (HIGHLIGHT, 2) if cell.playable else (colors["line"], 1)
        canvas.create_rectangle(x, y, x + w, y + h, fill=colors["box"], outline=outline, width=width, tags=tag)
        canvas.create_line(x, y + h / 2, x + w, y + h / 2, fill=colors["line"], tags=tag)
        for row, (name, side, price) in enumerate(((cell.a, "a", cell.odds_a), (cell.b, "b", cell.odds_b))):
            top = y + row * h / 2
            won = cell.winner == side
            pending_slot = name in ("TBD", "BYE")
            if won:
                canvas.create_rectangle(x + 1, top + 1, x + w - 1, top + h / 2 - 1, fill=colors["win"], outline="", tags=tag)
            if cell.winner is None or won:
                fill = colors["dim"] if pending_slot else colors["text"]
            else:
                fill = colors["dim"]
            canvas.create_text(
                x + 8, top + h / 4, text=self._short(name), anchor="w", fill=fill,
                font=self.bold if won else self.font, tags=tag,
            )
            if price:
                canvas.create_text(
                    x + w - 8, top + h / 4, text=price, anchor="e",
                    fill=colors["text"] if won else colors["dim"], font=self.bold if won else self.font, tags=tag,
                )
        if clickable:
            canvas.tag_bind(tag, "<Button-1>", lambda _e, c=cell: self._on_click(c))
            canvas.tag_bind(tag, "<Enter>", lambda _e: canvas.configure(cursor="hand2"))
            canvas.tag_bind(tag, "<Leave>", lambda _e: canvas.configure(cursor=""))


class TendencyTable(ctk.CTkFrame):
    """An NPC's maneuver d100 ranges, with a lookup for a physically rolled d100."""

    HEADERS = ("Maneuver", "d100", "Share", "Effects")

    def __init__(self, master):
        super().__init__(master)
        self.npc = None
        self._rows = []
        self.columnconfigure(0, weight=1)

        self.title = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=16, weight="bold"))
        self.title.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 0))
        self.summary = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=440)
        self.summary.grid(row=1, column=0, sticky="ew", padx=10)

        self.grid_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.grid_frame.grid(row=2, column=0, sticky="ew", padx=6, pady=4)
        self.grid_frame.columnconfigure(3, weight=1)

        self.lookup = lookup = ctk.CTkFrame(self, fg_color="transparent")
        lookup.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 8))
        ctk.CTkLabel(lookup, text="Rolled d100:").pack(side="left")
        self.lookup_entry = ctk.CTkEntry(lookup, width=60)
        self.lookup_entry.pack(side="left", padx=6)
        self.lookup_entry.bind("<KeyRelease>", lambda _event: self._lookup())
        self.lookup_result = ctk.CTkLabel(lookup, text="")
        self.lookup_result.pack(side="left")
        self._default_color = self.lookup_result.cget("text_color")
        self.set_npc(None)

    def set_npc(self, npc):
        self.npc = npc
        self.lookup_entry.delete(0, "end")
        self.lookup_result.configure(text="", text_color=self._default_color)
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self._rows = []
        self.title.configure(text=presenter.display_name(npc) if npc else "No NPC selected")
        self.summary.configure(text=presenter.npc_summary(npc) if npc else "")
        if npc is None:
            return

        # A PC picks maneuvers, so there is no d100 table to look up.
        if npc.pc:
            self.lookup.grid_remove()
            headers = ("Maneuver", "", "", "Effects")
            rows = [
                (presenter.MANEUVER_LABELS[name], "", "", presenter.maneuver_effects(name))
                for name in joust.MANEUVERS
            ]
        else:
            self.lookup.grid()
            headers = self.HEADERS
            rows = presenter.tendency_rows(npc)

        for column, header in enumerate(headers):
            ctk.CTkLabel(self.grid_frame, text=header, anchor="w", font=ctk.CTkFont(weight="bold")).grid(
                row=0, column=column, sticky="w", padx=6
            )
        for row, values in enumerate(rows, start=1):
            labels = []
            for column, value in enumerate(values):
                label = ctk.CTkLabel(self.grid_frame, text=value, anchor="w")
                label.grid(row=row, column=column, sticky="w", padx=6)
                labels.append(label)
            self._rows.append(labels)

    def _highlight(self, index):
        for i, labels in enumerate(self._rows):
            for label in labels:
                label.configure(text_color=HIGHLIGHT if i == index else self._default_color)

    def _lookup(self):
        text = self.lookup_entry.get().strip()
        self._highlight(None)
        if not text or self.npc is None:
            self.lookup_result.configure(text="", text_color=self._default_color)
            return
        try:
            roll = presenter.parse_roll(text, 100)
        except ValueError as error:
            self.lookup_result.configure(text=str(error), text_color=ERROR)
            return
        name = joust.maneuver_from_roll(self.npc.tendencies, roll)
        self.lookup_result.configure(text=f"= {presenter.MANEUVER_LABELS[name]}", text_color=HIGHLIGHT)
        self._highlight(TENDENCY_ORDER.index(name))


class MatchPlayer(ctk.CTkFrame):
    """Plays a MatchSession one roll at a time, each answered by a typed die result or an auto-roll."""

    def __init__(self, master, on_finished=None, finish_text="Done", on_roll=None, on_cancel=None):
        super().__init__(master)
        self.session = None
        self._on_finished = on_finished
        self._on_roll = on_roll
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        tables = ctk.CTkFrame(self, fg_color="transparent")
        tables.grid(row=0, column=0, sticky="ew")
        tables.columnconfigure((0, 1), weight=1, uniform="tables")
        self.table_a = TendencyTable(tables)
        self.table_a.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.table_b = TendencyTable(tables)
        self.table_b.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        self.score = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=15, weight="bold"))
        self.score.grid(row=1, column=0, sticky="ew", padx=10, pady=(8, 0))

        self.roll_frame = ctk.CTkFrame(self)
        self.roll_frame.grid(row=2, column=0, sticky="ew", pady=6)
        self.roll_frame.columnconfigure(0, weight=1)
        self.prompt = ctk.CTkLabel(self.roll_frame, text="", anchor="w", font=ctk.CTkFont(size=15, weight="bold"))
        self.prompt.grid(row=0, column=0, columnspan=5, sticky="ew", padx=10, pady=(8, 0))
        self.formula = ctk.CTkLabel(self.roll_frame, text="", anchor="w", justify="left", wraplength=700)
        self.formula.grid(row=1, column=0, columnspan=5, sticky="ew", padx=10)

        self.entry = ctk.CTkEntry(self.roll_frame, width=80, placeholder_text="die roll")
        self.entry.grid(row=2, column=0, sticky="w", padx=10, pady=8)
        self.entry.bind("<Return>", lambda _event: self._submit())
        self.entry.bind("<KeyRelease>", lambda _event: self._preview())
        self.enter_button = ctk.CTkButton(self.roll_frame, text="Enter roll", width=90, command=self._submit)
        self.enter_button.grid(row=2, column=1, padx=4)
        self.auto_button = ctk.CTkButton(self.roll_frame, text="Auto-roll", width=90, command=self._auto)
        self.auto_button.grid(row=2, column=2, padx=4)
        self.rest_button = ctk.CTkButton(self.roll_frame, text="Auto-roll rest", width=110, command=self._auto_rest)
        self.rest_button.grid(row=2, column=3, padx=4)
        if on_cancel:
            ctk.CTkButton(
                self.roll_frame, text="Abandon match", width=110, fg_color="firebrick", hover_color="#8b1a1a",
                command=on_cancel,
            ).grid(row=2, column=4, padx=(4, 10))
        self.preview = ctk.CTkLabel(self.roll_frame, text="", anchor="w")
        self.preview.grid(row=3, column=0, columnspan=5, sticky="ew", padx=10, pady=(0, 8))
        self._default_color = self.preview.cget("text_color")

        self.choice_frame = ctk.CTkFrame(self.roll_frame, fg_color="transparent")
        self.choice_frame.grid(row=4, column=0, columnspan=5, sticky="ew", padx=10, pady=(0, 8))
        for index, name in enumerate(joust.MANEUVERS):
            ctk.CTkButton(
                self.choice_frame, text=presenter.MANEUVER_LABELS[name], width=110,
                command=lambda i=index + 1: self._submit_value(i),
            ).grid(row=index // 3, column=index % 3, padx=4, pady=3)
        self.choice_frame.grid_remove()

        self.result_frame = ctk.CTkFrame(self)
        self.result_frame.grid(row=3, column=0, sticky="ew", pady=6)
        self.result_label = ctk.CTkLabel(self.result_frame, text="", anchor="w", font=ctk.CTkFont(size=15, weight="bold"))
        self.result_label.pack(side="left", padx=10, pady=8)
        if on_finished:
            ctk.CTkButton(self.result_frame, text=finish_text, command=self._finish).pack(side="right", padx=10)

        self.log = ctk.CTkTextbox(self, height=180)
        self.log.grid(row=4, column=0, sticky="nsew", pady=(0, 4))
        self.log.configure(state="disabled")

    def load(self, session):
        self.session = session
        self.table_a.set_npc(session.a.npc)
        self.table_b.set_npc(session.b.npc)
        if session.has_pc:
            session.auto_until_manual()
            if self._on_roll:
                self._on_roll()
        self.refresh()

    def refresh(self):
        session = self.session
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("1.0", "\n".join(session.log))
        self.log.see("end")
        self.log.configure(state="disabled")
        self.score.configure(
            text=f"{session.a.name} {session.a.hits}  -  {session.b.name} {session.b.hits}"
            f"     first to {session.lance_limit} lances, pass {session.passes}"
        )

        if session.result is None:
            self.result_frame.grid_remove()
            self.roll_frame.grid()
            request = session.request
            self.prompt.configure(text=request.prompt)
            choosing = request.kind == "maneuver_choice"
            for widget in (self.entry, self.enter_button):
                widget.grid_remove() if choosing else widget.grid()
            self.choice_frame.grid() if choosing else self.choice_frame.grid_remove()
            self.auto_button.configure(state="disabled" if request.manual else "normal")
            self.rest_button.configure(text="Auto-roll NPC dice" if session.has_pc else "Auto-roll rest")
            formula = presenter.request_formula(request)
            if choosing:
                formula += "\n" + "\n".join(
                    f"{presenter.MANEUVER_LABELS[n]}: {presenter.maneuver_effects(n)}" for n in joust.MANEUVERS
                )
            if request.kind == "injury":
                formula += f"\n{presenter.INJURY_TABLE}"
            self.formula.configure(text=formula)
            self.entry.delete(0, "end")
            self.preview.configure(text="", text_color=self._default_color)
            self.entry.focus_set()
        else:
            self.roll_frame.grid_remove()
            result = session.result
            self.result_label.configure(
                text=f"{result.winner.name} wins: {result.reason}, {result.passes} passes"
            )
            self.result_frame.grid()

    def _preview(self):
        text = self.entry.get().strip()
        request = self.session.request
        if not text or request is None:
            self.preview.configure(text="", text_color=self._default_color)
            return
        try:
            value = presenter.parse_roll(text, request.sides)
        except ValueError as error:
            self.preview.configure(text=str(error), text_color=ERROR)
            return
        self.preview.configure(text=f"-> {presenter.roll_preview(request, value)}", text_color=HIGHLIGHT)

    def _after_roll(self):
        self.refresh()
        if self._on_roll:
            self._on_roll()

    def _submit(self):
        if self.session.result is not None:
            return
        try:
            value = presenter.parse_roll(self.entry.get(), self.session.request.sides)
        except ValueError as error:
            self.preview.configure(text=str(error), text_color=ERROR)
            return
        self._submit_value(value)

    def _submit_value(self, value):
        if self.session.result is not None:
            return
        self.session.submit(value)
        if self.session.has_pc:
            self.session.auto_until_manual()
        self._after_roll()

    def _auto(self):
        if self.session.result is None and not self.session.request.manual:
            self.session.auto()
            self._after_roll()

    def _auto_rest(self):
        self.session.auto_until_manual(AUTO_ROLL_CAP)
        self._after_roll()

    def _finish(self):
        self._on_finished()
