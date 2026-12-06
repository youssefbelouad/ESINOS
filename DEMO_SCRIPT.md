# Script de la vidéo demo.mp4 (caméra ouverte, ≈ 5-6 min)

Enregistrer l'écran + la caméra (OBS Studio, Zoom ou Teams). Chaque membre présente une partie.

1. **Intro (30 s)** — présenter le groupe, le projet esinos, l'arborescence `code/`.
2. **Ordonnanceur (2 min)** — `python3 esinos.py` → 1 → exemple classique.
   Afficher **FCFS**, **SJF**, **RR (quantum 3)** : expliquer le Gantt, l'attente moyenne (8,75 / 7,75 / 13,50).
   Puis « Comparer » : SRTF = 6,5 (optimal pour l'attente), RR = meilleur temps de réponse.
3. **Mémoire (2 min)** — menu 2 → option 1 **FIFO pas à pas** (15 défauts), option 2 **LRU** (12), option 4 comparaison (OPT = 9),
   option 5 **Belady**, option 7 **TLB + EAT** (expliquer la formule).
4. **Système de fichiers (1 min)** — menu 3 : `format`, `mkdir`, `write`, `gen /big 6000`, `stat /big` (indirection), `inodes`, `blocks`, `rm`.
5. **Code (1 min)** — montrer 2-3 fonctions : `rr()`, `replace_sim()`, `_write_data()`; expliquer ce qu'elles font.
6. **Conclusion (15 s)**.
