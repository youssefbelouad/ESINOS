# esinos — Noyau de système d'exploitation simulé

Projet semestriel **Systèmes d'Exploitation** (UIR/ESIN) — Projet 4 (*Advanced*).
Simulation en **espace utilisateur** (Python 3, bibliothèque standard uniquement) d'un mini-noyau :

| Module | Contenu |
|---|---|
| `code/scheduler.py` | Ordonnanceur CPU : **FCFS, SJF, SRTF, Round Robin, Priorité (non préemptif / préemptif)**, diagramme de **Gantt** ASCII, temps d'attente / séjour / réponse moyens, utilisation CPU, changements de contexte |
| `code/memory.py` | **Pagination**, traduction logique → physique, remplacement **FIFO / LRU / Optimal** (pas à pas), anomalie de Belady, **TLB**, défauts de page, **EAT** |
| `code/fs.py` | **Bonus** : mini système de fichiers à **inodes** dans un fichier-disque (`esinos.disk`) : répertoires, blocs directs + indirect, bitmaps |
| `code/esinos.py` | Menu intégré + mode démonstration automatique |

## Prérequis
- Python ≥ 3.8 (aucune dépendance externe).

## Exécution

```bash
cd code
python3 esinos.py                 # menu interactif
python3 esinos.py --demo          # démo complète non interactive (sched + mem + fs)
python3 esinos.py --demo sched    # uniquement l'ordonnanceur
python3 esinos.py --demo mem      # uniquement la mémoire
python3 esinos.py --demo fs       # uniquement le système de fichiers
python3 esinos.py --disk mon.disk # choisir le fichier-disque
python3 esinos.py --help
```

Un exemple de sortie complète est fourni dans `sample_output.txt`.
Les tests automatiques se lancent avec `python3 tests.py` (depuis `code/`).

## Utilisation du menu

1. **Ordonnanceur** : choisir un jeu de processus (exemple classique, saisie manuelle, aléatoire), puis un algorithme ou « Comparer tous ». Le quantum du RR est modifiable. *Convention : priorité plus petite = plus prioritaire.*
2. **Mémoire** :
   - 1/2/3 : déroulé **pas à pas** FIFO / LRU / Optimal (t, page, état des cadres, victime et raison) + tableau récapitulatif ;
   - 4 : comparaison ; 5 : anomalie de Belady ; 6 : calcul `page = addr // taille`, `offset = addr % taille` ;
   - 7 : pagination à la demande avec **TLB** (HIT/MISS, défaut de page, victime) + **EAT** ;
   - 9 : changer la chaîne de références et le nombre de cadres.
3. **Système de fichiers** : mini-shell `format`, `ls`, `mkdir`, `write`, `append`, `gen`, `cat`, `rm`, `rmdir`, `stat`, `inodes`, `blocks`, `df`.

### Exemple de session FS
```
esinos-fs> format
esinos-fs> mkdir /docs
esinos-fs> write /docs/note.txt Bonjour
esinos-fs> gen /big.bin 6000     # > 8 blocs => utilise le bloc d'indirection
esinos-fs> stat /big.bin
esinos-fs> inodes
esinos-fs> blocks
```

## Architecture du système de fichiers

```
bloc 0    superbloc (magic, géométrie)
bloc 1    bitmap des inodes (32)
bloc 2    bitmap des blocs (256)
blocs 3-6 table des inodes (32 x 64 octets)
blocs 7+  données (512 octets / bloc, 128 Ko au total)
```
Inode : `type, taille, 8 pointeurs directs, 1 pointeur indirect simple, mtime` → fichier max 69 632 octets.
Répertoire = fichier spécial contenant des entrées de 32 octets (nom 28 o + n° d'inode 4 o). Inode 0 = racine.

## Formules utilisées

- Séjour = fin − arrivée ; Attente = séjour − burst ; Réponse = 1er CPU − arrivée.
- Logique → physique : `p = adr // T`, `d = adr % T`, `phys = cadre(p) × T + d`.
- `EAT = h·(t+m) + (1−h)·(t+2m)` (h = taux de succès TLB, t = temps TLB, m = temps mémoire).
- Avec défauts de page : `EAT' = (1−p)·EAT + p·T_service`.

## Livrables
- `code/` — sources commentés · `report.pdf` — rapport · `README.md` · `demo.mp4` — vidéo de démonstration (voir `DEMO_SCRIPT.md`).
