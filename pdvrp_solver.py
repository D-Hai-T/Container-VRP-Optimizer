"""
PDVRP - Port Drayage Vehicle Routing Problem
OR-Tools Vehicle Routing Library
Mô hình: Nội_bộ_cảng_biển.pdf  |  Dữ liệu: containers.csv, vehicles.csv

Node layout (1 depot + N pickup + N dropoff):
  0          → depot (dùng chung, tọa độ trung bình của fleet)
  1..N       → pickup  nhiệm vụ j   (j = node-1)
  N+1..2N    → dropoff nhiệm vụ j   (j = node-N-1)
"""

import csv, math, os, sys, time
from ortools.constraint_solver import routing_enums_pb2, pywrapcp
import pandas as pd

# ─────────────────────────── CẤU HÌNH ────────────────────────────
SPEED_MPM       = 333.33    # m/phút (20 km/h)
TIME_SCALE      = 10        # 1 unit = 0.1 phút
T_MAX_MIN       = 927.55    # Ca làm việc (phút)
# tọa độ này lấy ở đâu nhỉ?
DEPOT_X         = 2500.0    
DEPOT_Y         = 4000.0
SOFT_LATE_WIN   = 60.0      # cửa sổ mềm: ready + 60 phút (phút)
PRIORITY_MAP    = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
SOLVER_TIME_SEC = 120
# ─────────────────────────────────────────────────────────────────

# ═══════════════════════════════════════════════════════════════════
# 1. ĐỌC DỮ LIỆU
# ═══════════════════════════════════════════════════════════════════
def load_containers(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "id":         r["container_id"],
                "type":       r["type"],
                "priority":   PRIORITY_MAP.get(r["priority"], 2),
                "pickup_x":   float(r["pickup_x"]),
                "pickup_y":   float(r["pickup_y"]),
                "dropoff_x":  float(r["dropoff_x"]),
                "dropoff_y":  float(r["dropoff_y"]),
                "lift_time":  float(r["lift_time_min"]),
                "ready_time": float(r["ready_time_min"]),
            })
    return rows

def load_vehicles(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({"id": r["vehicle_id"],
                         "x": float(r["start_x"]),
                         "y": float(r["start_y"])})
    return rows

# ═══════════════════════════════════════════════════════════════════
# 2. TÍNH K BAN ĐẦU (Greedy – theo calculate_k.py)
# ═══════════════════════════════════════════════════════════════════
def _dist(x1,y1,x2,y2): return math.hypot(x2-x1,y2-y1)

def estimate_k_greedy_concurrent(jobs):
    jobs = sorted(jobs, key=lambda c: c["ready_time"])
    fleet = []
    for c in jobs:
        best_v, best_wait = None, float("inf")
        for v in fleet:
            if v["free_time"] > c["ready_time"]: continue
            arrive = v["free_time"] + _dist(v["x"],v["y"],c["pickup_x"],c["pickup_y"])/SPEED_MPM
            w = abs(arrive - c["ready_time"])
            if w < best_wait: best_wait, best_v = w, v
        if best_v is None:
            best_v = {"id": len(fleet)+1, "free_time": 0.0, "x": DEPOT_X, "y": DEPOT_Y}
            fleet.append(best_v)
        arrive = best_v["free_time"] + _dist(best_v["x"],best_v["y"],c["pickup_x"],c["pickup_y"])/SPEED_MPM
        start  = max(arrive, c["ready_time"])
        dl = _dist(c["pickup_x"],c["pickup_y"],c["dropoff_x"],c["dropoff_y"])
        best_v["free_time"] = start + c["lift_time"] + dl/SPEED_MPM + c["lift_time"]
        best_v["x"], best_v["y"] = c["dropoff_x"], c["dropoff_y"]
    return len(fleet)

def estimate_k_by_makespan(jobs, max_makespan):
    jobs = sorted(jobs, key=lambda c: c["ready_time"])
    k = 1
    while True:
        fleet = [{"x":DEPOT_X,"y":DEPOT_Y,"free_time":0.0} for _ in range(k)]
        for c in jobs:
            best_v, best_fin = None, float("inf")
            for v in fleet:
                de = _dist(v["x"],v["y"],c["pickup_x"],c["pickup_y"])
                st = max(v["free_time"]+de/SPEED_MPM, c["ready_time"])
                dl = _dist(c["pickup_x"],c["pickup_y"],c["dropoff_x"],c["dropoff_y"])
                fin = st + c["lift_time"] + dl/SPEED_MPM + c["lift_time"]
                if fin < best_fin: best_fin, best_v = fin, v
            best_v["free_time"] = best_fin
            best_v["x"], best_v["y"] = c["dropoff_x"], c["dropoff_y"]
        ms = max(v["free_time"] for v in fleet)
        if ms <= max_makespan: return k, ms
        k += 1

# ═══════════════════════════════════════════════════════════════════
# 3. MÔ HÌNH OR-TOOLS ROUTING
# ═══════════════════════════════════════════════════════════════════
def s(minutes): return round(minutes * TIME_SCALE)   # float → scaled int
def u(scaled):  return scaled / TIME_SCALE            # scaled int → float phút

def export_all_to_excel(result, vehicles, K_use, N, path):
    # 1. Chuẩn bị dữ liệu Route Plan
    df_route = pd.DataFrame(result["schedule"])

    # 2. Chuẩn bị dữ liệu Vehicle Summary
    rows_vs = []
    if result["routes"]:
        for k, jobs in result["routes"].items():
            sk = [r for r in result["schedule"] if r["vehicle_idx"]==k]
            rows_vs.append({
                "vehicle_id":    vehicles[k]["id"],
                "trips":         len(jobs),
                "first_start":   round(min(r["arrive_pickup_min"] for r in sk),2),
                "last_finish":   round(max(r["finish_min"]        for r in sk),2),
                "span_min":      round(max(r["finish_min"] for r in sk)-min(r["arrive_pickup_min"] for r in sk),2),
                "total_late_min":round(sum(r["late_min"] for r in sk),2),
            })
        rows_vs.sort(key=lambda r: r["vehicle_id"])
    df_vehicle = pd.DataFrame(rows_vs)

    # 3. Chuẩn bị dữ liệu Global Summary
    rows_gs = [
        {"parameter": "status",               "value": result["status"]},
        {"parameter": "solve_time_sec",       "value": round(result["solve_time_sec"],1)},
        {"parameter": "objective_value",      "value": result["objective"]},
        {"parameter": "K_used_baseline",      "value": K_use},
        {"parameter": "K_actually_used",      "value": result["num_vehicles_used"]},
        {"parameter": "total_containers",     "value": N},
        {"parameter": "containers_served",    "value": sum(len(v) for v in result["routes"].values())},
        {"parameter": "containers_dropped",   "value": len(result["dropped"])},
        {"parameter": "makespan_min",         "value": round(result["makespan_min"],2)},
        {"parameter": "makespan_hours",       "value": round(result["makespan_min"]/60,2)},
    ]
    df_global = pd.DataFrame(rows_gs)

    # Tạo nhãn (labels) cho dễ đọc: Depot, PU_1... PU_200, DO_1... DO_200
    labels = ["Depot"] + [f"PU_{i+1}" for i in range(N)] + [f"DO_{i+1}" for i in range(N)]
    df_matrix = pd.DataFrame(result["time_matrix"], index=labels, columns=labels)

    # 4. Xuất ra file Excel với nhiều Sheets
    with pd.ExcelWriter(path, engine='openpyxl') as writer:
        df_global.to_excel(writer, sheet_name="Global Summary", index=False)
        df_vehicle.to_excel(writer, sheet_name="Vehicle Summary", index=False)
        df_route.to_excel(writer, sheet_name="Route Plan", index=False)
        df_matrix.to_excel(writer, sheet_name="Time Matrix", index=True)


def solve_pdvrp(containers, vehicles, t_max_min=T_MAX_MIN, time_sec=SOLVER_TIME_SEC):
    N  = len(containers)
    K  = len(vehicles)
    TM = s(t_max_min)

    # ── Tọa độ nodes ──────────────────────────────────────────────
    # 0: depot | 1..N: pickup_j | N+1..2N: dropoff_j
    coords = [(DEPOT_X, DEPOT_Y)]
    for c in containers: coords.append((c["pickup_x"],  c["pickup_y"]))
    for c in containers: coords.append((c["dropoff_x"], c["dropoff_y"]))
    num_nodes = len(coords)  # 1 + 2N

    # ── Ma trận thời gian ─────────────────────────────────────────
    print(f"  Tính ma trận thời gian ({num_nodes}×{num_nodes})...")
    tm = [[round(_dist(coords[i][0],coords[i][1],coords[j][0],coords[j][1])
                 / SPEED_MPM * TIME_SCALE)
           for j in range(num_nodes)] for i in range(num_nodes)]

    # ── Service time (lift) tại mỗi node ─────────────────────────
    svc = [0] * num_nodes
    for j,c in enumerate(containers):
        lt = s(c["lift_time"])
        svc[1+j]   = lt   # pickup
        svc[1+N+j] = lt   # dropoff

    # ── Time windows ──────────────────────────────────────────────
    # depot:    [0, TM]
    # pickup_j: [ready_j, TM]   (xe được đến muộn: container chờ)
    # dropoff_j:[0, TM]
    tw = [(0, TM)]
    for c in containers: tw.append((s(c["ready_time"]), TM))
    for _ in containers: tw.append((0, TM))

    # ── Manager & Model ───────────────────────────────────────────
    manager = pywrapcp.RoutingIndexManager(num_nodes, K, 0)
    routing = pywrapcp.RoutingModel(manager)

    # ── Transit callback (travel + service tại origin) ────────────
    def transit(from_idx, to_idx):
        i = manager.IndexToNode(from_idx)
        j = manager.IndexToNode(to_idx)
        return tm[i][j] + svc[i]

    cb_idx = routing.RegisterTransitCallback(transit)
    routing.SetArcCostEvaluatorOfAllVehicles(cb_idx)

    # ── Time dimension ────────────────────────────────────────────
    routing.AddDimension(cb_idx,
        slack_max=TM,           # cho phép chờ tối đa TM
        capacity=TM,
        fix_start_cumul_to_zero=True,
        name="Time")
    tdim = routing.GetDimensionOrDie("Time")

    # Hard time windows
    for node in range(num_nodes):
        idx = manager.NodeToIndex(node)
        tdim.CumulVar(idx).SetRange(*tw[node])

    # Minimize makespan: cumulVar tại điểm kết thúc mỗi xe
    for k in range(K):
        tdim.SetSpanCostCoefficientForVehicle(1, k)

    # ── Pickup & Delivery ─────────────────────────────────────────
    solver = routing.solver()
    for j in range(N):
        pu_idx = manager.NodeToIndex(1+j)
        do_idx = manager.NodeToIndex(1+N+j)
        routing.AddPickupAndDelivery(pu_idx, do_idx)
        solver.Add(routing.VehicleVar(pu_idx) == routing.VehicleVar(do_idx))
        solver.Add(tdim.CumulVar(pu_idx) <= tdim.CumulVar(do_idx))

    # ── Soft penalty trễ (ưu tiên HIGH nặng hơn) ─────────────────
    soft_window = s(SOFT_LATE_WIN)
    for j,c in enumerate(containers):
        do_idx  = manager.NodeToIndex(1+N+j)
        deadline = s(c["ready_time"]) + soft_window
        penalty  = c["priority"] * 500   # HIGH=1500, MED=1000, LOW=500
        tdim.SetCumulVarSoftUpperBound(do_idx, deadline, penalty)

    # ── Tham số tìm kiếm ──────────────────────────────────────────
    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION)
    params.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH)
    params.time_limit.seconds = time_sec
    params.log_search = False  # bật True nếu muốn xem log chi tiết

    # ── Giải ──────────────────────────────────────────────────────
    print(f"  Bắt đầu giải (timeout={time_sec}s, {K} xe)...")
    t0  = time.time()
    sol = routing.SolveWithParameters(params)
    elapsed = time.time() - t0

    STATUS_NAME = {
        0: "ROUTING_NOT_SOLVED",
        1: "ROUTING_SUCCESS",
        2: "ROUTING_SUCCESS_LOCAL_OPTIMUM_NOT_REACHED", # It found a solution but timed out
        3: "ROUTING_FAIL",
        4: "ROUTING_FAIL_TIMEOUT",
        5: "ROUTING_INVALID",
        6: "ROUTING_INFEASIBLE"
    }
    status_str = STATUS_NAME.get(routing.status(), str(routing.status()))
    print(f"  Trạng thái: {status_str} | Thời gian: {elapsed:.1f}s", end="")
    if sol:
        print(f" | Objective: {sol.ObjectiveValue():,}")
    else:
        print()

    if sol is None:
        return None

    # ── Trích xuất ────────────────────────────────────────────────
    routes, schedule = {}, []
    for k in range(K):
        idx = routing.Start(k)
        trip_seq = 0
        while not routing.IsEnd(idx):
            node = manager.IndexToNode(idx)
            if 1 <= node <= N:
                j = node - 1
                c = containers[j]
                pu_idx = manager.NodeToIndex(1+j)
                do_idx = manager.NodeToIndex(1+N+j)
                arrive_pu  = u(sol.Min(tdim.CumulVar(pu_idx)))
                finish_do  = u(sol.Min(tdim.CumulVar(do_idx))) + c["lift_time"]
                start_svc  = max(arrive_pu, c["ready_time"])
                late = max(0.0, finish_do - (c["ready_time"] + SOFT_LATE_WIN))
                trip_seq += 1
                routes.setdefault(k, []).append(j)
                schedule.append({
                    "vehicle_id":        vehicles[k]["id"],
                    "vehicle_idx":       k,
                    "trip_seq":          trip_seq,
                    "container_id":      c["id"],
                    "type":              c["type"],
                    "priority":          c["priority"],
                    "ready_time_min":    round(c["ready_time"],  2),
                    "arrive_pickup_min": round(arrive_pu,        2),
                    "start_service_min": round(start_svc,        2),
                    "finish_min":        round(finish_do,        2),
                    "wait_min":          round(max(0.0, arrive_pu - c["ready_time"]), 2),
                    "late_min":          round(late, 2),
                })
            idx = sol.Value(routing.NextVar(idx))

    makespan = max((r["finish_min"] for r in schedule), default=0.0)
    served_ids = {containers[j]["id"] for k_jobs in routes.values() for j in k_jobs}
    dropped = [c["id"] for j,c in enumerate(containers) if c["id"] not in served_ids]

    return {
        "status":           status_str,
        "solve_time_sec":   elapsed,
        "objective":        sol.ObjectiveValue(),
        "num_vehicles_used":len(routes),
        "makespan_min":     makespan,
        "routes":           routes,
        "schedule":         schedule,
        "dropped":          dropped,
        "time_matrix":      tm,
    }

# ═══════════════════════════════════════════════════════════════════
# 4. XUẤT KẾT QUẢ
# ═══════════════════════════════════════════════════════════════════
def export_route_plan(schedule, path):
    fields = ["vehicle_id","trip_seq","container_id","type","priority",
              "ready_time_min","arrive_pickup_min","start_service_min",
              "finish_min","wait_min","late_min"]
    with open(path,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(schedule)

def export_vehicle_summary(result, vehicles, path):
    rows = []
    for k, jobs in result["routes"].items():
        sk = [r for r in result["schedule"] if r["vehicle_idx"]==k]
        rows.append({
            "vehicle_id":    vehicles[k]["id"],
            "trips":         len(jobs),
            "first_start":   round(min(r["arrive_pickup_min"] for r in sk),2),
            "last_finish":   round(max(r["finish_min"]        for r in sk),2),
            "span_min":      round(max(r["finish_min"] for r in sk)-min(r["arrive_pickup_min"] for r in sk),2),
            "total_late_min":round(sum(r["late_min"] for r in sk),2),
        })
    rows.sort(key=lambda r: r["vehicle_id"])
    with open(path,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

def export_global_summary(result, K_use, N, path):
    rows = [
        ("status",               result["status"]),
        ("solve_time_sec",       round(result["solve_time_sec"],1)),
        ("objective_value",      result["objective"]),
        # ("K_greedy_concurrent",  K_greedy),
        ("K_used_baseline",      K_use),
        ("K_actually_used",      result["num_vehicles_used"]),
        ("total_containers",     N),
        ("containers_served",    sum(len(v) for v in result["routes"].values())),
        ("containers_dropped",   len(result["dropped"])),
        ("makespan_min",         round(result["makespan_min"],2)),
        ("makespan_hours",       round(result["makespan_min"]/60,2)),
    ]
    with open(path,"w",newline="",encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["parameter","value"]); w.writerows(rows)

# ═══════════════════════════════════════════════════════════════════
# 5. MAIN
# ═══════════════════════════════════════════════════════════════════
def main():
    base = os.path.dirname(os.path.abspath(__file__))
    print("="*62)
    print("  PDVRP Solver – OR-Tools Vehicle Routing")
    print("="*62)

    containers = load_containers(os.path.join(base,"containers.csv"))
    vehicles   = load_vehicles  (os.path.join(base,"vehicles.csv"))
    N, K_avail = len(containers), len(vehicles)
    print(f"\n📂 Dữ liệu: {N} container | {K_avail} xe\n")

    # print("🔢 Ước lượng K ban đầu (Greedy):")
    # K_greedy = estimate_k_greedy_concurrent(containers)
    # print(f"   K (greedy concurrent)         = {K_greedy} xe")
    for t_max in [240.0, 480.0, 927.55]:
        kt, mk = estimate_k_by_makespan(containers, t_max)
        print(f"   K (makespan ≤ {t_max:7.2f} phút)  = {kt:3d} xe  [makespan ≈ {mk:.2f} phút]")
    K_baseline, _ = estimate_k_by_makespan(containers, 927.55)
    K_use = min(K_baseline, K_avail)
    print(f"\n   ✅ Dùng K = {K_use} xe (baseline 927.55 phút, fleet có {K_avail} xe)")

    print(f"\n⚙️  Xây dựng mô hình OR-Tools Routing (N={N}, K={K_use})...")
    result = solve_pdvrp(containers, vehicles[:K_use], T_MAX_MIN, SOLVER_TIME_SEC)

    if result is None:
        print("❌ Không tìm được nghiệm khả thi."); sys.exit(1)

    # ── Tóm tắt ──
    print("\n" + "="*62)
    print("  KẾT QUẢ")
    print("="*62)
    print(f"  Trạng thái          : {result['status']}")
    print(f"  Thời gian giải      : {result['solve_time_sec']:.1f}s")
    print(f"  Objective value     : {result['objective']:,}")
    print(f"  K baseline          : {K_use} xe")
    print(f"  K thực tế           : {result['num_vehicles_used']} xe")
    print(f"  Makespan            : {result['makespan_min']:.2f} phút ({result['makespan_min']/60:.2f} giờ)")
    served = sum(len(v) for v in result["routes"].values())
    print(f"  Phục vụ             : {served} / {N} container")
    if result["dropped"]:
        print(f"  ⚠️  Dropped           : {len(result['dropped'])} container")
    print("-"*62)
    for k in sorted(result["routes"]):
        jobs = result["routes"][k]
        ids  = [containers[j]["id"] for j in jobs[:4]]
        sfx  = "..." if len(jobs) > 4 else ""
        print(f"  {vehicles[:K_use][k]['id']:6s}: {len(jobs):3d} trips | {' → '.join(ids)}{sfx}")
    print("="*62)

    # ── Xuất file ──
    or_tools_output_folder = os.path.join(base, "or_tools_output")
    os.makedirs(or_tools_output_folder, exist_ok=True)
    
    rp = os.path.join(or_tools_output_folder,"output_route_plan.csv")
    vs = os.path.join(or_tools_output_folder,"output_vehicle_summary.csv")
    gs = os.path.join(or_tools_output_folder,"output_global_summary.csv")
    xlsx_path = os.path.join(or_tools_output_folder, "pdvrp_results.xlsx")
    
    export_route_plan(result["schedule"], rp)
    if result["routes"]:
        export_vehicle_summary(result, vehicles[:K_use], vs)
    export_global_summary(result=result, K_use=K_use, N=N, path=gs)
    
    print(f"\n📄 Output (CSV):")
    print(f"  {rp}")
    print(f"  {vs}")
    print(f"  {gs}")

    try:
        export_all_to_excel(result, vehicles[:K_use], K_use, N, xlsx_path)
        print(f"\n📊 Output (Excel):")
        print(f"  {xlsx_path}")
    except ImportError:
        print("\n💡 Mẹo: Mở terminal và chạy 'pip install pandas openpyxl' để tự động xuất thêm file Excel gộp 3 sheet!")

if __name__ == "__main__":
    main()
