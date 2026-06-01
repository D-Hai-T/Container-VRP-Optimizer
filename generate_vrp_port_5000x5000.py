"""
VRP Data Generator v3 - Bài toán VRP trong cảng biển
=====================================================
Bản đồ 5000 x 5000 mét với bố cục:

  ┌──────────────────────────────────────────────────┐  y=0..600
  │              CẦU CẢNG (BERTH)                   │
  ├────────────────────────┬─────────────────────────┤
  │   KHU NHẬP – 10 BLOCK  │  KHU XUẤT – 5 BLOCK    │  y=700..3200
  │  (B_IMP_01..10)        │  (B_EXP_01..05)         │
  ├────────────────────────┴─────────────────────────┤
  │                 DEPOT XE                         │  y=3600..4400
  └──────────────────────────────────────────────────┘

Tham số:
  N = 100 container gỡ xuống (tàu → khu nhập, phân phối về các block)
  M = 100 container lên tàu  (khu xuất, từ các block → tàu)
  K = 10 xe, vận tốc 20 km/h ≈ 333.3 m/phút
  Thời gian nâng/hạ: 10–20 phút/container
  Thuật toán: Earliest Available Vehicle
  1 xe = 1 container / chuyến
"""

import csv, random, math
from datetime import datetime, timedelta

# ──────────────────────────────────────────────
# THAM SỐ
# ──────────────────────────────────────────────
random.seed(42)

N_UNLOAD    = 300
M_LOAD      = 200
K_VEHICLES  = 10

SPEED_KMH   = 20
SPEED_MPM   = round(SPEED_KMH * 1000 / 60, 4)   # ≈ 333.33 m/phút

LIFT_MIN    = 10
LIFT_MAX    = 20

MAP_W       = 5000
MAP_H       = 5000

N_IMP_BLOCKS = 10   # số block khu nhập
N_EXP_BLOCKS = 5    # số block khu xuất

START_DT    = datetime(2025, 1, 15, 7, 0)

# ──────────────────────────────────────────────
# BỐ CỤC BẢN ĐỒ 5000×5000
# ──────────────────────────────────────────────
#
#  BERTH    : x=0..5000,  y=0..600      (toàn bộ bề ngang)
#  KHU NHẬP : x=100..2400, y=700..3200  → chia 10 block (2 cột × 5 hàng)
#  KHU XUẤT : x=2600..4900, y=700..3200 → chia 5 block  (1 cột × 5 hàng)
#  DEPOT    : x=1500..3500, y=3600..4400
#
# Khoảng cách an toàn giữa khu nhập và xuất: x=2400..2600 (đường nội bộ)
# ──────────────────────────────────────────────

BERTH_ZONE = {"id": "BERTH", "label": "Cầu cảng (Berth)",
               "x": 0, "y": 0, "w": 5000, "h": 600,
               "desc": "Tàu cập bến, cẩu container lên/xuống"}

DEPOT_ZONE = {"id": "DEPOT", "label": "Depot xe",
               "x": 1500, "y": 3600, "w": 2000, "h": 800,
               "desc": "Bãi đỗ và bảo trì 10 xe đầu kéo"}

# Vùng tổng chứa các block
IMP_AREA   = {"x": 100,  "y": 700,  "w": 2300, "h": 2500}  # 10 blocks
EXP_AREA   = {"x": 2600, "y": 700,  "w": 2300, "h": 2500}  # 5 blocks

# ── Sinh block khu NHẬP: 2 cột × 5 hàng ──
IMP_COLS, IMP_ROWS = 2, 5
bw_imp = (IMP_AREA["w"] - (IMP_COLS + 1) * 60) // IMP_COLS   # width block
bh_imp = (IMP_AREA["h"] - (IMP_ROWS + 1) * 60) // IMP_ROWS   # height block

IMPORT_BLOCKS = {}
for r in range(IMP_ROWS):
    for c in range(IMP_COLS):
        idx  = r * IMP_COLS + c + 1
        bid  = f"B_IMP_{idx:02d}"
        bx   = IMP_AREA["x"] + 60 + c * (bw_imp + 60)
        by   = IMP_AREA["y"] + 60 + r * (bh_imp + 60)
        IMPORT_BLOCKS[bid] = {
            "id": bid, "label": f"Import Block {idx:02d}",
            "type": "IMPORT",
            "x": bx, "y": by, "w": bw_imp, "h": bh_imp,
            "row": r+1, "col": c+1,
            "desc": f"Lưu container nhập khẩu – hàng {r+1} cột {c+1}",
        }

# ── Sinh block khu XUẤT: 1 cột × 5 hàng ──
EXP_COLS, EXP_ROWS = 1, 5
bw_exp = (EXP_AREA["w"] - (EXP_COLS + 1) * 60) // EXP_COLS
bh_exp = (EXP_AREA["h"] - (EXP_ROWS + 1) * 60) // EXP_ROWS

EXPORT_BLOCKS = {}
for r in range(EXP_ROWS):
    idx  = r + 1
    bid  = f"B_EXP_{idx:02d}"
    bx   = EXP_AREA["x"] + 60
    by   = EXP_AREA["y"] + 60 + r * (bh_exp + 60)
    EXPORT_BLOCKS[bid] = {
        "id": bid, "label": f"Export Block {idx:02d}",
        "type": "EXPORT",
        "x": bx, "y": by, "w": bw_exp, "h": bh_exp,
        "row": r+1, "col": 1,
        "desc": f"Lưu container xuất khẩu – hàng {r+1}",
    }

ALL_BLOCKS = {**IMPORT_BLOCKS, **EXPORT_BLOCKS}

# ──────────────────────────────────────────────
# HÀM TIỆN ÍCH
# ──────────────────────────────────────────────

def zone_center(z):
    return (z["x"] + z["w"] / 2, z["y"] + z["h"] / 2)

def rand_in_zone(z, margin=40):
    x = round(random.uniform(z["x"] + margin, z["x"] + z["w"] - margin), 1)
    y = round(random.uniform(z["y"] + margin, z["y"] + z["h"] - margin), 1)
    return (x, y)

def rand_in_berth(margin=40):
    x = round(random.uniform(BERTH_ZONE["x"] + margin,
                              BERTH_ZONE["x"] + BERTH_ZONE["w"] - margin), 1)
    y = round(random.uniform(BERTH_ZONE["y"] + margin,
                              BERTH_ZONE["y"] + BERTH_ZONE["h"] - margin), 1)
    return (x, y)

def dist(p1, p2):
    return math.sqrt((p1[0]-p2[0])**2 + (p1[1]-p2[1])**2)

def travel_min(p1, p2):
    return round(dist(p1, p2) / SPEED_MPM, 2)

def fmt(minutes):
    dt = START_DT + timedelta(minutes=float(minutes))
    return dt.strftime("%H:%M:%S")

def cid(kind, idx):
    return f"{'UNL' if kind=='unload' else 'LOD'}-{idx:04d}"

# ──────────────────────────────────────────────
# 1. SINH CONTAINER
# ──────────────────────────────────────────────
# Phân phối đều container vào các block
imp_block_ids = list(IMPORT_BLOCKS.keys())
exp_block_ids = list(EXPORT_BLOCKS.keys())

containers = []

# UNLOAD: BERTH → block khu nhập (phân phối round-robin)
for i in range(1, N_UNLOAD + 1):
    block_id  = imp_block_ids[(i-1) % len(imp_block_ids)]
    blk       = IMPORT_BLOCKS[block_id]
    pickup    = rand_in_berth()
    dropoff   = rand_in_zone(blk)
    lift      = random.randint(LIFT_MIN, LIFT_MAX)
    containers.append({
        "container_id":   cid("unload", i),
        "type":           "UNLOAD",
        "size_ft":        random.choice([20, 40, 40, 40]),
        "weight_tons":    round(random.uniform(5, 30), 1),
        "priority":       random.choice(["HIGH", "HIGH", "MEDIUM", "LOW"]),
        "pickup_zone":    "BERTH",
        "pickup_x":       pickup[0],
        "pickup_y":       pickup[1],
        "dropoff_block":  block_id,
        "dropoff_zone":   "IMPORT",
        "dropoff_x":      dropoff[0],
        "dropoff_y":      dropoff[1],
        "lift_time_min":  lift,
        "ready_time_min": random.randint(0, 60),
    })

# LOAD: block khu xuất → BERTH
for i in range(1, M_LOAD + 1):
    block_id  = exp_block_ids[(i-1) % len(exp_block_ids)]
    blk       = EXPORT_BLOCKS[block_id]
    pickup    = rand_in_zone(blk)
    dropoff   = rand_in_berth()
    lift      = random.randint(LIFT_MIN, LIFT_MAX)
    containers.append({
        "container_id":   cid("load", i),
        "type":           "LOAD",
        "size_ft":        random.choice([20, 40, 40, 40]),
        "weight_tons":    round(random.uniform(5, 30), 1),
        "priority":       random.choice(["HIGH", "HIGH", "MEDIUM", "LOW"]),
        "pickup_block":   block_id,
        "pickup_zone":    "EXPORT",
        "pickup_x":       pickup[0],
        "pickup_y":       pickup[1],
        "dropoff_zone":   "BERTH",
        "dropoff_x":      dropoff[0],
        "dropoff_y":      dropoff[1],
        "lift_time_min":  lift,
        "ready_time_min": random.randint(0, 90),
    })

# Chuẩn hoá: đảm bảo tất cả container có đủ cả 2 trường block
for c in containers:
    c.setdefault("pickup_block",  "BERTH")
    c.setdefault("dropoff_block", "BERTH")

# Sắp xếp priority → ready_time
pri_ord = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
containers.sort(key=lambda c: (pri_ord[c["priority"]], c["ready_time_min"]))
for idx, c in enumerate(containers, 1):
    c["seq"] = idx

# ──────────────────────────────────────────────
# 2. SINH XE – xuất phát từ DEPOT
# ──────────────────────────────────────────────
vehicles = []
for k in range(1, K_VEHICLES + 1):
    sx = round(zone_center(DEPOT_ZONE)[0] + random.uniform(-700, 700), 1)
    sy = round(zone_center(DEPOT_ZONE)[1] + random.uniform(-200, 200), 1)
    vehicles.append({
        "vehicle_id":      f"VH-{k:02d}",
        "capacity_units":  1,
        "max_weight_tons": 40,
        "speed_kmh":       SPEED_KMH,
        "start_zone":      "DEPOT",
        "start_x":         sx,
        "start_y":         sy,
    })

# ──────────────────────────────────────────────
# 3. ROUTE PLAN – Earliest Available Vehicle
# ──────────────────────────────────────────────
vstate = {v["vehicle_id"]: {
    "time": 0.0, "pos": (v["start_x"], v["start_y"]),
    "trips": 0, "distance_m": 0.0, "handled": 0,
} for v in vehicles}

vids = [v["vehicle_id"] for v in vehicles]
route_rows = []
trip_no = 1

for cont in containers:
    vid = min(vids, key=lambda v: vstate[v]["time"])
    vs  = vstate[vid]

    pu = (cont["pickup_x"],  cont["pickup_y"])
    do = (cont["dropoff_x"], cont["dropoff_y"])

    t_to_pu       = travel_min(vs["pos"], pu)
    arrive_pu     = max(vs["time"] + t_to_pu, cont["ready_time_min"])
    depart_pu     = arrive_pu + cont["lift_time_min"]

    t_to_do       = travel_min(pu, do)
    arrive_do     = depart_pu + t_to_do
    depart_do     = arrive_do + cont["lift_time_min"]

    d_trip = dist(vs["pos"], pu) + dist(pu, do)

    route_rows.append({
        "trip_id":              f"TR-{trip_no:04d}",
        "vehicle_id":           vid,
        "vehicle_trip_no":      vs["trips"] + 1,
        "container_id":         cont["container_id"],
        "container_type":       cont["type"],
        "priority":             cont["priority"],
        "size_ft":              cont["size_ft"],
        "weight_tons":          cont["weight_tons"],
        # Pickup
        "pickup_block":         cont["pickup_block"],
        "pickup_zone":          cont["pickup_zone"],
        "pickup_x":             cont["pickup_x"],
        "pickup_y":             cont["pickup_y"],
        "ready_time_min":       cont["ready_time_min"],
        "arrive_pickup_min":    round(arrive_pu, 2),
        "arrive_pickup_time":   fmt(arrive_pu),
        "lift_at_pickup_min":   cont["lift_time_min"],
        "depart_pickup_min":    round(depart_pu, 2),
        # Dropoff
        "dropoff_block":        cont["dropoff_block"],
        "dropoff_zone":         cont["dropoff_zone"],
        "dropoff_x":            cont["dropoff_x"],
        "dropoff_y":            cont["dropoff_y"],
        "arrive_dropoff_min":   round(arrive_do, 2),
        "arrive_dropoff_time":  fmt(arrive_do),
        "lift_at_dropoff_min":  cont["lift_time_min"],
        "depart_dropoff_min":   round(depart_do, 2),
        # KPI chuyến
        "trip_distance_m":      round(d_trip, 1),
        "trip_travel_time_min": round(t_to_pu + t_to_do, 2),
        "trip_total_time_min":  round(depart_do - vs["time"], 2),
    })

    vs["time"]       = depart_do
    vs["pos"]        = do
    vs["trips"]     += 1
    vs["distance_m"] += d_trip
    vs["handled"]   += 1
    trip_no         += 1

# ──────────────────────────────────────────────
# 4. VEHICLE SUMMARY
# ──────────────────────────────────────────────
summary_rows = []
for v in vehicles:
    vid  = v["vehicle_id"]
    vs   = vstate[vid]
    tvs  = [r for r in route_rows if r["vehicle_id"] == vid]
    summary_rows.append({
        "vehicle_id":         vid,
        "start_zone":         v["start_zone"],
        "total_trips":        vs["trips"],
        "containers_handled": vs["handled"],
        "total_distance_m":   round(vs["distance_m"], 1),
        "total_distance_km":  round(vs["distance_m"] / 1000, 3),
        "finish_time_min":    round(vs["time"], 2),
        "finish_time_clock":  fmt(vs["time"]),
        "avg_trip_dist_m":    round(vs["distance_m"] / max(vs["trips"], 1), 1),
        "avg_lift_time_min":  round(
            sum(r["lift_at_pickup_min"] + r["lift_at_dropoff_min"] for r in tvs)
            / max(len(tvs), 1), 1),
    })

# ──────────────────────────────────────────────
# 5. ZONE MAP (berth + depot + tất cả block)
# ──────────────────────────────────────────────
map_rows = []

def add_zone(z, zone_type="zone"):
    map_rows.append({
        "zone_id":    z["id"],
        "zone_type":  zone_type,
        "zone_label": z["label"],
        "x_start":    z["x"],
        "y_start":    z["y"],
        "x_end":      z["x"] + z["w"],
        "y_end":      z["y"] + z["h"],
        "width_m":    z["w"],
        "height_m":   z["h"],
        "area_m2":    z["w"] * z["h"],
        "center_x":   round(z["x"] + z["w"] / 2, 1),
        "center_y":   round(z["y"] + z["h"] / 2, 1),
        "description":z["desc"],
    })

add_zone(BERTH_ZONE, "berth")
add_zone(DEPOT_ZONE, "depot")
for blk in IMPORT_BLOCKS.values():
    add_zone(blk, "import_block")
for blk in EXPORT_BLOCKS.values():
    add_zone(blk, "export_block")

# ──────────────────────────────────────────────
# 6. BLOCK SUMMARY – container / block
# ──────────────────────────────────────────────
block_summary = []
for bid, blk in ALL_BLOCKS.items():
    if blk["type"] == "IMPORT":
        assigned = [c for c in containers
                    if c.get("dropoff_block") == bid]
    else:
        assigned = [c for c in containers
                    if c.get("pickup_block") == bid]
    block_summary.append({
        "block_id":          bid,
        "block_type":        blk["type"],
        "block_label":       blk["label"],
        "row":               blk["row"],
        "col":               blk["col"],
        "containers_count":  len(assigned),
        "center_x":          round(blk["x"] + blk["w"] / 2, 1),
        "center_y":          round(blk["y"] + blk["h"] / 2, 1),
        "width_m":           blk["w"],
        "height_m":          blk["h"],
    })

# ──────────────────────────────────────────────
# 7. GLOBAL SUMMARY
# ──────────────────────────────────────────────
makespan   = round(max(vstate[v]["time"] for v in vids), 2)
total_dist = round(sum(vstate[v]["distance_m"] for v in vids), 1)
avg_lift   = round(sum(c["lift_time_min"] for c in containers) / len(containers), 1)

global_rows = [
    {"parameter": "Map size (m)",                "value": f"{MAP_W} x {MAP_H}"},
    {"parameter": "N – containers unloaded",     "value": N_UNLOAD},
    {"parameter": "M – containers loaded",       "value": M_LOAD},
    {"parameter": "K – vehicles",                "value": K_VEHICLES},
    {"parameter": "Import blocks",               "value": N_IMP_BLOCKS},
    {"parameter": "Export blocks",               "value": N_EXP_BLOCKS},
    {"parameter": "Vehicle speed (km/h)",        "value": SPEED_KMH},
    {"parameter": "Vehicle speed (m/min)",       "value": round(SPEED_MPM, 2)},
    {"parameter": "Lift time range (min)",       "value": f"{LIFT_MIN} – {LIFT_MAX}"},
    {"parameter": "Avg lift time (min)",         "value": avg_lift},
    {"parameter": "Shift start",                 "value": fmt(0)},
    {"parameter": "Makespan (min)",              "value": makespan},
    {"parameter": "Makespan (hours)",            "value": round(makespan / 60, 2)},
    {"parameter": "Shift end (estimated)",       "value": fmt(makespan)},
    {"parameter": "Total fleet distance (m)",    "value": total_dist},
    {"parameter": "Total fleet distance (km)",   "value": round(total_dist / 1000, 2)},
    {"parameter": "Total trips",                 "value": len(route_rows)},
    {"parameter": "Avg dist per trip (m)",       "value": round(total_dist / len(route_rows), 1)},
]

# ──────────────────────────────────────────────
# 8. GHI FILE CSV
# ──────────────────────────────────────────────
OUT = "/mnt/user-data/outputs"

def write_csv(path, rows, fields=None):
    if not rows: return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"  ✓  {path.split('/')[-1]:38s} {len(rows):>4d} dòng")

print("\n" + "="*60)
print("  VRP PORT GENERATOR v3  |  Map 5000×5000 m")
print("="*60)
print(f"  N={N_UNLOAD} | M={M_LOAD} | K={K_VEHICLES} xe")
print(f"  Khu nhập: {N_IMP_BLOCKS} blocks | Khu xuất: {N_EXP_BLOCKS} blocks")
print(f"  Vận tốc: {SPEED_KMH} km/h = {SPEED_MPM:.2f} m/phút\n")

write_csv(f"{OUT}/zone_map.csv",        map_rows)
write_csv(f"{OUT}/block_summary.csv",   block_summary)
write_csv(f"{OUT}/containers.csv",      containers)
write_csv(f"{OUT}/vehicles.csv",        vehicles)
write_csv(f"{OUT}/route_plan.csv",      route_rows)
write_csv(f"{OUT}/vehicle_summary.csv", summary_rows)
write_csv(f"{OUT}/global_summary.csv",  global_rows, fields=["parameter","value"])

print("\n" + "-"*60)
print("  KẾT QUẢ TỔNG HỢP")
print("-"*60)
for r in global_rows:
    print(f"  {r['parameter']:<36} {r['value']}")
print("="*60 + "\n")
