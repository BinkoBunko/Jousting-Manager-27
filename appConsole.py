#testing ground for development

import db
from joust import run_match
from npc import Npc


# npcs = []
# for i in range(1000):
#     npc = Npc(None, None, None)
#     npcs.append(npc)

# db.add_npcs(npcs)
# print("\n".join(str(npc) for npc in npcs))
#display min and max of each stat
# print(f"Min Strength: {min(npc.stats['strength'] for npc in npcs)}")
# print(f"Max Strength: {max(npc.stats['strength'] for npc in npcs)}")
# print(f"Min Animal Handling: {min(npc.stats['animalHandling'] for npc in npcs)}")
# print(f"Max Animal Handling: {max(npc.stats['animalHandling'] for npc in npcs)}")
# print(f"Min AC: {min(npc.stats['ac'] for npc in npcs)}")
# print(f"Max AC: {max(npc.stats['ac'] for npc in npcs)}")

# print(f"Min None: {min(npc.tendencies['none'] for npc in npcs)}")
# print(f"Max None: {max(npc.tendencies['none'] for npc in npcs)}")
# print(f"Min Aggressive: {min(npc.tendencies['aggressive'] for npc in npcs)}")
# print(f"Max Aggressive: {max(npc.tendencies['aggressive'] for npc in npcs)}")
# print(f"Min Defensive: {min(npc.tendencies['defensive'] for npc in npcs)}")
# print(f"Max Defensive: {max(npc.tendencies['defensive'] for npc in npcs)}")
# print(f"Min Braced: {min(npc.tendencies['braced'] for npc in npcs)}")
# print(f"Max Braced: {max(npc.tendencies['braced'] for npc in npcs)}")
# print(f"Min High in Saddle: {min(npc.tendencies['highInSaddle'] for npc in npcs)}")
# print(f"Max High in Saddle: {max(npc.tendencies['highInSaddle'] for npc in npcs)}")
# print(f"Min Eyes Fixed: {min(npc.tendencies['eyesFixed'] for npc in npcs)}")
# print(f"Max Eyes Fixed: {max(npc.tendencies['eyesFixed'] for npc in npcs)}")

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

# print("\n".join(result.log))
# print(f"\n{result.winner.name} wins by {result.reason} after {result.passes} passes.")