# -*- coding: utf-8 -*-
"""
local_search_container.py
=========================
Áp dụng Local Search (Relocate / Swap / Cross-Exchange) để tối ưu hóa tuyến đường
cho đội xe container tại cảng, đảm bảo giới hạn ca làm việc.

Dữ liệu đầu vào:
  - containers.csv  : danh sách container
  - vehicles.csv    : danh sách xe ban đầu
"""

import csv
import math
import os
import random
import copy
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# ─────────────────────────────────────────────
# 1. CẤU HÌNH HỆ THỐNG
# ─────────────────────────────────────────────
SPEED_MPM = 333.33        # mét/phút (20 km/h)
DEPOT_X   = 2500.0
DEPOT_Y   = 4000.0

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CONTAINERS_CSV = os.path.join(ROOT, "containers.csv")
VEHICLES_CSV   = os.path.join(ROOT, "vehicles.csv")


# ─────────────────────────────────────────────
# 2. CẤU TRÚC DỮ LIỆU
# ─────────────────────────────────────────────
@dataclass
class Container:
    idx: int
    cid: str
    pickup_x: float
    pickup_y: float
    dropoff_x: float
    dropoff_y: float
    lift_time: float
    ready_time: float


@dataclass
class Vehicle:
    vid: str
    start_x: float     # Tọa độ khởi hành gốc (không thay đổi)
    start_y: float     # Tọa độ khởi hành gốc (không thay đổi)
    route: List[int] = field(default_factory=list)  # Danh sách index container


# ─────────────────────────────────────────────
# 3. ĐỌC DỮ LIỆU
# ─────────────────────────────────────────────
def load_containers(path: str) -> List[Container]:
    containers = []
    with open(path, "r", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f)):
            containers.append(Container(
                idx=i,
                cid=row["container_id"],
                pickup_x=float(row["pickup_x"]),
                pickup_y=float(row["pickup_y"]),
                dropoff_x=float(row["dropoff_x"]),
                dropoff_y=float(row["dropoff_y"]),
                lift_time=float(row["lift_time_min"]),
                ready_time=float(row["ready_time_min"]),
            ))
    return containers


def load_vehicles(path: str) -> List[Vehicle]:
    vehicles = []
    with open(path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vehicles.append(Vehicle(
                vid=row["vehicle_id"],
                start_x=float(row["start_x"]),
                start_y=float(row["start_y"]),
                route=[],
            ))
    return vehicles


# ─────────────────────────────────────────────
# 4. HÀM MÔ PHỎNG TUYẾN ĐƯỜNG (SIMULATION CORE)
# ─────────────────────────────────────────────
def dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def simulate_route(containers: List[Container],
                   v: Vehicle,
                   seq: List[int]) -> Tuple[float, float, float]:
    """
    Mô phỏng hành trình xe v chạy qua danh sách container seq.
    Trả về: (makespan_phút, tổng_deadhead_mét, thời_gian_chờ_phút)
    """
    cur_x, cur_y = v.start_x, v.start_y
    cur_t = 0.0
    deadhead = 0.0
    wait_time = 0.0

    for idx in seq:
        c = containers[idx]
        # 1. Chạy rỗng tới điểm Pickup
        d_empty = dist(cur_x, cur_y, c.pickup_x, c.pickup_y)
        deadhead += d_empty
        arrive_pickup = cur_t + d_empty / SPEED_MPM

        # 2. Chờ tại điểm bốc hàng nếu đến sớm
        start_service = max(arrive_pickup, c.ready_time)
        wait_time += (start_service - arrive_pickup)

        # 3. Chạy có tải tới điểm Dropoff
        d_laden = dist(c.pickup_x, c.pickup_y, c.dropoff_x, c.dropoff_y)
        arrive_dropoff = start_service + c.lift_time + d_laden / SPEED_MPM
        
        # 4. Hoàn thành chuyến (sau cẩu hạ hàng)
        finish_time = arrive_dropoff + c.lift_time
        
        # Cập nhật trạng thái
        cur_x, cur_y = c.dropoff_x, c.dropoff_y
        cur_t = finish_time

    return cur_t, deadhead, wait_time


def route_cost(containers: List[Container], v: Vehicle, seq: List[int]) -> float:
    """Trả về tổng quãng đường chạy rỗng (mét)."""
    _, deadhead, _ = simulate_route(containers, v, seq)
    return deadhead


def route_feasible(containers: List[Container],
                   v: Vehicle,
                   seq: List[int],
                   max_makespan: float) -> bool:
    """Kiểm tra xem thời gian hoàn thành của xe có vượt quá giới hạn ca không."""
    makespan, _, _ = simulate_route(containers, v, seq)
    return makespan <= max_makespan


def total_fleet_cost(containers: List[Container],
                     vehicles: Dict[str, Vehicle]) -> float:
    return sum(route_cost(containers, v, v.route) for v in vehicles.values())


# ─────────────────────────────────────────────
# 5. KHỞI TẠO TUYẾN ĐƯỜNG GREEDY CHO K XE CỐ ĐỊNH
# ─────────────────────────────────────────────
def initialize_routes(containers: List[Container],
                      init_vehicles: List[Vehicle],
                      k_target: int) -> Dict[str, Vehicle]:
    """
    Khởi tạo tuyến đường cho đúng K xe bằng thuật toán Greedy Min-Finish-Time.
    """
    sorted_c = sorted(containers, key=lambda c: c.ready_time)
    
    # Khởi tạo danh sách xe
    fleet: List[Vehicle] = []
    for i in range(k_target):
        if i < len(init_vehicles):
            fleet.append(copy.deepcopy(init_vehicles[i]))
        else:
            fleet.append(Vehicle(vid=f"VH-X{i+1:03d}",
                                 start_x=DEPOT_X, start_y=DEPOT_Y, route=[]))

    # Gán việc tuần tự
    for c in sorted_c:
        best_v = None
        best_finish = float("inf")
        
        for v in fleet:
            # Mô phỏng thử nếu thêm container c vào xe v
            test_route = v.route + [c.idx]
            finish_time, _, _ = simulate_route(containers, v, test_route)
            
            if finish_time < best_finish:
                best_finish = finish_time
                best_v = v
                
        best_v.route.append(c.idx)

    return {v.vid: v for v in fleet}



# ─────────────────────────────────────────────
# 6. LOCAL SEARCH – 3 OPERATORS & APPLY FUNCTIONS
# ─────────────────────────────────────────────

def apply_relocate(vehicles: Dict[str, Vehicle], move: Tuple) -> None:
    a, i, b, j, ridx, _ = move
    va, vb = vehicles[a], vehicles[b]
    if a == b:
        item = va.route.pop(i)
        j_adj = j - 1 if j > i else j
        j_adj = max(0, min(j_adj, len(va.route)))
        va.route.insert(j_adj, item)
    else:
        va.route.pop(i)
        vb.route.insert(j, ridx)


def apply_swap(vehicles: Dict[str, Vehicle], move: Tuple) -> None:
    a, i, b, j, ra, rb, _ = move
    va, vb = vehicles[a], vehicles[b]
    if a == b:
        va.route[i], va.route[j] = va.route[j], va.route[i]
    else:
        va.route[i], vb.route[j] = vb.route[j], va.route[i]


def apply_cross(vehicles: Dict[str, Vehicle], move: Tuple) -> None:
    a, i, b, j, k, Ablock, Bblock, _ = move
    va, vb = vehicles[a], vehicles[b]
    va.route = va.route[:i] + Bblock + va.route[i+k:]
    vb.route = vb.route[:j] + Ablock + vb.route[j+k:]


def relocate_best_improvement(

    containers: List[Container],
    vehicles: Dict[str, Vehicle],
    max_makespan: float,
    pos_limit: int = 8,
) -> Optional[Tuple[str, int, str, int, int, float]]:
    best = None
    tids = list(vehicles.keys())
    random.shuffle(tids)

    for a in tids:
        va = vehicles[a]
        ma = len(va.route)
        if ma == 0:
            continue
        base_a = route_cost(containers, va, va.route)

        head_a = list(range(0, min(pos_limit, ma)))
        tail_a = list(range(max(0, ma - pos_limit), ma))
        for i in sorted(set(head_a + tail_a)):
            ridx = va.route[i]

            for b in tids:
                vb = vehicles[b]
                mb = len(vb.route)
                base_b = route_cost(containers, vb, vb.route)

                head_b = list(range(0, min(pos_limit, mb) + 1))
                tail_b = list(range(max(0, mb - pos_limit), mb + 1))

                for j in sorted(set(head_b + tail_b)):
                    # ---- Cùng xe ----
                    if a == b:
                        if j == i or j == i + 1:
                            continue
                        new_route = va.route.copy()
                        item = new_route.pop(i)
                        j_adj = j - 1 if j > i else j
                        j_adj = max(0, min(j_adj, len(new_route)))
                        new_route.insert(j_adj, item)
                        
                        if not route_feasible(containers, va, new_route, max_makespan):
                            continue
                        
                        delta = route_cost(containers, va, new_route) - base_a
                        if delta < -1e-9 and (best is None or delta < best[-1]):
                            best = (a, i, b, j, ridx, delta)
                        continue

                    # ---- Xe khác ----
                    new_a = va.route[:i] + va.route[i+1:]
                    new_b = vb.route[:j] + [ridx] + vb.route[j:]
                    
                    if (not route_feasible(containers, va, new_a, max_makespan) or
                            not route_feasible(containers, vb, new_b, max_makespan)):
                        continue
                        
                    delta = (route_cost(containers, va, new_a)
                             + route_cost(containers, vb, new_b)
                             - base_a - base_b)
                    if delta < -1e-9 and (best is None or delta < best[-1]):
                        best = (a, i, b, j, ridx, delta)

    return best


def swap_best_improvement(
    containers: List[Container],
    vehicles: Dict[str, Vehicle],
    max_makespan: float,
    pos_limit: int = 8,
) -> Optional[Tuple]:
    best = None
    tids = list(vehicles.keys())

    for a in tids:
        va = vehicles[a]
        ma = len(va.route)
        if ma == 0:
            continue
        base_a = route_cost(containers, va, va.route)

        head_a = list(range(0, min(pos_limit, ma)))
        tail_a = list(range(max(0, ma - pos_limit), ma))
        for i in sorted(set(head_a + tail_a)):
            ra = va.route[i]

            for b in tids:
                vb = vehicles[b]
                mb = len(vb.route)
                if mb == 0:
                    continue
                base_b = route_cost(containers, vb, vb.route)

                head_b = list(range(0, min(pos_limit, mb)))
                tail_b = list(range(max(0, mb - pos_limit), mb))
                for j in sorted(set(head_b + tail_b)):
                    if a == b and i == j:
                        continue
                    rb = vb.route[j]

                    # ---- Cùng xe ----
                    if a == b:
                        new_r = va.route.copy()
                        new_r[i], new_r[j] = new_r[j], new_r[i]
                        if not route_feasible(containers, va, new_r, max_makespan):
                            continue
                        delta = route_cost(containers, va, new_r) - base_a
                        if delta < -1e-9 and (best is None or delta < best[-1]):
                            best = (a, i, b, j, ra, rb, delta)
                        continue

                    # ---- Xe khác ----
                    new_a = va.route.copy()
                    new_b = vb.route.copy()
                    new_a[i], new_b[j] = new_b[j], new_a[i]
                    
                    if (not route_feasible(containers, va, new_a, max_makespan) or
                            not route_feasible(containers, vb, new_b, max_makespan)):
                        continue
                        
                    delta = (route_cost(containers, va, new_a)
                             + route_cost(containers, vb, new_b)
                             - base_a - base_b)
                    if delta < -1e-9 and (best is None or delta < best[-1]):
                        best = (a, i, b, j, ra, rb, delta)

    return best


def cross_exchange_best_improvement(
    containers: List[Container],
    vehicles: Dict[str, Vehicle],
    max_makespan: float,
    k: int = 2,
    pos_limit: int = 6,
) -> Optional[Tuple]:
    best = None
    tids = list(vehicles.keys())

    for a in tids:
        va = vehicles[a]
        ma = len(va.route)
        if ma < k:
            continue

        i_max = max(1, min(pos_limit, ma - k + 1))
        for i in range(i_max):
            Ablock = va.route[i:i+k]

            for b in tids:
                if a == b:
                    continue
                vb = vehicles[b]
                mb = len(vb.route)
                if mb < k:
                    continue

                j_max = max(1, min(pos_limit, mb - k + 1))
                for j in range(j_max):
                    Bblock = vb.route[j:j+k]
                    new_a = va.route[:i] + Bblock + va.route[i+k:]
                    new_b = vb.route[:j] + Ablock + vb.route[j+k:]
                    
                    if (not route_feasible(containers, va, new_a, max_makespan) or
                            not route_feasible(containers, vb, new_b, max_makespan)):
                        continue
                        
                    base = (route_cost(containers, va, va.route)
                            + route_cost(containers, vb, vb.route))
                    newc = (route_cost(containers, va, new_a)
                            + route_cost(containers, vb, new_b))
                    delta = newc - base
                    if delta < -1e-9 and (best is None or delta < best[-1]):
                        best = (a, i, b, j, k, list(Ablock), list(Bblock), delta)

    return best


# ─────────────────────────────────────────────
# 7. VÒNG LẶP LOCAL SEARCH CHÍNH
# ─────────────────────────────────────────────
def run_local_search(
    containers: List[Container],
    vehicles: Dict[str, Vehicle],
    max_makespan: float,
    max_iter: int = 300,
    pos_limit: int = 8,
    cross_k: int = 2,
) -> Dict[str, Vehicle]:
    best_cost = total_fleet_cost(containers, vehicles)
    print(f"\n{'='*60}")
    print(f"  LOCAL SEARCH BẮT ĐẦU (Giới hạn ca: {max_makespan} phút)")
    print(f"  Chi phí ban đầu (tổng deadhead): {best_cost:,.0f} m")
    print(f"{'='*60}")

    for it in range(1, max_iter + 1):
        improved = False

        # --- 1. Relocate ---
        move = relocate_best_improvement(containers, vehicles, max_makespan, pos_limit)
        if move is not None:
            apply_relocate(vehicles, move)
            best_cost += move[-1]
            improved = True
            print(f"  [{it:3d}] Relocate  Δ={move[-1]:+.0f} m  → tổng={best_cost:,.0f} m")

        # --- 2. Swap ---
        move = swap_best_improvement(containers, vehicles, max_makespan, pos_limit)
        if move is not None:
            apply_swap(vehicles, move)
            best_cost += move[-1]
            improved = True
            print(f"  [{it:3d}] Swap      Δ={move[-1]:+.0f} m  → tổng={best_cost:,.0f} m")

        # --- 3. Cross-Exchange ---
        move = cross_exchange_best_improvement(
            containers, vehicles, max_makespan, k=cross_k, pos_limit=pos_limit)
        if move is not None:
            apply_cross(vehicles, move)
            best_cost += move[-1]
            improved = True
            print(f"  [{it:3d}] Cross(k={cross_k}) Δ={move[-1]:+.0f} m  → tổng={best_cost:,.0f} m")

        if not improved:
            print(f"\n  Dừng tại vòng {it}: không cải thiện thêm.")
            break

    # Tính makespan thực tế sau LS
    actual_makespan = max(simulate_route(containers, v, v.route)[0] for v in vehicles.values())
    print(f"\n  KẾT QUẢ SAU LOCAL SEARCH:")
    print(f"  Số xe sử dụng    : {len(vehicles)}")
    print(f"  Tổng deadhead    : {best_cost:,.0f} m ({best_cost/1000:.2f} km)")
    print(f"  Makespan thực tế : {actual_makespan:.2f} phút (~{actual_makespan/60:.2f} giờ)")
    print(f"{'='*60}")

    return vehicles


# ─────────────────────────────────────────────
# 8. IN KẾT QUẢ CHI TIẾT
# ─────────────────────────────────────────────
def print_solution(containers: List[Container],
                   vehicles: Dict[str, Vehicle]) -> None:
    print(f"\n{'─'*60}")
    print(f"  LỊCH TRÌNH CHI TIẾT SAU LOCAL SEARCH")
    print(f"{'─'*60}")
    total_containers = 0
    for vid, v in sorted(vehicles.items()):
        n = len(v.route)
        if n == 0:
            continue
        mk, cost, wait = simulate_route(containers, v, v.route)
        ids = [containers[i].cid for i in v.route]
        print(f"  {vid}: {n:2d} conts | deadhead={cost:6,.0f} m | makespan={mk:6.1f} min | wait={wait:5.1f} min")
        print(f"       {' → '.join(ids)}")
        total_containers += n
    print(f"{'─'*60}")
    print(f"  Tổng cộng: {total_containers} containers / {len(vehicles)} xe")



# ─────────────────────────────────────────────
# 9. XUẤT KẾT QUẢ RA FILE CSV
# ─────────────────────────────────────────────
def export_results(containers: List[Container],
                   vehicles: Dict[str, Vehicle],
                   max_makespan: float,
                   k_val: int) -> None:
    """
    Xuất kết quả chi tiết của ca làm việc (Summary và Route Plan) ra các file CSV.
    """
    summary_path = os.path.join(ROOT, f"optimized_summary_K{k_val}.csv")
    route_plan_path = os.path.join(ROOT, f"optimized_route_plan_K{k_val}.csv")

    # 1. Tính toán các KPI tổng quan
    total_deadhead = sum(route_cost(containers, v, v.route) for v in vehicles.values())
    actual_makespan = max(simulate_route(containers, v, v.route)[0] for v in vehicles.values())
    total_wait = sum(simulate_route(containers, v, v.route)[2] for v in vehicles.values())
    total_trips = sum(len(v.route) for v in vehicles.values())

    # Xuất file summary
    with open(summary_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["parameter", "value"])
        writer.writerow(["K - vehicles", k_val])
        writer.writerow(["Target makespan limit (min)", max_makespan])
        writer.writerow(["Actual makespan (min)", f"{actual_makespan:.2f}"])
        writer.writerow(["Actual makespan (hours)", f"{actual_makespan / 60:.2f}"])
        writer.writerow(["Total fleet deadhead distance (m)", f"{total_deadhead:.1f}"])
        writer.writerow(["Total fleet deadhead distance (km)", f"{total_deadhead / 1000:.2f}"])
        writer.writerow(["Total fleet wait time (min)", f"{total_wait:.2f}"])
        writer.writerow(["Total trips served", total_trips])
    
    print(f"  [Đã xuất tóm tắt tại: {os.path.basename(summary_path)}]")

    # 2. Tính toán chi tiết từng chuyến xe
    with open(route_plan_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "vehicle_id",
            "vehicle_trip_no",
            "container_id",
            "pickup_x",
            "pickup_y",
            "ready_time_min",
            "arrive_pickup_min",
            "depart_pickup_min",
            "dropoff_x",
            "dropoff_y",
            "arrive_dropoff_min",
            "depart_dropoff_min",
            "trip_distance_m",
            "empty_distance_m",
            "waiting_time_min"
        ])

        for vid, v in sorted(vehicles.items()):
            cur_x, cur_y = v.start_x, v.start_y
            cur_t = 0.0
            for trip_no, idx in enumerate(v.route, 1):
                c = containers[idx]
                
                # Tính khoảng cách và thời gian di chuyển
                d_empty = dist(cur_x, cur_y, c.pickup_x, c.pickup_y)
                arrive_pickup = cur_t + d_empty / SPEED_MPM
                
                # Bắt đầu dịch vụ và thời gian chờ
                start_service = max(arrive_pickup, c.ready_time)
                wait_time = start_service - arrive_pickup
                
                depart_pickup = start_service + c.lift_time
                
                d_laden = dist(c.pickup_x, c.pickup_y, c.dropoff_x, c.dropoff_y)
                arrive_dropoff = depart_pickup + d_laden / SPEED_MPM
                finish_time = arrive_dropoff + c.lift_time
                
                writer.writerow([
                    v.vid,
                    trip_no,
                    c.cid,
                    c.pickup_x,
                    c.pickup_y,
                    c.ready_time,
                    f"{arrive_pickup:.2f}",
                    f"{depart_pickup:.2f}",
                    c.dropoff_x,
                    c.dropoff_y,
                    f"{arrive_dropoff:.2f}",
                    f"{finish_time:.2f}",
                    f"{d_laden:.1f}",
                    f"{d_empty:.1f}",
                    f"{wait_time:.2f}"
                ])
                
                # Cập nhật trạng thái cho chuyến kế tiếp
                cur_x, cur_y = c.dropoff_x, c.dropoff_y
                cur_t = finish_time

    print(f"  [Đã xuất lịch trình tại: {os.path.basename(route_plan_path)}]")



# ─────────────────────────────────────────────
# 10. THỰC THI THỬ NGHIỆM
# ─────────────────────────────────────────────
if __name__ == "__main__":
    containers  = load_containers(CONTAINERS_CSV)
    init_veh    = load_vehicles(VEHICLES_CSV)

    # 1. Thử nghiệm ca làm việc 4 giờ (240 phút) -> K = 43 xe
    print("\n>>> THỬ NGHIỆM CA 4 GIỜ (K = 43 xe, Giới hạn: 240 phút) <<<")
    vehicles_4h = initialize_routes(containers, init_veh, k_target=43)
    run_local_search(containers, vehicles_4h, max_makespan=240.0)
    export_results(containers, vehicles_4h, max_makespan=240.0, k_val=43)

    # 2. Thử nghiệm ca làm việc 8 giờ (480 phút) -> K = 20 xe
    print("\n>>> THỬ NGHIỆM CA 8 GIỜ (K = 20 xe, Giới hạn: 480 phút) <<<")
    vehicles_8h = initialize_routes(containers, init_veh, k_target=20)
    run_local_search(containers, vehicles_8h, max_makespan=480.0)
    export_results(containers, vehicles_8h, max_makespan=480.0, k_val=20)

    # 3. Thử nghiệm ca làm việc 15.5 giờ (927.55 phút) -> K = 10 xe (Dữ liệu gốc của repo)
    print("\n>>> THỬ NGHIỆM CA 15.5 GIỜ (K = 10 xe, Giới hạn: 927.55 phút) <<<")
    vehicles_15h = initialize_routes(containers, init_veh, k_target=10)
    run_local_search(containers, vehicles_15h, max_makespan=927.55)
    print_solution(containers, vehicles_15h)
    export_results(containers, vehicles_15h, max_makespan=927.55, k_val=10)


