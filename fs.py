"""
fs.py - Milestone 3 (bonus) : mini système de fichiers à base d'inodes
stocké dans un fichier-disque (esinos.disk).

Disposition du disque (blocs de 512 octets, 256 blocs = 128 Ko) :

    bloc 0      : superbloc (magic, géométrie)
    bloc 1      : bitmap des inodes   (1 octet par inode  : 0 libre / 1 utilisé)
    bloc 2      : bitmap des blocs    (1 octet par bloc   : 0 libre / 1 utilisé)
    blocs 3-6   : table des inodes    (32 inodes x 64 octets)
    blocs 7-255 : blocs de données

Inode (64 octets) : type, taille, 8 pointeurs directs, 1 pointeur indirect
simple (vers un bloc contenant 128 numéros de blocs), date de modification.
Taille max. d'un fichier = (8 + 128) x 512 = 69 632 octets.

Un répertoire est un fichier spécial dont le contenu est une suite d'entrées
de 32 octets : nom (28 octets) + numéro d'inode (4 octets).
L'inode 0 est la racine "/".
"""
import os
import struct
import time

BLOCK = 512
NBLOCKS = 256
NINODES = 32
INODE_SIZE = 64
INODES_PER_BLOCK = BLOCK // INODE_SIZE            # 8
ITABLE_START = 3
ITABLE_BLOCKS = NINODES // INODES_PER_BLOCK       # 4
DATA_START = ITABLE_START + ITABLE_BLOCKS         # 7
NDIRECT = 8
PTRS_PER_BLOCK = BLOCK // 4                       # 128
MAX_FILE = (NDIRECT + PTRS_PER_BLOCK) * BLOCK
MAGIC = 0x4E495345                                # "ESIN" en little-endian
DIRENT = 32
NAME_MAX = 28

T_FREE, T_FILE, T_DIR = 0, 1, 2
TYPE_NAME = {T_FREE: "libre", T_FILE: "fichier", T_DIR: "répertoire"}

SB_FMT = "<7I"
INODE_FMT = "<B3xI8III16x"                        # = 64 octets
assert struct.calcsize(INODE_FMT) == INODE_SIZE


class FSError(Exception):
    pass


class FileSystem:
    def __init__(self, path="esinos.disk"):
        self.path = path
        self.ibmap = bytearray(NINODES)
        self.bbmap = bytearray(NBLOCKS)

    # ------------------------------------------------------------ disque brut
    def _read_block(self, n):
        with open(self.path, "rb") as f:
            f.seek(n * BLOCK)
            return f.read(BLOCK)

    def _write_block(self, n, data):
        assert len(data) <= BLOCK
        with open(self.path, "r+b") as f:
            f.seek(n * BLOCK)
            f.write(data.ljust(BLOCK, b"\0"))

    def _flush_bitmaps(self):
        self._write_block(1, bytes(self.ibmap))
        self._write_block(2, bytes(self.bbmap))

    # ------------------------------------------------------- format / montage
    def format(self):
        with open(self.path, "wb") as f:
            f.write(b"\0" * (NBLOCKS * BLOCK))
        self._write_block(0, struct.pack(SB_FMT, MAGIC, BLOCK, NBLOCKS,
                                         NINODES, ITABLE_START, DATA_START, 0))
        self.ibmap = bytearray(NINODES)
        self.bbmap = bytearray(NBLOCKS)
        for b in range(DATA_START):                  # métadonnées réservées
            self.bbmap[b] = 1
        self.ibmap[0] = 1                            # inode 0 = racine
        self._write_inode(0, dict(type=T_DIR, size=0, direct=[0] * NDIRECT,
                                  indirect=0, mtime=int(time.time())))
        self._flush_bitmaps()

    def mount(self):
        if not os.path.exists(self.path):
            raise FSError(f"disque introuvable : {self.path} (utilisez 'format')")
        sb = struct.unpack(SB_FMT, self._read_block(0)[:struct.calcsize(SB_FMT)])
        if sb[0] != MAGIC:
            raise FSError("superbloc invalide (disque non formaté ?)")
        self.ibmap = bytearray(self._read_block(1)[:NINODES])
        self.bbmap = bytearray(self._read_block(2)[:NBLOCKS])

    # ------------------------------------------------------------------ inodes
    def _write_inode(self, n, d):
        blk = ITABLE_START + n // INODES_PER_BLOCK
        off = (n % INODES_PER_BLOCK) * INODE_SIZE
        raw = bytearray(self._read_block(blk))
        raw[off:off + INODE_SIZE] = struct.pack(
            INODE_FMT, d["type"], d["size"], *d["direct"], d["indirect"], d["mtime"])
        self._write_block(blk, bytes(raw))

    def _read_inode(self, n):
        blk = ITABLE_START + n // INODES_PER_BLOCK
        off = (n % INODES_PER_BLOCK) * INODE_SIZE
        t = struct.unpack(INODE_FMT, self._read_block(blk)[off:off + INODE_SIZE])
        return dict(type=t[0], size=t[1], direct=list(t[2:2 + NDIRECT]),
                    indirect=t[2 + NDIRECT], mtime=t[3 + NDIRECT])

    def _alloc_inode(self, typ):
        for n in range(NINODES):
            if not self.ibmap[n]:
                self.ibmap[n] = 1
                self._write_inode(n, dict(type=typ, size=0, direct=[0] * NDIRECT,
                                          indirect=0, mtime=int(time.time())))
                return n
        raise FSError("plus d'inodes libres")

    def _free_inode(self, n):
        self.ibmap[n] = 0
        self._write_inode(n, dict(type=T_FREE, size=0, direct=[0] * NDIRECT,
                                  indirect=0, mtime=0))

    # ------------------------------------------------------------------ blocs
    def _free_blocks_count(self):
        return self.bbmap.count(0)

    def _alloc_block(self):
        for b in range(DATA_START, NBLOCKS):
            if not self.bbmap[b]:
                self.bbmap[b] = 1
                self._write_block(b, b"")            # bloc remis à zéro
                return b
        raise FSError("disque plein")

    def _inode_blocks(self, ino):
        """Liste ordonnée des blocs de DONNÉES + (bloc indirect, ou 0)."""
        d = self._read_inode(ino)
        data = [b for b in d["direct"] if b]
        if d["indirect"]:
            raw = self._read_block(d["indirect"])
            data += [p for p in struct.unpack(f"<{PTRS_PER_BLOCK}I", raw) if p]
        return data, d["indirect"]

    def _read_data(self, ino):
        d = self._read_inode(ino)
        blocks, _ = self._inode_blocks(ino)
        raw = b"".join(self._read_block(b) for b in blocks)
        return raw[:d["size"]]

    def _write_data(self, ino, data):
        """Remplace tout le contenu de l'inode par `data` (atomique : on vérifie
        l'espace disponible avant de libérer l'ancien contenu)."""
        if len(data) > MAX_FILE:
            raise FSError(f"fichier trop grand (max {MAX_FILE} octets)")
        old, old_ind = self._inode_blocks(ino)
        nblk = -(-len(data) // BLOCK)                # division plafond
        need = nblk + (1 if nblk > NDIRECT else 0)
        if need > self._free_blocks_count() + len(old) + (1 if old_ind else 0):
            raise FSError("espace disque insuffisant")
        for b in old + ([old_ind] if old_ind else []):
            self.bbmap[b] = 0
        blocks = [self._alloc_block() for _ in range(nblk)]
        for i, b in enumerate(blocks):
            self._write_block(b, data[i * BLOCK:(i + 1) * BLOCK])
        direct = (blocks[:NDIRECT] + [0] * NDIRECT)[:NDIRECT]
        indirect = 0
        if nblk > NDIRECT:                           # bloc d'indirection
            indirect = self._alloc_block()
            ptrs = blocks[NDIRECT:]
            self._write_block(indirect, struct.pack(f"<{len(ptrs)}I", *ptrs))
        d = self._read_inode(ino)
        d.update(size=len(data), direct=direct, indirect=indirect,
                 mtime=int(time.time()))
        self._write_inode(ino, d)
        self._flush_bitmaps()

    # ------------------------------------------------------------- répertoires
    def _dir_entries(self, ino):
        raw = self._read_data(ino)
        out = []
        for i in range(0, len(raw), DIRENT):
            name, n = struct.unpack("<28sI", raw[i:i + DIRENT])
            name = name.rstrip(b"\0").decode()
            if name:
                out.append((name, n))
        return out

    def _write_dir(self, ino, entries):
        raw = b"".join(struct.pack("<28sI", n.encode(), i) for n, i in entries)
        self._write_data(ino, raw)

    @staticmethod
    def _parts(path):
        return [p for p in path.split("/") if p]

    def _resolve(self, path):
        ino = 0
        for part in self._parts(path):
            if self._read_inode(ino)["type"] != T_DIR:
                raise FSError(f"{part}: pas un répertoire")
            ent = dict(self._dir_entries(ino))
            if part not in ent:
                raise FSError(f"{path}: introuvable")
            ino = ent[part]
        return ino

    def _split(self, path):
        parts = self._parts(path)
        if not parts:
            raise FSError("chemin invalide")
        name = parts[-1]
        if len(name.encode()) > NAME_MAX:
            raise FSError(f"nom trop long (max {NAME_MAX} octets)")
        parent = self._resolve("/" + "/".join(parts[:-1]))
        if self._read_inode(parent)["type"] != T_DIR:
            raise FSError("le parent n'est pas un répertoire")
        return parent, name

    # --------------------------------------------------------------- API publique
    def mkdir(self, path):
        parent, name = self._split(path)
        ents = self._dir_entries(parent)
        if any(n == name for n, _ in ents):
            raise FSError(f"{path}: existe déjà")
        ino = self._alloc_inode(T_DIR)
        try:
            self._write_dir(parent, ents + [(name, ino)])
        except FSError:
            self._free_inode(ino)
            self._flush_bitmaps()
            raise
        self._flush_bitmaps()
        return ino

    def write_file(self, path, data, append=False):
        """Crée le fichier s'il n'existe pas ; sinon l'écrase (ou ajoute)."""
        if isinstance(data, str):
            data = data.encode()
        parent, name = self._split(path)
        ents = self._dir_entries(parent)
        found = dict(ents).get(name)
        if found is None:
            ino = self._alloc_inode(T_FILE)
            try:
                self._write_data(ino, data)
                self._write_dir(parent, ents + [(name, ino)])
            except FSError:
                self._free_data_and_inode(ino)
                raise
        else:
            if self._read_inode(found)["type"] != T_FILE:
                raise FSError(f"{path}: est un répertoire")
            if append:
                data = self._read_data(found) + data
            self._write_data(found, data)
            ino = found
        self._flush_bitmaps()
        return ino

    def read_file(self, path):
        ino = self._resolve(path)
        if self._read_inode(ino)["type"] != T_FILE:
            raise FSError(f"{path}: est un répertoire")
        return self._read_data(ino)

    def _free_data_and_inode(self, ino):
        blocks, ind = self._inode_blocks(ino)
        for b in blocks + ([ind] if ind else []):
            self.bbmap[b] = 0
        self._free_inode(ino)
        self._flush_bitmaps()

    def remove(self, path, is_dir=False):
        if not self._parts(path):
            raise FSError("impossible de supprimer la racine")
        parent, name = self._split(path)
        ents = self._dir_entries(parent)
        ino = dict(ents).get(name)
        if ino is None:
            raise FSError(f"{path}: introuvable")
        typ = self._read_inode(ino)["type"]
        if is_dir and typ != T_DIR:
            raise FSError(f"{path}: n'est pas un répertoire")
        if not is_dir and typ == T_DIR:
            raise FSError(f"{path}: est un répertoire (utilisez rmdir)")
        if typ == T_DIR and self._dir_entries(ino):
            raise FSError(f"{path}: répertoire non vide")
        self._free_data_and_inode(ino)
        self._write_dir(parent, [(n, i) for n, i in ents if n != name])
        self._flush_bitmaps()

    def listdir(self, path="/"):
        ino = self._resolve(path)
        if self._read_inode(ino)["type"] != T_DIR:
            d = self._read_inode(ino)
            return [(self._parts(path)[-1], ino, d["type"], d["size"])]
        out = []
        for name, n in self._dir_entries(ino):
            d = self._read_inode(n)
            out.append((name, n, d["type"], d["size"]))
        return out

    def stat(self, path):
        ino = self._resolve(path)
        d = self._read_inode(ino)
        blocks, ind = self._inode_blocks(ino)
        d.update(ino=ino, blocks=blocks, ind=ind)
        return d

    def inode_table(self):
        out = []
        for n in range(NINODES):
            if self.ibmap[n]:
                d = self._read_inode(n)
                blocks, ind = self._inode_blocks(n)
                out.append((n, d["type"], d["size"], blocks, ind))
        return out

    def df(self):
        used_b = NBLOCKS - self._free_blocks_count()
        used_i = sum(self.ibmap)
        return dict(blocks_total=NBLOCKS, blocks_used=used_b,
                    blocks_data_free=self._free_blocks_count(),
                    inodes_total=NINODES, inodes_used=used_i)


# ==========================================================================
# Affichages
# ==========================================================================
def print_ls(fs, path="/"):
    rows = fs.listdir(path)
    print(f"Contenu de {path} :")
    print("  inode  type         taille  nom")
    for name, n, t, size in rows:
        print(f"  {n:>5}  {TYPE_NAME[t]:<11} {size:>6}  {name}{'/' if t == T_DIR else ''}")
    if not rows:
        print("  (vide)")


def print_inodes(fs):
    print("Table des inodes (inodes utilisés) :")
    print("  inode  type         taille  blocs de données            indirect")
    for n, t, size, blocks, ind in fs.inode_table():
        bl = ",".join(map(str, blocks)) or "-"
        if len(bl) > 26:
            bl = bl[:23] + "..."
        print(f"  {n:>5}  {TYPE_NAME[t]:<11} {size:>6}  {bl:<27} {ind or '-'}")


def print_blocks(fs):
    print("Carte des blocs (M=métadonnées  #=données  .=libre), 64 par ligne :")
    for row in range(0, NBLOCKS, 64):
        line = ""
        for b in range(row, row + 64):
            line += "M" if b < DATA_START else ("#" if fs.bbmap[b] else ".")
        print(f"  {row:>3}: {line}")


def print_stat(fs, path):
    s = fs.stat(path)
    print(f"  inode={s['ino']}  type={TYPE_NAME[s['type']]}  taille={s['size']} octets")
    print(f"  mtime={time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(s['mtime']))}")
    print(f"  pointeurs directs : {[b for b in s['direct']]}")
    print(f"  pointeur indirect : {s['ind'] or 0}")
    print(f"  blocs de données  : {s['blocks']}")


def print_df(fs):
    d = fs.df()
    print(f"  Blocs  : {d['blocks_used']}/{d['blocks_total']} utilisés "
          f"({d['blocks_data_free']} libres pour les données, "
          f"{d['blocks_data_free'] * BLOCK} octets)")
    print(f"  Inodes : {d['inodes_used']}/{d['inodes_total']} utilisés")


FS_HELP = """Commandes du système de fichiers :
  format                  formate le disque (efface tout)
  ls [chemin]             liste un répertoire
  mkdir chemin            crée un répertoire
  write chemin texte...   crée/écrase un fichier avec ce texte
  append chemin texte...  ajoute du texte à la fin
  gen chemin N            crée un fichier de N octets (teste l'indirection)
  cat chemin              affiche un fichier
  rm chemin               supprime un fichier
  rmdir chemin            supprime un répertoire vide
  stat chemin             détails de l'inode (blocs directs/indirects)
  inodes                  table des inodes
  blocks                  carte des blocs du disque
  df                      espace utilisé
  help | exit"""


def fs_command(fs, line):
    """Exécute une commande ; renvoie False pour quitter."""
    parts = line.strip().split(None, 2)
    if not parts:
        return True
    cmd, args = parts[0], parts[1:]
    try:
        if cmd in ("exit", "quit"):
            return False
        elif cmd == "help":
            print(FS_HELP)
        elif cmd == "format":
            fs.format()
            print("Disque formaté.")
        elif cmd == "ls":
            print_ls(fs, args[0] if args else "/")
        elif cmd == "mkdir":
            print(f"Répertoire créé (inode {fs.mkdir(args[0])}).")
        elif cmd in ("write", "append"):
            text = args[1] if len(args) > 1 else ""
            ino = fs.write_file(args[0], text + "\n", append=(cmd == "append"))
            print(f"OK (inode {ino}).")
        elif cmd == "gen":
            n = int(args[1])
            data = ("".join(chr(65 + i % 26) for i in range(n))).encode()
            print(f"OK (inode {fs.write_file(args[0], data)}, {n} octets).")
        elif cmd == "cat":
            print(fs.read_file(args[0]).decode(errors="replace"), end="")
        elif cmd == "rm":
            fs.remove(args[0])
            print("Supprimé.")
        elif cmd == "rmdir":
            fs.remove(args[0], is_dir=True)
            print("Répertoire supprimé.")
        elif cmd == "stat":
            print_stat(fs, args[0])
        elif cmd == "inodes":
            print_inodes(fs)
        elif cmd == "blocks":
            print_blocks(fs)
        elif cmd == "df":
            print_df(fs)
        else:
            print(f"Commande inconnue : {cmd} (tapez 'help')")
    except (IndexError, ValueError):
        print("Arguments invalides (tapez 'help').")
    except FSError as e:
        print(f"Erreur : {e}")
    return True


def fs_shell(fs):
    print("\n=== Mini système de fichiers (inodes) ===")
    print(FS_HELP)
    while True:
        try:
            line = input("\nesinos-fs> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not fs_command(fs, line):
            return


def fs_demo(fs):
    print("\n=== DÉMO Système de fichiers ===")
    script = [
        "format", "mkdir /docs", "write /hello.txt Bonjour esinos",
        "write /docs/note.txt Systemes d'Exploitation UIR/ESIN",
        "ls /", "ls /docs", "cat /docs/note.txt", "inodes", "stat /hello.txt",
        "gen /big.bin 6000", "stat /big.bin", "blocks", "df",
        "rm /hello.txt", "inodes", "rmdir /docs", "rm /docs/note.txt",
        "rmdir /docs", "ls /", "blocks", "df"]
    for cmd in script:
        print(f"\nesinos-fs> {cmd}")
        fs_command(fs, cmd)
