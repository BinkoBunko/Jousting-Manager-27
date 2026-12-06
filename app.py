import customtkinter as ctk

from ui.presenter import Store
from ui.views import MatchView, RosterView, TournamentView


class App(ctk.CTk):
    def __init__(self, store=None):
        super().__init__()
        self.title("Jousting Manager")
        self.geometry("1100x760")
        self.minsize(900, 640)
        store = store or Store()

        self.tabs = ctk.CTkTabview(self, command=self._on_tab_change)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)
        self.views = {
            "Tournament": TournamentView(self.tabs.add("Tournament"), store),
            "Match": MatchView(self.tabs.add("Match"), store),
            "NPCs": RosterView(self.tabs.add("NPCs"), store),
        }
        for view in self.views.values():
            view.pack(fill="both", expand=True)

    def _on_tab_change(self):
        # The roster may have changed on another tab.
        self.views[self.tabs.get()].refresh()


if __name__ == "__main__":
    ctk.set_appearance_mode("system")
    App().mainloop()