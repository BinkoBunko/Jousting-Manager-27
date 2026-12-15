import queue
import threading
from tkinter import filedialog

import customtkinter as ctk

import joust
from npc import TENDENCY_ORDER, Npc
from tournament import SEEDING_METHODS, Tournament

from . import presenter
from .widgets import ERROR, BracketCanvas, MatchPlayer, TendencyTable, show_text


def _message(master, title, text):
    window = ctk.CTkToplevel(master)
    window.title(title)
    window.geometry("360x140")
    ctk.CTkLabel(window, text=text, wraplength=320, justify="left").pack(expand=True, padx=16, pady=12)
    ctk.CTkButton(window, text="OK", command=window.destroy).pack(pady=(0, 12))
    window.after(100, lambda: (window.lift(), window.grab_set()))


def _confirm(master, text, on_yes):
    window = ctk.CTkToplevel(master)
    window.title("Confirm")
    window.geometry("360x140")
    ctk.CTkLabel(window, text=text, wraplength=320, justify="left").pack(expand=True, padx=16, pady=12)
    buttons = ctk.CTkFrame(window, fg_color="transparent")
    buttons.pack(pady=(0, 12))

    def yes():
        window.destroy()
        on_yes()

    ctk.CTkButton(buttons, text="Yes", width=80, command=yes).pack(side="left", padx=6)
    ctk.CTkButton(buttons, text="No", width=80, command=window.destroy).pack(side="left", padx=6)
    window.after(100, lambda: (window.lift(), window.grab_set()))


def export_results(master, record):
    rows = presenter.export_rows(record)
    if not rows:
        _message(master, "Export results", "No matches have been played yet.")
        return
    path = filedialog.asksaveasfilename(
        parent=master, title="Export results", defaultextension=".csv",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if not path:
        return
    try:
        presenter.write_results_csv(path, presenter.event_label(record), rows)
    except OSError as error:
        _message(master, "Export results", f"Could not save the file: {error}")
        return
    _message(master, "Export results", f"Saved {len(rows)} match(es) to {path}")


class MatchEditDialog(ctk.CTkToplevel):
    """Force a winner, change the finish or add a note; all are saved with the tournament."""

    UNDECIDED = "Not decided"

    def __init__(self, master, tournament, match, on_save):
        super().__init__(master)
        self.title("Edit match")
        self.geometry("400x300")
        self._tournament, self._match, self._on_save = tournament, match, on_save
        # Same-name entrants still need distinct labels.
        self._entrants = {match.a.name: match.a, match.b.name: match.b}
        if match.a.name == match.b.name:
            self._entrants = {f"{match.a.name} (top)": match.a, f"{match.b.name} (bottom)": match.b}
        derived = presenter.finish_from_reason(match.result.reason) if match.result else "Other"
        ctk.CTkLabel(self, text=f"{match.a.name} vs {match.b.name}").pack(pady=(12, 6))
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(padx=12)
        ctk.CTkLabel(form, text="Winner").grid(row=0, column=0, sticky="w", pady=4)
        choices = list(self._entrants) if match.winner else [self.UNDECIDED, *self._entrants]
        self.winner = ctk.CTkOptionMenu(form, values=choices, width=200)
        self.winner.set(self._label(match.winner) if match.winner else self.UNDECIDED)
        self.winner.grid(row=0, column=1, padx=8, pady=4)
        ctk.CTkLabel(form, text="Finish").grid(row=1, column=0, sticky="w", pady=4)
        self.finish = ctk.CTkOptionMenu(form, values=list(presenter.FINISH_OPTIONS), width=200)
        self.finish.set(match.finish or derived)
        self.finish.grid(row=1, column=1, padx=8, pady=4)
        ctk.CTkLabel(form, text="Notes").grid(row=2, column=0, sticky="w", pady=4)
        self.notes = ctk.CTkEntry(form, width=200)
        self.notes.insert(0, match.notes)
        self.notes.grid(row=2, column=1, padx=8, pady=4)
        self.error = ctk.CTkLabel(self, text="", text_color=ERROR, wraplength=360, justify="left")
        self.error.pack(padx=12)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(pady=8)
        ctk.CTkButton(buttons, text="Cancel", width=80, command=self.destroy).pack(side="left", padx=6)
        ctk.CTkButton(buttons, text="Save", width=80, command=self._save).pack(side="left", padx=6)
        self.after(100, lambda: (self.lift(), self.grab_set()))

    def _label(self, npc):
        return next(label for label, n in self._entrants.items() if n is npc)

    def _save(self):
        match = self._match
        picked = self._entrants.get(self.winner.get())
        if picked is not None and picked is not match.winner:
            try:
                self._tournament.force_win(match, picked)
            except (ValueError, RuntimeError) as error:
                self.error.configure(text=str(error))
                return
        derived = presenter.finish_from_reason(match.result.reason) if match.result else "Other"
        choice = self.finish.get()
        match.finish = None if choice == derived else choice
        match.notes = self.notes.get().strip()
        self.destroy()
        self._on_save()


class NpcForm(ctk.CTkToplevel):
    def __init__(self, master, existing, on_save):
        super().__init__(master)
        self.title("Edit NPC" if existing else "New NPC")
        self.existing = existing
        self._on_save = on_save
        values = presenter.form_values(existing or Npc(None, None, None))
        self.entries = {}

        labels = {
            "name": "Name", "race": "Race", "nationality": "Nationality", "strength": "Strength",
            "animalHandling": "Animal Handling", "ac": "AC", "proficiency": "Proficiency",
        }
        for row, key in enumerate(presenter.FORM_FIELDS):
            ctk.CTkLabel(self, text=labels[key], anchor="w").grid(row=row, column=0, sticky="w", padx=12, pady=3)
            entry = ctk.CTkEntry(self, width=220)
            entry.insert(0, values[key])
            entry.grid(row=row, column=1, sticky="w", padx=12, pady=3)
            self.entries[key] = entry

        row = len(presenter.FORM_FIELDS)
        self.shield = ctk.CTkCheckBox(self, text="Shield proficient")
        if values["shield"]:
            self.shield.select()
        self.shield.grid(row=row, column=1, sticky="w", padx=12, pady=3)
        self.pc = ctk.CTkCheckBox(self, text="Player character (player rolls)", command=self._update_total)
        if values["pc"]:
            self.pc.select()
        self.pc.grid(row=row, column=0, sticky="w", padx=12, pady=3)

        ctk.CTkLabel(self, text="Tendencies (d100 faces)", font=ctk.CTkFont(weight="bold")).grid(
            row=row + 1, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 0)
        )
        for offset, key in enumerate(TENDENCY_ORDER, start=row + 2):
            ctk.CTkLabel(self, text=presenter.MANEUVER_LABELS[key], anchor="w").grid(
                row=offset, column=0, sticky="w", padx=12, pady=3
            )
            entry = ctk.CTkEntry(self, width=80)
            entry.insert(0, values[key])
            entry.grid(row=offset, column=1, sticky="w", padx=12, pady=3)
            entry.bind("<KeyRelease>", lambda _event: self._update_total())
            self.entries[key] = entry

        last = row + 2 + len(TENDENCY_ORDER)
        self.total = ctk.CTkLabel(self, text="", anchor="w")
        self.total.grid(row=last, column=0, columnspan=2, sticky="w", padx=12)
        self.error = ctk.CTkLabel(self, text="", text_color=ERROR, anchor="w", wraplength=320, justify="left")
        self.error.grid(row=last + 1, column=0, columnspan=2, sticky="w", padx=12)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=last + 2, column=0, columnspan=2, pady=10)
        ctk.CTkButton(buttons, text="Save", width=90, command=self._save).pack(side="left", padx=6)
        ctk.CTkButton(buttons, text="Cancel", width=90, command=self.destroy).pack(side="left", padx=6)
        self._update_total()
        self.after(100, lambda: (self.lift(), self.grab_set()))

    def _update_total(self):
        is_pc = bool(self.pc.get())
        for key in TENDENCY_ORDER:
            self.entries[key].configure(state="disabled" if is_pc else "normal")
        if is_pc:
            self.total.configure(text="Players choose their maneuvers; no tendencies.")
            return
        try:
            total = sum(int(self.entries[key].get() or 0) for key in TENDENCY_ORDER)
        except ValueError:
            self.total.configure(text="Total: ?")
            return
        self.total.configure(text=f"Total: {total} / 100")

    def _save(self):
        values = {key: entry.get() for key, entry in self.entries.items()}
        values["shield"] = bool(self.shield.get())
        values["pc"] = bool(self.pc.get())
        try:
            npc = presenter.npc_from_form(values, self.existing)
        except ValueError as error:
            self.error.configure(text=str(error))
            return
        self._on_save(npc)
        self.destroy()


class NpcPicker(ctk.CTkScrollableFrame):
    """Scrollable single-select list of NPCs."""

    def __init__(self, master, on_select, **kwargs):
        super().__init__(master, **kwargs)
        self._on_select = on_select
        self._buttons = {}
        self.selected_id = None

    def set_npcs(self, npcs):
        for child in self.winfo_children():
            child.destroy()
        self._buttons = {}
        for npc in npcs:
            button = ctk.CTkButton(
                self, text=presenter.display_name(npc), anchor="w", fg_color="transparent", text_color=("gray10", "gray90"),
                command=lambda n=npc: self.select(n),
            )
            button.pack(fill="x", pady=1)
            self._buttons[npc.id] = (button, npc)
        if self.selected_id not in self._buttons:
            self.selected_id = None

    def select(self, npc):
        self.selected_id = npc.id
        for npc_id, (button, _npc) in self._buttons.items():
            button.configure(fg_color=("gray75", "gray30") if npc_id == npc.id else "transparent")
        self._on_select(npc)

    @property
    def selected(self):
        entry = self._buttons.get(self.selected_id)
        return entry[1] if entry else None


class RosterView(ctk.CTkFrame):
    """NPC list with create/edit/delete, and the selected NPC's tendency table for manual rolling."""

    def __init__(self, master, store):
        super().__init__(master, fg_color="transparent")
        self.store = store
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        left.rowconfigure(0, weight=1)
        self.picker = NpcPicker(left, self._on_select, width=220)
        self.picker.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        for row, (text, command) in enumerate(
            (("New NPC", self._new), ("Generate random...", self._generate)), start=1
        ):
            ctk.CTkButton(left, text=text, command=command).grid(row=row, column=0, sticky="ew", padx=6, pady=2)

        right = ctk.CTkFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        self.table = TendencyTable(right)
        self.table.grid(row=0, column=0, sticky="ew")
        actions = ctk.CTkFrame(right, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="w", pady=8)
        self.edit_button = ctk.CTkButton(actions, text="Edit", width=90, command=self._edit)
        self.edit_button.pack(side="left", padx=(0, 6))
        self.delete_button = ctk.CTkButton(
            actions, text="Delete", width=90, fg_color="firebrick", hover_color="#8b1a1a", command=self._delete
        )
        self.delete_button.pack(side="left")
        self.refresh()

    def refresh(self):
        self.picker.set_npcs(self.store.npcs())
        selected = self.picker.selected
        self.table.set_npc(selected)
        state = "normal" if selected else "disabled"
        self.edit_button.configure(state=state)
        self.delete_button.configure(state=state)

    def _on_select(self, npc):
        self.table.set_npc(npc)
        self.edit_button.configure(state="normal")
        self.delete_button.configure(state="normal")

    def _reselect(self, npc_id):
        self.refresh()
        for item_id, (_button, npc) in self.picker._buttons.items():
            if item_id == npc_id:
                self.picker.select(npc)

    def _new(self):
        def save(npc):
            self.store.add_npcs([npc])
            self._reselect(npc.id)

        NpcForm(self, None, save)

    def _generate(self):
        dialog = ctk.CTkInputDialog(text="How many random NPCs?", title="Generate NPCs")
        text = dialog.get_input()
        if text is None:
            return
        try:
            count = int(text)
            if not 1 <= count <= 200:
                raise ValueError
        except ValueError:
            _message(self, "Generate NPCs", "Enter a whole number from 1 to 200.")
            return
        self.store.add_npcs([Npc(None, None, None) for _ in range(count)])
        self.refresh()

    def _edit(self):
        existing = self.picker.selected
        if existing is None:
            return

        def save(npc):
            self.store.update_npc(npc)
            self._reselect(npc.id)

        NpcForm(self, existing, save)

    def _delete(self):
        npc = self.picker.selected
        if npc is None:
            return

        def delete():
            self.store.delete_npc(npc.id)
            self.picker.selected_id = None
            self.refresh()

        _confirm(self, f"Delete {npc.name}? Saved tournaments keep their own copy.", delete)


class MatchView(ctk.CTkFrame):
    """A single match between two roster NPCs, played roll by roll."""

    def __init__(self, master, store):
        super().__init__(master, fg_color="transparent")
        self.store = store
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.setup = ctk.CTkFrame(self)
        self.setup.grid(row=0, column=0, sticky="nsew")
        self.setup.columnconfigure(1, weight=1)
        ctk.CTkLabel(self.setup, text="Rider A").grid(row=0, column=0, padx=12, pady=(16, 4), sticky="w")
        self.menu_a = ctk.CTkOptionMenu(self.setup, values=[""], width=260)
        self.menu_a.grid(row=0, column=1, padx=12, pady=(16, 4), sticky="w")
        ctk.CTkLabel(self.setup, text="Rider B").grid(row=1, column=0, padx=12, pady=4, sticky="w")
        self.menu_b = ctk.CTkOptionMenu(self.setup, values=[""], width=260)
        self.menu_b.grid(row=1, column=1, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.setup, text="Lances to win").grid(row=2, column=0, padx=12, pady=4, sticky="w")
        self.limit = ctk.CTkEntry(self.setup, width=60)
        self.limit.insert(0, str(joust.LANCE_LIMIT))
        self.limit.grid(row=2, column=1, padx=12, pady=4, sticky="w")
        self.error = ctk.CTkLabel(self.setup, text="", text_color=ERROR, anchor="w")
        self.error.grid(row=3, column=0, columnspan=2, padx=12, sticky="w")
        ctk.CTkButton(self.setup, text="Start match", command=self._start).grid(
            row=4, column=0, columnspan=2, padx=12, pady=12, sticky="w"
        )

        self.player = MatchPlayer(self, on_finished=self._back, finish_text="New match", on_cancel=self._back)
        self._labels = {}
        self.refresh()

    def refresh(self):
        if self.player.winfo_ismapped():
            return
        self._labels = presenter.npc_labels(self.store.npcs())
        names = list(self._labels) or [""]
        for menu, default in ((self.menu_a, names[0]), (self.menu_b, names[1] if len(names) > 1 else names[0])):
            keep = menu.get() if menu.get() in names else default
            menu.configure(values=names)
            menu.set(keep)

    def _start(self):
        a, b = self._labels.get(self.menu_a.get()), self._labels.get(self.menu_b.get())
        if a is None or b is None or a is b:
            self.error.configure(text="Pick two different NPCs from the roster.")
            return
        try:
            limit = int(self.limit.get())
            if limit < 1:
                raise ValueError
        except ValueError:
            self.error.configure(text="Lances to win must be a whole number of at least 1.")
            return
        self.error.configure(text="")
        self.setup.grid_remove()
        self.player.grid(row=0, column=0, sticky="nsew")
        self.player.load(joust.MatchSession(a, b, limit))

    def _back(self):
        self.player.grid_remove()
        self.setup.grid()
        self.refresh()


class TournamentView(ctk.CTkFrame):
    def __init__(self, master, store):
        super().__init__(master, fg_color="transparent")
        self.store = store
        self.tournament = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._entrant_boxes = {}
        self._busy = False
        self._stale = set()
        self._build_setup()
        self._build_active()
        self.player = MatchPlayer(
            self, on_finished=self._finish_stepped, finish_text="Back to bracket",
            on_roll=self._save, on_cancel=self._abandon_stepped,
        )
        self.refresh()

    # ---- setup screen ----

    def _build_setup(self):
        self.setup = ctk.CTkFrame(self, fg_color="transparent")
        self.setup.grid(row=0, column=0, sticky="nsew")
        self.setup.columnconfigure((0, 1), weight=1, uniform="setup")
        self.setup.rowconfigure(0, weight=1)

        new = ctk.CTkFrame(self.setup)
        new.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        new.columnconfigure(0, weight=1)
        new.rowconfigure(1, weight=1)
        ctk.CTkLabel(new, text="New tournament", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 0)
        )
        self.entrants = ctk.CTkScrollableFrame(new, label_text="Entrants from roster")
        self.entrants.grid(row=1, column=0, sticky="nsew", padx=8, pady=6)
        quick = ctk.CTkFrame(new, fg_color="transparent")
        quick.grid(row=2, column=0, sticky="ew", padx=8)
        ctk.CTkButton(quick, text="Select all", width=80, command=lambda: self._set_all(True)).pack(side="left")
        ctk.CTkButton(quick, text="Clear", width=60, command=lambda: self._set_all(False)).pack(side="left", padx=6)

        options = ctk.CTkFrame(new, fg_color="transparent")
        options.grid(row=3, column=0, sticky="ew", padx=8, pady=6)
        ctk.CTkLabel(options, text="Extra random entrants").grid(row=0, column=0, sticky="w")
        self.extra = ctk.CTkEntry(options, width=60)
        self.extra.insert(0, "0")
        self.extra.grid(row=0, column=1, padx=8, pady=2, sticky="w")
        ctk.CTkLabel(options, text="Seeding").grid(row=1, column=0, sticky="w")
        self.seeding = ctk.CTkOptionMenu(options, values=list(SEEDING_METHODS), width=120)
        self.seeding.grid(row=1, column=1, padx=8, pady=2, sticky="w")
        ctk.CTkLabel(options, text="Lances to win").grid(row=2, column=0, sticky="w")
        self.limit = ctk.CTkEntry(options, width=60)
        self.limit.insert(0, str(joust.LANCE_LIMIT))
        self.limit.grid(row=2, column=1, padx=8, pady=2, sticky="w")
        ctk.CTkLabel(options, text="Event").grid(row=3, column=0, sticky="w")
        self.event = ctk.CTkEntry(options, width=180)
        self.event.grid(row=3, column=1, padx=8, pady=2, sticky="w")
        ctk.CTkLabel(options, text="Host").grid(row=4, column=0, sticky="w")
        self.host = ctk.CTkEntry(options, width=180)
        self.host.grid(row=4, column=1, padx=8, pady=2, sticky="w")
        self.third = ctk.CTkCheckBox(options, text="Third-place match")
        self.third.select()
        self.third.grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
        self.setup_error = ctk.CTkLabel(new, text="", text_color=ERROR, anchor="w", wraplength=360, justify="left")
        self.setup_error.grid(row=4, column=0, sticky="ew", padx=10)
        ctk.CTkButton(new, text="Start tournament", command=self._start).grid(
            row=5, column=0, sticky="w", padx=10, pady=(4, 10)
        )

        saved = ctk.CTkFrame(self.setup)
        saved.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        saved.columnconfigure(0, weight=1)
        saved.rowconfigure(1, weight=1)
        ctk.CTkLabel(saved, text="Saved tournaments", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 0)
        )
        self.saved_list = ctk.CTkScrollableFrame(saved)
        self.saved_list.grid(row=1, column=0, sticky="nsew", padx=8, pady=6)

    def refresh(self):
        if self.tournament is not None:
            return
        checked = {npc_id for npc_id, (box, _npc) in self._entrant_boxes.items() if box.get()}
        for child in self.entrants.winfo_children():
            child.destroy()
        self._entrant_boxes = {}
        labels = presenter.npc_labels(self.store.npcs())
        for label, npc in labels.items():
            box = ctk.CTkCheckBox(self.entrants, text=label)
            if npc.id in checked:
                box.select()
            box.pack(anchor="w", pady=2)
            self._entrant_boxes[npc.id] = (box, npc)
        self._refresh_saved()

    def _refresh_saved(self):
        for child in self.saved_list.winfo_children():
            child.destroy()
        records = self.store.tournament_records()
        if not records:
            ctk.CTkLabel(self.saved_list, text="Nothing saved yet.").pack(anchor="w")
        for index, record in reversed(list(enumerate(records, start=1))):
            row = ctk.CTkFrame(self.saved_list, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=presenter.record_label(index, record), anchor="w").pack(side="left")
            ctk.CTkButton(
                row, text="Delete", width=60, fg_color="firebrick", hover_color="#8b1a1a",
                command=lambda r=record: self._delete_record(r),
            ).pack(side="right", padx=(4, 0))
            ctk.CTkButton(
                row, text="Export", width=60, command=lambda r=record: export_results(self, r)
            ).pack(side="right", padx=(4, 0))
            if Tournament.is_resumable(record):
                text = "Open" if record["status"] == "complete" else "Resume"
                ctk.CTkButton(row, text=text, width=60, command=lambda r=record: self._open(r)).pack(side="right")
            else:
                ctk.CTkButton(
                    row, text="View", width=60,
                    command=lambda r=record, i=index: show_text(self, f"Tournament {i}", presenter.record_summary(r)),
                ).pack(side="right")

    def _set_all(self, value):
        for box, _npc in self._entrant_boxes.values():
            box.select() if value else box.deselect()

    def _start(self):
        try:
            extra = int(self.extra.get() or 0)
            limit = int(self.limit.get())
            if extra < 0 or extra > 200 or limit < 1:
                raise ValueError
        except ValueError:
            self.setup_error.configure(text="Extra entrants (0-200) and lances to win (1+) must be whole numbers.")
            return
        entrants = [npc for box, npc in self._entrant_boxes.values() if box.get()]
        entrants += [Npc(None, None, None) for _ in range(extra)]
        try:
            tournament = Tournament(
                entrants, self.seeding.get(), bool(self.third.get()), limit,
                self.event.get().strip(), self.host.get().strip(),
            )
        except ValueError as error:
            self.setup_error.configure(text=str(error))
            return
        self.setup_error.configure(text="")
        self.store.save_tournament(tournament)  # before _show: its worker thread must not race to_dict
        self._show(tournament)

    def _open(self, record):
        try:
            self._show(Tournament.from_dict(record))
        except (ValueError, KeyError) as error:
            _message(self, "Open tournament", f"Could not open this tournament: {error}")

    def _delete_record(self, record):
        def delete():
            self.store.delete_tournament(record["id"]) if "id" in record else None
            self._refresh_saved()

        if "id" not in record:
            _message(self, "Delete", "This legacy record has no id and can't be deleted from the app.")
            return
        _confirm(self, "Delete this saved tournament?", delete)

    # ---- active tournament ----

    def _build_active(self):
        self.active = ctk.CTkFrame(self, fg_color="transparent")
        self.active.columnconfigure(0, weight=1)
        self.active.rowconfigure(1, weight=1)
        header = ctk.CTkFrame(self.active, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew")
        self.status = ctk.CTkLabel(header, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.status.pack(side="left")
        ctk.CTkButton(header, text="Close", width=70, command=self._close).pack(side="right")
        ctk.CTkButton(header, text="Export", width=70, command=self._export).pack(side="right", padx=6)
        self.round_button = ctk.CTkButton(header, text="Auto-play rest of round", command=self._auto_round)
        self.round_button.pack(side="right", padx=6)
        self.sim_button = ctk.CTkButton(header, text="Sim whole tournament", command=self._auto_all)
        self.sim_button.pack(side="right")
        self.view_tabs = ctk.CTkTabview(self.active, command=self._render_tab)
        self.view_tabs.grid(row=1, column=0, sticky="nsew", pady=6)
        bracket_tab = self.view_tabs.add("List")
        bracket_tab.columnconfigure(0, weight=1)
        bracket_tab.rowconfigure(0, weight=1)
        self.bracket = ctk.CTkScrollableFrame(bracket_tab)
        self.bracket.grid(row=0, column=0, sticky="nsew")
        diagram_tab = self.view_tabs.add("Bracket")
        diagram_tab.columnconfigure(0, weight=1)
        diagram_tab.rowconfigure(0, weight=1)
        self.diagram = BracketCanvas(diagram_tab, self._on_bracket_click)
        self.diagram.grid(row=0, column=0, sticky="nsew")
        results_tab = self.view_tabs.add("Results")
        results_tab.columnconfigure(0, weight=1)
        results_tab.rowconfigure(0, weight=1)
        self.results = ctk.CTkTextbox(results_tab, font=ctk.CTkFont(size=14), wrap="word")
        self.results.grid(row=0, column=0, sticky="nsew")

    def _show(self, tournament):
        self.tournament = tournament
        self.setup.grid_remove()
        self.active.grid(row=0, column=0, sticky="nsew")
        self.view_tabs.set("Results" if tournament.is_complete else "List")
        if tournament.session is not None:
            self._show_player()
        else:
            self._run_task(lambda: None)

    def _close(self):
        if self._busy:
            return
        self.tournament = None
        self.active.grid_remove()
        self.setup.grid()
        self.refresh()

    def _save(self):
        self.store.save_tournament(self.tournament)

    def _export(self):
        if not self._busy:
            export_results(self, self.tournament.to_dict())

    def _edit(self, match):
        if not self._busy:
            MatchEditDialog(self, self.tournament, match, lambda: self._run_task(lambda: None))

    def _run_task(self, work, open_pc_match=False):
        """Run `work` and the odds pricing off the UI thread, then save and re-render.

        With `open_pc_match`, the first pending PC match is then opened for roll-by-roll play.
        """
        if self._busy:
            return
        self._busy = True
        self.status.configure(text="Working...")
        self.round_button.configure(state="disabled")
        self.sim_button.configure(state="disabled")
        done = queue.Queue()

        def worker():
            try:
                work()
                self.tournament.ensure_pending_odds()
                done.put(None)
            except Exception as error:
                done.put(error)

        threading.Thread(target=worker, daemon=True).start()
        self._poll(done, open_pc_match)

    def _poll(self, done, open_pc_match=False):
        try:
            error = done.get_nowait()
        except queue.Empty:
            self.after(50, lambda: self._poll(done, open_pc_match))
            return
        self._busy = False
        self._save()
        self._render()
        if error is not None:
            _message(self, "Tournament", f"Something went wrong: {error}")
        elif open_pc_match and self.tournament.session is None:
            match = self.tournament.next_manual_match()
            if match is not None:
                self._step(match)

    def _render(self):
        t = self.tournament
        pending = t.pending_matches()
        self.status.configure(text="Complete" if t.is_complete else f"{len(pending)} match(es) ready to play")
        state = "disabled" if t.is_complete else "normal"
        self.round_button.configure(state=state)
        self.sim_button.configure(state=state)
        self._stale = {"List", "Bracket", "Results"}
        self._render_tab()

    def _render_tab(self):
        # Only the visible tab is rebuilt; the others wait until selected.
        if self.tournament is None or self._busy:
            return
        tab = self.view_tabs.get()
        if tab not in self._stale:
            return
        self._stale.discard(tab)
        {"List": self._render_list, "Bracket": self._render_bracket, "Results": self._render_results}[tab]()

    def _render_list(self):
        t = self.tournament
        for child in self.bracket.winfo_children():
            child.destroy()
        pending = t.pending_matches()
        for title, matches in presenter.bracket_sections(t):
            ctk.CTkLabel(self.bracket, text=title, font=ctk.CTkFont(weight="bold"), anchor="w").pack(
                fill="x", pady=(8, 2)
            )
            for match in matches:
                row = ctk.CTkFrame(self.bracket, fg_color="transparent")
                row.pack(fill="x")
                self._match_labels(row, match)
                if any(match is m for m in pending) and not match.is_bye:
                    ctk.CTkButton(
                        row, text="Play (PC)" if match.has_pc else "Auto", width=70 if match.has_pc else 60,
                        command=lambda m=match: self._auto(m),
                    ).pack(side="right", padx=2)
                    ctk.CTkButton(row, text="Roll by roll", width=90, command=lambda m=match: self._step(m)).pack(
                        side="right", padx=2
                    )
                elif match.result is not None:
                    ctk.CTkButton(
                        row, text="Log", width=50,
                        command=lambda m=match: show_text(self, "Match log", "\n".join(m.result.log)),
                    ).pack(side="right", padx=2)
                if not match.is_bye:
                    ctk.CTkButton(
                        row, text="Edit", width=50, command=lambda m=match: self._edit(m)
                    ).pack(side="right", padx=2)

    def _render_bracket(self):
        self.diagram.draw(self.tournament)

    def _render_results(self):
        t = self.tournament
        self.results.configure(state="normal")
        self.results.delete("1.0", "end")
        self.results.insert("1.0", presenter.results_text(t) or "Results appear once the final is played.")
        self.results.configure(state="disabled")

    def _match_labels(self, row, match):
        if match.is_bye:
            ctk.CTkLabel(row, text=presenter.match_line(match), anchor="w").pack(side="left")
            return
        parts = presenter.match_row(match)
        bold = ctk.CTkFont(weight="bold")

        def label(text, won=False):
            if text:
                ctk.CTkLabel(row, text=text, font=bold if won else None).pack(side="left", padx=(0, 4))

        label(parts.a, parts.winner == "a")
        label(f"[{parts.odds_a}]" if parts.odds_a else "", parts.winner == "a")
        label("vs")
        label(parts.b, parts.winner == "b")
        label(f"[{parts.odds_b}]" if parts.odds_b else "", parts.winner == "b")
        if parts.detail:
            label(parts.detail)

    def _on_bracket_click(self, cell):
        match = cell.match
        if cell.playable:
            self._play_dialog(match)
        elif match is not None and match.result is not None:
            show_text(self, "Match log", "\n".join(match.result.log))

    def _play_dialog(self, match):
        window = ctk.CTkToplevel(self)
        window.title("Play match")
        window.geometry("340x150")
        ctk.CTkLabel(window, text=f"{match.a.name}\nvs\n{match.b.name}", justify="center").pack(expand=True, pady=(12, 0))
        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(pady=12)

        def run(action):
            window.destroy()
            action(match)

        if not match.has_pc:
            ctk.CTkButton(buttons, text="Auto", width=100, command=lambda: run(self._auto)).pack(side="left", padx=6)
        ctk.CTkButton(buttons, text="Roll by roll", width=100, command=lambda: run(self._step)).pack(side="left", padx=6)
        window.after(100, lambda: (window.lift(), window.grab_set()))

    def _auto(self, match):
        if match.has_pc:
            self._step(match)  # NPC dice auto-roll up to the first PC die
            return
        self._run_task(lambda: self.tournament.play_match(match))

    def _auto_round(self):
        self._run_task(self.tournament.play_round, open_pc_match=True)

    def _auto_all(self):
        self._run_task(self.tournament.run, open_pc_match=True)

    def _step(self, match):
        if self._busy:
            return
        self.tournament.start_session(match)
        self._save()
        self._show_player()

    def _show_player(self):
        self.active.grid_remove()
        self.player.grid(row=0, column=0, sticky="nsew")
        self.player.load(self.tournament.session)

    def _leave_player(self):
        self.player.grid_remove()
        self.active.grid()
        self._run_task(lambda: None)

    def _finish_stepped(self):
        self.tournament.finish_session()
        self._save()
        self._leave_player()

    def _abandon_stepped(self):
        self.tournament.cancel_session()
        self._save()
        self._leave_player()
