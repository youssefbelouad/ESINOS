"""
scheduler.py - Milestone 1 : Ordonnanceur de processus (CPU scheduling)

Algorithmes : FCFS, SJF (non préemptif), SRTF (SJF préemptif), Round Robin,
Priority (non préemptif) et Priority préemptif.
Convention priorité : plus le nombre est PETIT, plus la priorité est HAUTE.

Chaque algorithme renvoie (gantt, processus) où gantt = [(étiquette, début, fin)].
Les métriques sont dérivées à partir des temps de début / fin de chaque processus :
    turnaround (séjour) = fin - arrivée
    waiting (attente)   = séjour - burst
    response (réponse)  = premier accès CPU - arrivée
"""
from collections import deque
from dataclasses import dataclass, field
import random


@dataclass
class Process:
    pid: int
    arrival: int
    burst: int
    priority: int = 0
    remaining: int = field(default=0, init=False)
    start: int = field(default=-1, init=False)    # 1er passage sur le CPU
    finish: int = field(default=-1, init=False)   # instant de terminaison

    def __post_init__(self):
        self.remaining = self.burst

    @property
    def label(self):
        return f"P{self.pid}"

    @property
    def turnaround(self):
        return self.finish - self.arrival

    @property
    def waiting(self):
        return self.turnaround - self.burst

    @property
    def response(self):
        return self.start - self.arrival


def clone(procs):
    """Copie vierge : chaque simulation travaille sur ses propres objets."""
    return [Process(p.pid, p.arrival, p.burst, p.priority) for p in procs]


def _merge(gantt):
    """Fusionne les tranches consécutives du même processus (affichage compact)."""
    out = []
    for lab, s, e in gantt:
        if out and out[-1][0] == lab and out[-1][2] == s:
            out[-1] = (lab, out[-1][1], e)
        else:
            out.append((lab, s, e))
    return out


# --------------------------------------------------------------------------
# Algorithmes non préemptifs : on choisit un processus, il va jusqu'au bout.
# --------------------------------------------------------------------------
def _nonpreemptive(procs, key):
    ps, t, gantt = clone(procs), 0, []
    while any(p.finish < 0 for p in ps):
        ready = [p for p in ps if p.finish < 0 and p.arrival <= t]
        if not ready:                                  # CPU inactive
            nxt = min(p.arrival for p in ps if p.finish < 0)
            gantt.append(("IDLE", t, nxt))
            t = nxt
            continue
        p = min(ready, key=key)
        p.start, t = t, t + p.burst
        p.finish, p.remaining = t, 0
        gantt.append((p.label, p.start, t))
    return _merge(gantt), ps


def fcfs(procs, **_):
    return _nonpreemptive(procs, lambda p: (p.arrival, p.pid))


def sjf(procs, **_):
    return _nonpreemptive(procs, lambda p: (p.burst, p.arrival, p.pid))


def priority_np(procs, **_):
    return _nonpreemptive(procs, lambda p: (p.priority, p.arrival, p.pid))


# --------------------------------------------------------------------------
# Algorithmes préemptifs : décision à chaque unité de temps.
# --------------------------------------------------------------------------
def _preemptive(procs, key):
    ps, t, gantt = clone(procs), 0, []
    while any(p.finish < 0 for p in ps):
        ready = [p for p in ps if p.remaining > 0 and p.arrival <= t]
        if not ready:
            nxt = min(p.arrival for p in ps if p.remaining > 0)
            gantt.append(("IDLE", t, nxt))
            t = nxt
            continue
        p = min(ready, key=key)
        if p.start < 0:
            p.start = t
        gantt.append((p.label, t, t + 1))
        p.remaining -= 1
        t += 1
        if p.remaining == 0:
            p.finish = t
    return _merge(gantt), ps


def srtf(procs, **_):
    return _preemptive(procs, lambda p: (p.remaining, p.arrival, p.pid))


def priority_p(procs, **_):
    return _preemptive(procs, lambda p: (p.priority, p.arrival, p.pid))


# --------------------------------------------------------------------------
# Round Robin : file FIFO + quantum.
# Convention : un processus qui arrive pendant l'exécution d'un autre est mis
# en file AVANT le processus préempté.
# --------------------------------------------------------------------------
def rr(procs, quantum=2, **_):
    ps = sorted(clone(procs), key=lambda p: (p.arrival, p.pid))
    n, i, t, done = len(ps), 0, 0, 0
    queue, gantt = deque(), []

    def admit(upto):
        nonlocal i
        while i < n and ps[i].arrival <= upto:
            queue.append(ps[i])
            i += 1

    admit(0)
    while done < n:
        if not queue:
            nxt = ps[i].arrival
            gantt.append(("IDLE", t, nxt))
            t = nxt
            admit(t)
            continue
        p = queue.popleft()
        if p.start < 0:
            p.start = t
        run = min(quantum, p.remaining)
        gantt.append((p.label, t, t + run))
        t += run
        p.remaining -= run
        admit(t)
        if p.remaining > 0:
            queue.append(p)
        else:
            p.finish = t
            done += 1
    return _merge(gantt), ps


ALGOS = {
    "FCFS":       ("First Come First Served", fcfs),
    "SJF":        ("Shortest Job First (non préemptif)", sjf),
    "SRTF":       ("SJF préemptif (Shortest Remaining Time First)", srtf),
    "RR":         ("Round Robin", rr),
    "PRIORITY":   ("Priorité (non préemptif)", priority_np),
    "PRIORITY-P": ("Priorité préemptif", priority_p),
}


# --------------------------------------------------------------------------
# Statistiques et affichage
# --------------------------------------------------------------------------
def stats(gantt, ps):
    n = len(ps)
    total = gantt[-1][2] - gantt[0][1]
    busy = sum(e - s for lab, s, e in gantt if lab != "IDLE")
    work = [g for g in gantt if g[0] != "IDLE"]
    switches = sum(1 for a, b in zip(work, work[1:]) if a[0] != b[0])
    return {
        "avg_wait": sum(p.waiting for p in ps) / n,
        "avg_turn": sum(p.turnaround for p in ps) / n,
        "avg_resp": sum(p.response for p in ps) / n,
        "cpu_util": 100.0 * busy / total if total else 0.0,
        "switches": switches,
    }


def render_gantt(gantt, max_width=78, unit=2):
    """Diagramme de Gantt ASCII, découpé en lignes de max_width caractères."""
    lines, bar, tick, first = [], "", "", True
    last_end = None
    for lab, s, e in gantt:
        w = max(len(lab) + 2, (e - s) * unit)
        if bar and len(bar) + w + 2 > max_width:       # saut de ligne
            lines += [bar + "|", tick + str(last_end)]
            bar, tick = "", ""
        bar += "|" + lab.center(w)
        tick += str(s).ljust(w + 1)
        last_end = e
    lines += [bar + "|", tick + str(last_end)]
    return "\n".join(lines)


def render_table(ps):
    rows = ["PID  Arrivée  Burst  Prio  Début  Fin  Séjour  Attente  Réponse",
            "---  -------  -----  ----  -----  ---  ------  -------  -------"]
    for p in sorted(ps, key=lambda p: p.pid):
        rows.append(f"{p.label:<4} {p.arrival:>6}  {p.burst:>5}  {p.priority:>4}  "
                    f"{p.start:>5}  {p.finish:>3}  {p.turnaround:>6}  "
                    f"{p.waiting:>7}  {p.response:>7}")
    return "\n".join(rows)


def run_and_print(procs, algo, quantum=2):
    name, fn = ALGOS[algo]
    gantt, ps = fn(procs, quantum=quantum)
    title = name + (f" (quantum={quantum})" if algo == "RR" else "")
    print(f"\n=== {title} ===")
    print(render_gantt(gantt))
    print()
    print(render_table(ps))
    s = stats(gantt, ps)
    print(f"\nTemps d'attente moyen : {s['avg_wait']:.2f}   "
          f"Temps de séjour moyen : {s['avg_turn']:.2f}   "
          f"Temps de réponse moyen : {s['avg_resp']:.2f}")
    print(f"Utilisation CPU : {s['cpu_util']:.1f}%   "
          f"Changements de contexte : {s['switches']}")
    return s


def compare_all(procs, quantum=2):
    print("\n=== Comparaison des algorithmes ===")
    print(f"{'Algorithme':<12} {'Attente moy.':>13} {'Séjour moy.':>12} "
          f"{'Réponse moy.':>13} {'Chgt ctx':>9}")
    best = None
    for key, (_, fn) in ALGOS.items():
        g, ps = fn(procs, quantum=quantum)
        s = stats(g, ps)
        print(f"{key:<12} {s['avg_wait']:>13.2f} {s['avg_turn']:>12.2f} "
              f"{s['avg_resp']:>13.2f} {s['switches']:>9}")
        if best is None or s["avg_wait"] < best[1]:
            best = (key, s["avg_wait"])
    print(f"-> Meilleur temps d'attente moyen : {best[0]} ({best[1]:.2f})")


def sample_processes():
    """Jeu classique (Silberschatz) : SJF non préemptif=7.75, SRTF=6.5 d'attente."""
    return [Process(1, 0, 8, 3), Process(2, 1, 4, 1),
            Process(3, 2, 9, 4), Process(4, 3, 5, 2)]


def random_processes(n=5, seed=None):
    rnd = random.Random(seed)
    return [Process(i + 1, rnd.randint(0, 6), rnd.randint(1, 10), rnd.randint(1, 5))
            for i in range(n)]
