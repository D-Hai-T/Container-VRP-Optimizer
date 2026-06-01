"""
VRP Data Generator v2 - Bài toán VRP trong cảng biển
=====================================================
Bản đồ 500x500 mét với 4 khu vực:
  ┌─────────────────────────────┐
  │  CẦU CẢNG (tàu vào)        │  y=0..80,   x=0..500
  ├──────────────┬──────────────┤
  │ KHU NHẬP     │  KHU XUẤT   │  y=100..280
  │ (container   │  (container  │
  │  gỡ xuống)   │   lên tàu)  │
  ├──────────────┴──────────────┤
  │        DEPOT XE             │  y=380..500
  └─────────────────────────────┘

Tham số:
  N = 100 container gỡ xuống (tàu → khu nhập)
  M = 100 container lên tàu  (khu xuất → tàu)
  K = 10 xe, vận tốc 30 km/h = 500 m/phút
  Thời gian nâng/hạ mỗi container: 10-20 phút (ngẫu nhiên)
  Thuật toán phân công: Earliest Available Vehicle
  Ràng buộc: 1 xe chở đúng 1 container/chuyến
"""

import csv
import random
import math
from datetime import datetime, timedelta

# ──────────────────────────────────────────────
# THAM SỐ BÀI TOÁN
# ──────────────────────────────────────────────
random.seed(42)

N_UNLOAD   = 100          # container gỡ xuống
M_LOAD     = 100          # container lên tàu
K_VEHICLES = 10           # số xe

SPEED_KMH  = 30           # vận tốc xe (km/h)
SPEED_MPM  = SPEED_KMH * 1000 / 60  # = 500 m/phút

LIFT_MIN   = 10           # thời gian nâng/hạ min (phút)
LIFT_MAX   = 20           # thời gian nâng/hạ max (phút)

START_DT   = datetime(2025, 1, 15, 7, 0)  # bắt đầu ca: 07:00

# ──────────────────────────────────────────────
# BẢN ĐỒ 500x500 - ĐỊNH NGHĨA 4 KHU VỰC
# ──────────────────────────────────────────────
# Tọa độ (x, y): gốc góc trên-trái, y tăng xuống dưới

ZONES = {
    "BERTH": {           # Cầu cảng - tàu cập bến
        "label": "Cầu cảng (Berth)",
        "x": 0, "y": 0, "w": 500, "h": 80,
        "color": "#4A90D9",
        "desc": "Khu vực tàu cập bến, nâng hạ container lên/xuống tàu",
    },
    "IMPORT": {          # Khu nhập - container gỡ xuống lưu kho
        "label": "Khu nhập (Import Yard)",
        "x": 10, "y": 100, "w": 220, "h": 180,
        "color": "#27AE60",
        "desc": "Lưu container nhập khẩu vừa gỡ từ tàu xuống",
    },
    "EXPORT": {          # Khu xuất - container chuẩn bị lên tàu
        "label": "Khu xuất (Export Yard)",
        "x": 270, "y": 100, "w": 220, "h": 180,
        "color": "#E67E22",
        "desc": "Lưu container xuất khẩu chờ xếp lên tàu",
    },
    "DEPOT": {           # Depot - nơi đỗ xe
        "label": "Depot xe",
        "x": 150, "y": 380, "w": 200, "h": 110,
        "color": "#8E44AD",
        "desc": "Bãi đỗ và bảo dưỡng xe đầu kéo",
    },
}

# Điểm đại diện trung tâm mỗi khu vực
def zone_center(zone_key):
    z = ZONES[zone_key]
    return (z["x"] + z["w"] / 2, z["y"] + z["h"] / 2)

# Điểm ngẫu nhiên trong khu vực
def rand_in_zone(zone_key):
    z = ZONES[zone_key]
    x = round(random.uniform(z["x"] + 15, z["x"] + z["w"] - 15), 1)
    y = round(random.uniform(z["y"] + 15, z["y"] + z["h"] - 15), 1)
    return (x, y)

# ──────────────────────────────────────────────
# HÀM TIỆN ÍCH
# ──────────────────────────────────────────────

def dist(p1, p2):
    return math.sqrt((p1[0]-p2[0])**2 + (p1[1]-p2[1])**2)

def travel_time_min(p1, p2):
    """Thời gian di chuyển (phút)."""
    return round(dist(p1, p2) / SPEED_MPM, 2)

def fmt_time(minutes):
    dt = START_DT + timedelta(minutes=minutes)
    return dt.strftime("%H:%M:%S")

def container_id(kind, idx):
    return f"{'UNL' if kind=='unload' else 'LOD'}-{idx:04d}"

# ──────────────────────────────────────────────
# 1. SINH CONTAINER
# ──────────────────────────────────────────────
containers = []

# UNLOAD: tàu (BERTH) → khu nhập (IMPORT)
for i in range(1, N_UNLOAD + 1):
    pickup  = rand_in_zone("BERTH")
    dropoff = rand_in_zone("IMPORT")
    lift    = random.randint(LIFT_MIN, LIFT_MAX)
    containers.append({
        "container_id":    container_id("unload", i),
        "type":            "UNLOAD",
        "size_ft":         random.choice([20, 40, 40, 40]),
        "weight_tons":     round(random.uniform(5, 30), 1),
        "priority":        random.choice(["HIGH", "HIGH", "MEDIUM", "LOW"]),
        "pickup_zone":     "BERTH",
        "pickup_x":        pickup[0],
        "pickup_y":        pickup[1],
        "dropoff_zone":    "IMPORT",
        "dropoff_x":       dropoff[0],
        "dropoff_y":       dropoff[1],
        "lift_time_min":   lift,
        "ready_time_min":  random.randint(0, 40),
    })

# LOAD: khu xuất (EXPORT) → tàu (BERTH)
for i in range(1, M_LOAD + 1):
    pickup  = rand_in_zone("EXPORT")
    dropoff = rand_in_zone("BERTH")
    lift    = random.randint(LIFT_MIN, LIFT_MAX)
    containers.append({
        "container_id":    container_id("load", i),
        "type":            "LOAD",
        "size_ft":         random.choice([20, 40, 40, 40]),
        "weight_tons":     round(random.uniform(5, 30), 1),
        "priority":        random.choice(["HIGH", "HIGH", "MEDIUM", "LOW"]),
        "pickup_zone":     "EXPORT",
        "pickup_x":        pickup[0],
        "pickup_y":        pickup[1],
        "dropoff_zone":    "BERTH",
        "dropoff_x":       dropoff[0],
        "dropoff_y":       dropoff[1],
        "lift_time_min":   lift,
        "ready_time_min":  random.randint(0, 60),
    })

# Sắp xếp theo ưu tiên → ready_time
pri_ord = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
containers.sort(key=lambda c: (pri_ord[c["priority"]], c["ready_time_min"]))
for idx, c in enumerate(containers, 1):
    c["seq"] = idx

# ──────────────────────────────────────────────
# 2. SINH XE - xuất phát từ DEPOT
# ──────────────────────────────────────────────
depot_center = zone_center("DEPOT")
vehicles = []
for k in range(1, K_VEHICLES + 1):
    sx = round(depot_center[0] + random.uniform(-60, 60), 1)
    sy = round(depot_center[1] + random.uniform(-30, 30), 1)
    vehicles.append({
        "vehicle_id":       f"VH-{k:02d}",
        "capacity_units":   1,
        "max_weight_tons":  40,
        "speed_kmh":        SPEED_KMH,
        "start_zone":       "DEPOT",
        "start_x":          sx,
        "start_y":          sy,
    })

# ──────────────────────────────────────────────
# 3. LẬP LỊCH ĐIỀU XE (Earliest Available Vehicle)
# ──────────────────────────────────────────────
vehicle_state = {v["vehicle_id"]: {
    "time":        0.0,
    "pos":         (v["start_x"], v["start_y"]),
    "trips":       0,
    "distance_m":  0.0,
    "handled":     0,
} for v in vehicles}

vids = [v["vehicle_id"] for v in vehicles]
route_rows = []
trip_counter = 1

for cont in containers:
    # Chọn xe rảnh sớm nhất
    vid = min(vids, key=lambda v: vehicle_state[v]["time"])
    vs  = vehicle_state[vid]

    pickup_pos  = (cont["pickup_x"],  cont["pickup_y"])
    dropoff_pos = (cont["dropoff_x"], cont["dropoff_y"])

    # Bước 1: Di chuyển Depot/vị trí hiện tại → điểm lấy hàng
    t_move_to_pickup = travel_time_min(vs["pos"], pickup_pos)
    arrive_pickup    = max(vs["time"] + t_move_to_pickup, cont["ready_time_min"])

    # Bước 2: Nâng/hạ tại điểm lấy hàng
    depart_pickup = arrive_pickup + cont["lift_time_min"]

    # Bước 3: Di chuyển điểm lấy → điểm đích
    t_move_to_drop  = travel_time_min(pickup_pos, dropoff_pos)
    arrive_dropoff  = depart_pickup + t_move_to_drop

    # Bước 4: Nâng/hạ tại điểm đích
    depart_dropoff = arrive_dropoff + cont["lift_time_min"]

    d_trip = dist(vs["pos"], pickup_pos) + dist(pickup_pos, dropoff_pos)

    route_rows.append({
        "trip_id":             f"TR-{trip_counter:04d}",
        "vehicle_id":          vid,
        "vehicle_trip_no":     vs["trips"] + 1,
        "container_id":        cont["container_id"],
        "container_type":      cont["type"],
        "priority":            cont["priority"],
        "size_ft":             cont["size_ft"],
        "weight_tons":         cont["weight_tons"],
        # Pickup
        "pickup_zone":         cont["pickup_zone"],
        "pickup_x":            cont["pickup_x"],
        "pickup_y":            cont["pickup_y"],
        "arrive_pickup_min":   round(arrive_pickup,  2),
        "arrive_pickup_time":  fmt_time(arrive_pickup),
        "lift_at_pickup_min":  cont["lift_time_min"],
        "depart_pickup_min":   round(depart_pickup,  2),
        # Dropoff
        "dropoff_zone":        cont["dropoff_zone"],
        "dropoff_x":           cont["dropoff_x"],
        "dropoff_y":           cont["dropoff_y"],
        "arrive_dropoff_min":  round(arrive_dropoff, 2),
        "arrive_dropoff_time": fmt_time(arrive_dropoff),
        "lift_at_dropoff_min": cont["lift_time_min"],
        "depart_dropoff_min":  round(depart_dropoff, 2),
        # Tổng
        "trip_distance_m":     round(d_trip, 1),
        "trip_travel_time_min":round(t_move_to_pickup + t_move_to_drop, 2),
        "trip_total_time_min": round(depart_dropoff - vs["time"], 2),
        "ready_time_min":      cont["ready_time_min"],
    })

    # Cập nhật trạng thái xe
    vs["time"]       = depart_dropoff
    vs["pos"]        = dropoff_pos
    vs["trips"]     += 1
    vs["distance_m"] += d_trip
    vs["handled"]   += 1
    trip_counter    += 1

# ──────────────────────────────────────────────
# 4. VEHICLE SUMMARY
# ──────────────────────────────────────────────
summary_rows = []
for v in vehicles:
    vid = v["vehicle_id"]
    vs  = vehicle_state[vid]
    trips_v = [r for r in route_rows if r["vehicle_id"] == vid]
    summary_rows.append({
        "vehicle_id":         vid,
        "start_zone":         v["start_zone"],
        "total_trips":        vs["trips"],
        "containers_handled": vs["handled"],
        "total_distance_m":   round(vs["distance_m"], 1),
        "total_distance_km":  round(vs["distance_m"] / 1000, 3),
        "finish_time_min":    round(vs["time"], 2),
        "finish_time_clock":  fmt_time(vs["time"]),
        "avg_trip_dist_m":    round(vs["distance_m"] / max(vs["trips"], 1), 1),
        "avg_lift_time_min":  round(
            sum(r["lift_at_pickup_min"] + r["lift_at_dropoff_min"] for r in trips_v)
            / max(len(trips_v), 1), 1),
    })

# ──────────────────────────────────────────────
# 5. ZONE MAP - mô tả bản đồ
# ──────────────────────────────────────────────
map_rows = []
for key, z in ZONES.items():
    map_rows.append({
        "zone_id":    key,
        "zone_label": z["label"],
        "x_start":    z["x"],
        "y_start":    z["y"],
        "x_end":      z["x"] + z["w"],
        "y_end":      z["y"] + z["h"],
        "width_m":    z["w"],
        "height_m":   z["h"],
        "area_m2":    z["w"] * z["h"],
        "center_x":   z["x"] + z["w"] / 2,
        "center_y":   z["y"] + z["h"] / 2,
        "description":z["desc"],
    })

# ──────────────────────────────────────────────
# 6. GLOBAL SUMMARY
# ──────────────────────────────────────────────
all_finish   = [vehicle_state[v]["time"] for v in vids]
makespan     = round(max(all_finish), 2)
total_dist   = round(sum(vehicle_state[v]["distance_m"] for v in vids), 1)
avg_lift     = round(sum(c["lift_time_min"] for c in containers) / len(containers), 1)

global_rows = [
    {"parameter": "Map size (m)",               "value": "500 x 500"},
    {"parameter": "N - containers unloaded",    "value": N_UNLOAD},
    {"parameter": "M - containers loaded",      "value": M_LOAD},
    {"parameter": "K - vehicles",               "value": K_VEHICLES},
    {"parameter": "Vehicle speed (km/h)",       "value": SPEED_KMH},
    {"parameter": "Vehicle speed (m/min)",      "value": SPEED_MPM},
    {"parameter": "Lift time range (min)",      "value": f"{LIFT_MIN} – {LIFT_MAX}"},
    {"parameter": "Avg lift time (min)",        "value": avg_lift},
    {"parameter": "Shift start",               "value": fmt_time(0)},
    {"parameter": "Makespan (min)",            "value": makespan},
    {"parameter": "Shift end (estimated)",     "value": fmt_time(makespan)},
    {"parameter": "Total fleet distance (m)",  "value": total_dist},
    {"parameter": "Total fleet distance (km)", "value": round(total_dist/1000, 2)},
    {"parameter": "Total trips",               "value": len(route_rows)},
    {"parameter": "Avg dist per trip (m)",     "value": round(total_dist/len(route_rows), 1)},
]

# ──────────────────────────────────────────────
# 7. GHI FILE CSV
# ──────────────────────────────────────────────
OUT = "/mnt/user-data/outputs"

def write_csv(path, rows, fields=None):
    if not rows: return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"  ✓  {path.split('/')[-1]:35s} {len(rows):>4d} dòng")

print("\n" + "="*55)
print("  VRP PORT GENERATOR v2  |  Map 500×500 m")
print("="*55)
print(f"  N={N_UNLOAD}  M={M_LOAD}  K={K_VEHICLES}  v={SPEED_KMH}km/h  lift={LIFT_MIN}-{LIFT_MAX}min\n")

write_csv(f"{OUT}/zone_map.csv",        map_rows)
write_csv(f"{OUT}/containers.csv",      containers)
write_csv(f"{OUT}/vehicles.csv",        vehicles)
write_csv(f"{OUT}/route_plan.csv",      route_rows)
write_csv(f"{OUT}/vehicle_summary.csv", summary_rows)
write_csv(f"{OUT}/global_summary.csv",  global_rows, fields=["parameter","value"])

print("\n" + "-"*55)
print("  KẾT QUẢ TỔNG HỢP")
print("-"*55)
for r in global_rows:
    print(f"  {r['parameter']:<34} {r['value']}")
print("="*55 + "\n")
