"""
memory.py - Milestone 2 : Gestionnaire mémoire

Partie A : algorithmes de remplacement de pages (FIFO / LRU / Optimal)
           sur une chaîne de références, avec simulation pas à pas.
Partie B : pagination à la demande avec traduction adresse logique -> physique,
           TLB, table des pages, défauts de page et calcul de l'EAT.
"""
from collections import OrderedDict

INF = float("inf")
POLICIES = ("FIFO", "LRU", "OPT")


# ==========================================================================
# PARTIE A - Remplacement de pages sur une chaîne de références
# ==========================================================================
def replace_sim(ref, nframes, algo):
    """
    Simule le remplacement de pages. Renvoie (étapes, nb_défauts).
    Chaque étape : dict(t, page, slots, fault, victim, why).
    `slots` = contenu des cadres (None = cadre libre).
    """
    slots = [None] * nframes
    loaded_at, last_used = {}, {}
    steps, faults = [], 0

    def next_use(page, t):
        try:
            return ref.index(page, t + 1)
        except ValueError:
            return INF                    # ne sera plus jamais utilisée

    for t, page in enumerate(ref):
        victim, fault = None, False
        if page in slots:
            why = "succès (page déjà en mémoire)"
        else:
            fault = True
            faults += 1
            if None in slots:             # il reste un cadre libre
                idx = slots.index(None)
                why = f"FAUTE -> chargée dans le cadre libre F{idx + 1}"
            else:                         # mémoire pleine : choisir une victime
                if algo == "FIFO":
                    victim = min(slots, key=lambda p: loaded_at[p])
                    why_v = f"la plus ancienne (chargée à t={loaded_at[victim]})"
                elif algo == "LRU":
                    victim = min(slots, key=lambda p: last_used[p])
                    why_v = f"la moins récemment utilisée (dernier accès t={last_used[victim]})"
                elif algo == "OPT":
                    victim = max(slots, key=lambda p: next_use(p, t))
                    nu = next_use(victim, t)
                    why_v = ("jamais réutilisée" if nu == INF
                             else f"réutilisée le plus tard (t={nu})")
                else:
                    raise ValueError(f"politique inconnue : {algo}")
                idx = slots.index(victim)
                why = f"FAUTE -> évince page {victim} ({why_v}) du cadre F{idx + 1}"
            slots[idx] = page
            loaded_at[page] = t
        last_used[page] = t
        steps.append(dict(t=t, page=page, slots=list(slots),
                          fault=fault, victim=victim, why=why))
    return steps, faults


def print_steps(steps, algo, nframes, verbose=True):
    """Affiche le déroulé pas à pas puis le tableau récapitulatif."""
    print(f"\n=== {algo} avec {nframes} cadres ===")
    if verbose:
        for s in steps:
            mem = " ".join("-" if x is None else str(x) for x in s["slots"])
            print(f" t={s['t']:<3} réf={s['page']:<3} [{mem}]  {s['why']}")
    CH = 18                               # colonnes par bloc d'affichage
    for a in range(0, len(steps), CH):
        blk = steps[a:a + CH]
        print("\nRéf    " + "".join(f"{s['page']:>3}" for s in blk))
        for f in range(nframes):
            print(f"F{f + 1}     " + "".join(
                f"{'' if s['slots'][f] is None else s['slots'][f]:>3}" for s in blk))
        print("Faute  " + "".join(f"{'F' if s['fault'] else '.':>3}" for s in blk))
    faults = sum(s["fault"] for s in steps)
    n = len(steps)
    print(f"\nDéfauts de page : {faults}/{n}   taux de défaut = {faults / n:.1%}"
          f"   taux de succès = {1 - faults / n:.1%}")


def compare_policies(ref, nframes):
    print(f"\n=== Comparaison FIFO / LRU / OPT - {nframes} cadres ===")
    print("Chaîne :", " ".join(map(str, ref)))
    res = {}
    for algo in POLICIES:
        _, f = replace_sim(ref, nframes, algo)
        res[algo] = f
        print(f"  {algo:<5} -> {f:>3} défauts  ({f / len(ref):.1%})")
    return res


def belady_demo():
    """Anomalie de Belady : FIFO fait PLUS de défauts avec PLUS de cadres."""
    ref = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
    print("\n=== Anomalie de Belady (FIFO) ===")
    print("Chaîne :", " ".join(map(str, ref)))
    for n in range(1, 8):
        _, ff = replace_sim(ref, n, "FIFO")
        _, fl = replace_sim(ref, n, "LRU")
        print(f"  {n} cadres : FIFO={ff:>2} défauts   LRU={fl:>2} défauts")
    print("-> FIFO : 9 défauts à 3 cadres mais 10 à 4 cadres (anomalie). "
          "LRU/OPT sont des algorithmes « à pile » : pas d'anomalie.")


# ==========================================================================
# PARTIE B - Pagination à la demande + TLB + EAT
# ==========================================================================
class PagingSystem:
    """
    Mémoire virtuelle paginée.
      page_size  : taille d'une page/cadre (octets, puissance de 2)
      num_pages  : taille de l'espace d'adressage logique (en pages)
      num_frames : nombre de cadres physiques
      tlb_size   : nombre d'entrées de la TLB (0 = pas de TLB)
      policy     : FIFO | LRU | OPT (remplacement des cadres)
    La TLB utilise le remplacement LRU.
    """

    def __init__(self, page_size=256, num_pages=16, num_frames=4,
                 tlb_size=2, policy="LRU"):
        self.ps, self.np, self.nf = page_size, num_pages, num_frames
        self.tlb_size, self.policy = tlb_size, policy
        self.page_table = {}                      # page -> cadre (pages valides)
        self.frames = [None] * num_frames         # cadre -> page
        self.tlb = OrderedDict()                  # page -> cadre (ordre LRU)
        self.loaded_at, self.last_used = {}, {}
        self.accesses = self.tlb_hits = self.faults = 0

    def run(self, addresses, verbose=True):
        pages = [a // self.ps for a in addresses]     # utile pour OPT
        for t, addr in enumerate(addresses):
            self._access(t, addr, pages, verbose)

    def _access(self, t, addr, pages, verbose):
        if not 0 <= addr < self.np * self.ps:
            print(f" t={t:<3} adresse {addr} HORS LIMITES (segmentation fault simulée)")
            return
        page, off = divmod(addr, self.ps)
        self.accesses += 1
        note = []
        if page in self.tlb:                          # --- TLB hit
            frame = self.tlb[page]
            self.tlb.move_to_end(page)
            self.tlb_hits += 1
            note.append("TLB HIT")
        else:                                         # --- TLB miss
            note.append("TLB MISS")
            if page in self.page_table:               # page déjà résidente
                frame = self.page_table[page]
                note.append("table des pages: valide")
            else:                                     # --- défaut de page
                self.faults += 1
                frame = self._handle_fault(t, page, pages, note)
            self._tlb_insert(page, frame)
        self.last_used[page] = t
        phys = frame * self.ps + off
        if verbose:
            print(f" t={t:<3} @log={addr:<6} page={page:<3} off={off:<4} -> "
                  f"cadre={frame} @phys={phys:<6} | " + " ; ".join(note))

    def _handle_fault(self, t, page, pages, note):
        if None in self.frames:
            frame = self.frames.index(None)
            note.append(f"DÉFAUT DE PAGE: chargée dans le cadre libre {frame}")
        else:
            res = self.frames
            if self.policy == "FIFO":
                victim = min(res, key=lambda p: self.loaded_at[p])
            elif self.policy == "LRU":
                victim = min(res, key=lambda p: self.last_used[p])
            else:                                     # OPT
                def nxt(p):
                    try:
                        return pages.index(p, t + 1)
                    except ValueError:
                        return INF
                victim = max(res, key=nxt)
            frame = self.frames.index(victim)
            del self.page_table[victim]               # invalider la table...
            self.tlb.pop(victim, None)                # ...et la TLB
            note.append(f"DÉFAUT DE PAGE: {self.policy} évince page {victim} "
                        f"(cadre {frame})")
        self.frames[frame] = page
        self.page_table[page] = frame
        self.loaded_at[page] = t
        return frame

    def _tlb_insert(self, page, frame):
        if self.tlb_size == 0:
            return
        if len(self.tlb) >= self.tlb_size:
            self.tlb.popitem(last=False)              # éviction LRU de la TLB
        self.tlb[page] = frame

    # ---- affichage / statistiques ----
    def state(self):
        print("\n  Table des pages (valides) :",
              {p: f for p, f in sorted(self.page_table.items())})
        print("  Cadres physiques          :", self.frames)
        print("  TLB (ancien -> récent)    :", dict(self.tlb))

    def report(self, tlb_ns=10, mem_ns=100, fault_ms=8.0):
        n = self.accesses
        if n == 0:
            return
        h = self.tlb_hits / n
        p = self.faults / n
        eat0 = eat(h, tlb_ns, mem_ns)
        eat1 = (1 - p) * eat0 + p * fault_ms * 1_000_000
        print(f"\n  Accès : {n}   TLB hits : {self.tlb_hits} (h = {h:.1%})   "
              f"défauts de page : {self.faults} (p = {p:.1%})")
        print(f"  EAT (sans défauts) = h(t+m) + (1-h)(t+2m) = "
              f"{h:.3f}x{tlb_ns + mem_ns} + {1 - h:.3f}x{tlb_ns + 2 * mem_ns} "
              f"= {eat0:.2f} ns")
        print(f"  EAT (avec défauts, service={fault_ms} ms) = "
              f"(1-p)xEAT + p x service = {eat1:,.2f} ns")


def eat(h, tlb_ns=10, mem_ns=100):
    """Effective Access Time (sans défaut de page).
       TLB hit : t + m ; TLB miss : t + m (table des pages) + m (donnée)."""
    return h * (tlb_ns + mem_ns) + (1 - h) * (tlb_ns + 2 * mem_ns)


def eat_table(tlb_ns=10, mem_ns=100):
    print(f"\n=== EAT en fonction du taux de succès TLB (t={tlb_ns} ns, m={mem_ns} ns) ===")
    for h in (0.0, 0.5, 0.80, 0.90, 0.98, 1.0):
        print(f"  h = {h:>4.0%} -> EAT = {eat(h, tlb_ns, mem_ns):6.1f} ns")


def translate_demo(addr=1234, page_size=256):
    """Montre le calcul logique -> physique sur un exemple (table des pages fixe)."""
    pt = {0: 5, 1: 2, 2: 7, 3: 0, 4: 3}
    page, off = divmod(addr, page_size)
    print(f"\n=== Traduction d'adresse : @logique = {addr}, page_size = {page_size} ===")
    print(f"  page = {addr} // {page_size} = {page}   offset = {addr} % {page_size} = {off}")
    print(f"  table des pages (exemple) : {pt}")
    if page in pt:
        phys = pt[page] * page_size + off
        print(f"  cadre = {pt[page]}  ->  @physique = {pt[page]} x {page_size} + {off} = {phys}")
    else:
        print("  page non mappée -> défaut de page")
