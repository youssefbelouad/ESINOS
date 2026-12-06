"""Tests automatiques : python3 tests.py"""
import os, tempfile
import scheduler as sch, memory as mem, fs as fsm

def test_scheduler():
    p = sch.sample_processes()
    avg = lambda a, q=3: sch.stats(*a(p, quantum=q))["avg_wait"]
    assert avg(sch.fcfs) == 8.75
    assert avg(sch.sjf) == 7.75
    assert avg(sch.srtf) == 6.5
    # arrivée tardive => CPU inactive
    g, _ = sch.fcfs([sch.Process(1, 3, 2)])
    assert g == [("IDLE", 0, 3), ("P1", 3, 5)]

def test_memory():
    ref = [7,0,1,2,0,3,0,4,2,3,0,3,2,1,2,0,1,7,0,1]
    assert [mem.replace_sim(ref, 3, a)[1] for a in mem.POLICIES] == [15, 12, 9]
    b = [1,2,3,4,1,2,5,1,2,3,4,5]
    assert mem.replace_sim(b, 3, "FIFO")[1] == 9 and mem.replace_sim(b, 4, "FIFO")[1] == 10
    assert abs(mem.eat(0.8) - 130) < 1e-9          # 0.8*110 + 0.2*210
    s = mem.PagingSystem(256, 8, 2, 2, "FIFO"); s.run([0, 300, 5], verbose=False)
    assert s.faults == 2 and s.tlb_hits == 1

def test_fs():
    path = os.path.join(tempfile.mkdtemp(), "t.disk")
    f = fsm.FileSystem(path); f.format(); f.mkdir("/d")
    big = os.urandom(50000)
    f.write_file("/d/big", big)
    g = fsm.FileSystem(path); g.mount()
    assert g.read_file("/d/big") == big
    g.remove("/d/big"); g.remove("/d", is_dir=True)
    assert g.df()["blocks_used"] == fsm.DATA_START and g.df()["inodes_used"] == 1

if __name__ == "__main__":
    for t in (test_scheduler, test_memory, test_fs):
        t(); print("OK", t.__name__)
