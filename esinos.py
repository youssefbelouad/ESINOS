#!/usr/bin/env python3
"""
esinos - Noyau de système d'exploitation simulé (espace utilisateur)
Systèmes d'Exploitation - UIR/ESIN - Projet 4

Modules :
    scheduler.py : ordonnanceur (FCFS, SJF, SRTF, RR, Priority) + Gantt
    memory.py    : pagination, FIFO/LRU/OPT, TLB, EAT
    fs.py        : mini système de fichiers à inodes (bonus)

Usage :
    python3 esinos.py                 menu interactif
    python3 esinos.py --demo [all|sched|mem|fs]   démonstration automatique
    python3 esinos.py --help
"""
import argparse
import sys

import scheduler as sch
import memory as mem
import fs as fsmod

BANNER = r"""
  ______  _____ _____ _   _  ____   _____
 |  ____|/ ____|_   _| \ | |/ __ \ / ____|
 | |__  | (___   | | |  \| | |  | | (___
 |  __|  \___ \  | | | . ` | |  | |\___ \
 | |____ ____) |_| |_| |\  | |__| |____) |
 |______|_____/|_____|_| \_|\____/|_____/
   Noyau simulé - Systèmes d'Exploitation UIR/ESIN
"""

REF_DEFAULT = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]


# ------------------------------------------------------------------ saisies
def ask(prompt, default=None, cast=str):
    """Lit une valeur ; Entrée = défaut ; redemande si invalide."""
    while True:
        raw = input(f"{prompt}" + (f" [{default}]" if default is not None else "") + " : ").strip()
        if not raw and default is not None:
            return default
        try:
            return cast(raw)
        except ValueError:
            print("  Valeur invalide, réessayez.")


def ask_int_list(prompt, default):
    while True:
        raw = input(f"{prompt} [Entrée = défaut] : ").strip()
        if not raw:
            return list(default)
        try:
            return [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print("  Entiers séparés par des espaces uniquement.")


def choose(title, options):
    print(f"\n{title}")
    for k, label in options:
        print(f"  {k}) {label}")
    valid = {k for k, _ in options}
    while True:
        c = input("Choix : ").strip().lower()
        if c in valid:
            return c
        print("  Choix invalide.")


# --------------------------------------------------------------- ordonnanceur
def read_processes():
    c = choose("Jeu de processus :", [("1", "Exemple classique (4 processus)"),
                                      ("2", "Saisie manuelle"),
                                      ("3", "Aléatoire")])
    if c == "1":
        procs = sch.sample_processes()
    elif c == "3":
        procs = sch.random_processes(ask("Nombre de processus", 5, int))
    else:
        n = ask("Nombre de processus", 3, int)
        procs = []
        for i in range(1, n + 1):
            print(f" Processus P{i}")
            a = ask("   arrivée (>=0)", 0, int)
            b = ask("   burst   (>=1)", 1, int)
            p = ask("   priorité (petit = prioritaire)", 1, int)
            if a < 0 or b < 1:
                print("   arrivée >= 0 et burst >= 1 requis, valeurs corrigées.")
                a, b = max(a, 0), max(b, 1)
            procs.append(sch.Process(i, a, b, p))
    print("\nProcessus :")
    print("  PID  arrivée  burst  priorité")
    for p in procs:
        print(f"  {p.label:<4} {p.arrival:>6}  {p.burst:>5}  {p.priority:>7}")
    return procs


def menu_scheduler():
    procs = read_processes()
    quantum = 2
    while True:
        opts = [(str(i + 1), f"{k} - {v[0]}") for i, (k, v) in enumerate(sch.ALGOS.items())]
        opts += [("c", "Comparer tous les algorithmes"), ("n", "Changer de jeu de processus"),
                 ("q", "Quantum RR (actuel : %d)" % quantum), ("r", "Retour")]
        c = choose("=== ORDONNANCEUR ===", opts)
        if c == "r":
            return
        if c == "q":
            quantum = max(1, ask("Nouveau quantum", quantum, int))
        elif c == "n":
            procs = read_processes()
        elif c == "c":
            sch.compare_all(procs, quantum)
        else:
            sch.run_and_print(procs, list(sch.ALGOS)[int(c) - 1], quantum)


# -------------------------------------------------------------------- mémoire
def menu_memory():
    ref, nframes = list(REF_DEFAULT), 3
    while True:
        c = choose("=== GESTIONNAIRE MÉMOIRE ===", [
            ("1", "Remplacement de pages pas à pas : FIFO"),
            ("2", "Remplacement de pages pas à pas : LRU"),
            ("3", "Remplacement de pages pas à pas : Optimal"),
            ("4", "Comparer FIFO / LRU / OPT"),
            ("5", "Anomalie de Belady"),
            ("6", "Traduction logique -> physique (exemple détaillé)"),
            ("7", "Pagination à la demande avec TLB (trace + EAT)"),
            ("8", "Tableau EAT selon le taux de succès TLB"),
            ("9", "Changer chaîne de références / nombre de cadres"),
            ("r", "Retour")])
        if c == "r":
            return
        if c in "123":
            algo = mem.POLICIES[int(c) - 1]
            steps, _ = mem.replace_sim(ref, nframes, algo)
            mem.print_steps(steps, algo, nframes)
        elif c == "4":
            mem.compare_policies(ref, nframes)
        elif c == "5":
            mem.belady_demo()
        elif c == "6":
            mem.translate_demo(ask("Adresse logique", 1234, int), ask("Taille de page", 256, int))
        elif c == "7":
            paging_demo(interactive=True)
        elif c == "8":
            mem.eat_table(ask("Temps TLB (ns)", 10, int), ask("Temps mémoire (ns)", 100, int))
        elif c == "9":
            ref = ask_int_list("Chaîne de pages (ex: 1 2 3 4 1 2)", REF_DEFAULT)
            nframes = max(1, ask("Nombre de cadres", nframes, int))


def paging_demo(interactive=False):
    if interactive:
        ps_ = ask("Taille de page (octets)", 256, int)
        nf = max(1, ask("Nombre de cadres", 3, int))
        tl = max(0, ask("Taille TLB", 2, int))
        pol = ask("Politique FIFO/LRU/OPT", "LRU", lambda s: s.upper())
        if pol not in mem.POLICIES:
            print("  Politique inconnue -> LRU")
            pol = "LRU"
        addrs = ask_int_list("Adresses logiques (ex: 0 300 20 700)",
                             [0, 10, 300, 5, 600, 20, 310, 700, 0, 5, 300])
    else:
        ps_, nf, tl, pol = 256, 3, 2, "LRU"
        addrs = [0, 10, 300, 5, 600, 20, 310, 700, 0, 5, 300, 610]
    print(f"\n=== Pagination à la demande : page={ps_}o, cadres={nf}, "
          f"TLB={tl} entrées, remplacement={pol} ===")
    system = mem.PagingSystem(ps_, 16, nf, tl, pol)
    system.run(addrs)
    system.state()
    system.report()


# ----------------------------------------------------------------------- démos
def demo_sched():
    print("\n##### DÉMO ORDONNANCEUR #####")
    procs = sch.sample_processes()
    for a in ("FCFS", "SJF", "RR"):
        sch.run_and_print(procs, a, quantum=3)
    sch.run_and_print(procs, "SRTF")
    sch.run_and_print(procs, "PRIORITY")
    sch.compare_all(procs, 3)


def demo_mem():
    print("\n##### DÉMO MÉMOIRE #####")
    mem.translate_demo()
    steps, _ = mem.replace_sim(REF_DEFAULT, 3, "FIFO")
    mem.print_steps(steps, "FIFO", 3)
    steps, _ = mem.replace_sim(REF_DEFAULT, 3, "LRU")
    mem.print_steps(steps, "LRU", 3)
    mem.compare_policies(REF_DEFAULT, 3)
    mem.belady_demo()
    paging_demo()
    mem.eat_table()


def demo_fs(path):
    fsmod.fs_demo(fsmod.FileSystem(path))


# ------------------------------------------------------------------------ main
def main_menu(disk):
    print(BANNER)
    fs = fsmod.FileSystem(disk)
    try:
        fs.mount()
    except fsmod.FSError:
        fs.format()
        print(f"(Nouveau disque créé : {disk})")
    while True:
        c = choose("=== MENU PRINCIPAL ESINOS ===", [
            ("1", "Ordonnanceur de processus"),
            ("2", "Gestionnaire mémoire"),
            ("3", "Système de fichiers (bonus)"),
            ("4", "Démonstration complète automatique"),
            ("q", "Quitter")])
        if c == "q":
            print("Au revoir.")
            return 0
        if c == "1":
            menu_scheduler()
        elif c == "2":
            menu_memory()
        elif c == "3":
            fsmod.fs_shell(fs)
        elif c == "4":
            demo_sched(); demo_mem(); demo_fs(disk + ".demo")
            fs.mount()


def main():
    ap = argparse.ArgumentParser(
        prog="esinos", description="Noyau de SE simulé : ordonnanceur, mémoire, système de fichiers.")
    ap.add_argument("--demo", nargs="?", const="all", choices=["all", "sched", "mem", "fs"],
                    help="exécute une démonstration non interactive")
    ap.add_argument("--disk", default="esinos.disk", help="fichier-disque (défaut : esinos.disk)")
    args = ap.parse_args()
    try:
        if args.demo:
            if args.demo in ("all", "sched"): demo_sched()
            if args.demo in ("all", "mem"): demo_mem()
            if args.demo in ("all", "fs"): demo_fs(args.disk + ".demo")
            return 0
        return main_menu(args.disk)
    except (KeyboardInterrupt, EOFError):
        print("\nInterruption - sortie propre.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
