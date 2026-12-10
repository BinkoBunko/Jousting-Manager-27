#testing ground for development

import random

import db
from joust import run_match
from npc import Npc
from tournament import SEEDING_METHODS, Tournament

def npc_generation_example():
    npcs = []
    for i in range(1000):
        npc = Npc(None, None, None)
        npcs.append(npc)

    # db.add_npcs(npcs)
    print("\n".join(str(npc) for npc in npcs))
    # display min and max of each stat
    print(f"Min Strength: {min(npc.stats['strength'] for npc in npcs)}")
    print(f"Max Strength: {max(npc.stats['strength'] for npc in npcs)}")
    print(f"Min Animal Handling: {min(npc.stats['animalHandling'] for npc in npcs)}")
    print(f"Max Animal Handling: {max(npc.stats['animalHandling'] for npc in npcs)}")
    print(f"Min AC: {min(npc.stats['ac'] for npc in npcs)}")
    print(f"Max AC: {max(npc.stats['ac'] for npc in npcs)}")

    print(f"Min None: {min(npc.tendencies['none'] for npc in npcs)}")
    print(f"Max None: {max(npc.tendencies['none'] for npc in npcs)}")
    print(f"Min Aggressive: {min(npc.tendencies['aggressive'] for npc in npcs)}")
    print(f"Max Aggressive: {max(npc.tendencies['aggressive'] for npc in npcs)}")
    print(f"Min Defensive: {min(npc.tendencies['defensive'] for npc in npcs)}")
    print(f"Max Defensive: {max(npc.tendencies['defensive'] for npc in npcs)}")
    print(f"Min Braced: {min(npc.tendencies['braced'] for npc in npcs)}")
    print(f"Max Braced: {max(npc.tendencies['braced'] for npc in npcs)}")
    print(f"Min High in Saddle: {min(npc.tendencies['highInSaddle'] for npc in npcs)}")
    print(f"Max High in Saddle: {max(npc.tendencies['highInSaddle'] for npc in npcs)}")
    print(f"Min Eyes Fixed: {min(npc.tendencies['eyesFixed'] for npc in npcs)}")
    print(f"Max Eyes Fixed: {max(npc.tendencies['eyesFixed'] for npc in npcs)}")

def duel_stats():
    alastar = Npc("Alastar", "Elf", "Nowhere", stats={"proficiency": 4, "strength": 20, "animalHandling": 4, "ac": 16, "shield_proficient": True}, tendencies={"none": 100})
    sigismund = Npc("Sigismund", "Human", "Nowhere", stats={"proficiency": 4, "strength": 18, "animalHandling": 4, "ac": 16, "shield_proficient": True}, tendencies={"none": 100})

    results = []
    for i in range(10000):
        result = run_match(alastar, sigismund)
        # print("\n".join(result.log))
        # print(f"\n{result.winner.name} wins by {result.reason} after {result.passes} passes.\n\n")
        results.append(result)

    #count wins for each npc
    alastar_wins = sum(1 for result in results if result.winner.name == "Alastar")
    sigismund_wins = sum(1 for result in results if result.winner.name == "Sigismund")
    print(f"Alastar wins: {alastar_wins}")
    print(f"Sigismund wins: {sigismund_wins}")


def ask(prompt, default=None, choices=None):
    suffix = f" [{default}]" if default is not None else ""
    while True:
        answer = input(f"{prompt}{suffix}: ").strip() or (str(default) if default is not None else "")
        if answer and (choices is None or answer in choices):
            return answer
        print(f"Please enter one of: {', '.join(choices)}" if choices else "A value is required.")


def ask_yes_no(prompt, default=True):
    return ask(f"{prompt} (y/n)", "y" if default else "n", ["y", "n"]) == "y"


def ask_int(prompt, default, minimum):
    while True:
        answer = ask(prompt, default)
        if answer.isdigit() and int(answer) >= minimum:
            return int(answer)
        print(f"Enter a whole number of at least {minimum}.")


def print_tournament(tournament):
    for index, matches in enumerate(tournament.rounds):
        print(f"\n== {tournament.round_name(index)} ==")
        for match in matches:
            if match.is_bye:
                print(f"  {(match.a or match.b).name} advances (bye)")
            else:
                print(f"  {match.a.name} vs {match.b.name}: {match.winner.name} wins ({match.result.reason}, {match.result.passes} passes)")
    third = tournament.third_place_match
    if third:
        print(f"\n== Third place ==\n  {third.a.name} vs {third.b.name}: {third.winner.name} wins ({third.result.reason})")

    print(f"\nChampion: {tournament.champion.name}")
    print(f"Runner-up: {tournament.runner_up.name}")
    if third:
        print(f"Third: {tournament.third_place.name}")
        print(f"Fourth: {tournament.fourth_place.name}")

    injured = {n: i for n, i in tournament.injuries().items() if len(i["eyes"]) < 2 or i["scars"]}
    if injured:
        print("\nInjuries:")
        for name, info in injured.items():
            lost = {"left eye", "right eye"} - set(info["eyes"])
            effects = [f"lost {eye}" for eye in sorted(lost)] + info["scars"]
            print(f"  {name}: {', '.join(effects)}")


def run_tournament_console():
    stored = db.load_npc_objects()
    if stored and ask_yes_no(f"Use the {len(stored)} NPCs in db.json?", default=False):
        count = ask_int("How many entrants", min(len(stored), 8), 2)
        entrants = random.sample(stored, min(count, len(stored)))
    else:
        count = ask_int("How many entrants", 8, 2)
        entrants = [Npc(None, None, None) for _ in range(count)]

    seeding = ask("Seeding", "random", SEEDING_METHODS)
    third_place = ask_yes_no("Play a third-place match?")

    tournament = Tournament(entrants, seeding, third_place)
    tournament.run()
    print_tournament(tournament)

    if ask_yes_no("\nSave results to tournaments.json?", default=False):
        db.save_tournament(tournament.to_dict())
        print("Saved.")


if __name__ == "__main__":
    npc_generation_example()
    # run_tournament_console()