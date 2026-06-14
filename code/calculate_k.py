import csv
import math
import os

# --- 1. THAM SỐ CẤU HÌNH HỆ THỐNG ---
SPEED_MPM = 333.33  # Vận tốc xe: 333.33 mét/phút (tương đương 20 km/h)
DEPOT_X = 2500.0  # Tọa độ trung tâm bãi đỗ xe (Depot)
DEPOT_Y = 4000.0  # Tọa độ trung tâm bãi đỗ xe (Depot)
START_TIME = 0.0  # Ca làm việc bắt đầu ở phút thứ 0


def calculate_distance(x1, y1, x2, y2):
    """Hàm tính khoảng cách đường chim bay (Euclidean) giữa 2 tọa độ"""
    return math.hypot(x2 - x1, y2 - y1)


def greedy_min_vehicles_estimation(csv_path):
    # --- 2. ĐỌC VÀ CHUẨN BỊ DỮ LIỆU ---
    containers = []
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                containers.append(
                    {
                        "id": row["container_id"],
                        "ready_time": float(row["ready_time_min"]),
                        "pickup_x": float(row["pickup_x"]),
                        "pickup_y": float(row["pickup_y"]),
                        "dropoff_x": float(row["dropoff_x"]),
                        "dropoff_y": float(row["dropoff_y"]),
                        "lift_time": float(row["lift_time_min"]),
                    }
                )
    except FileNotFoundError:
        print(f"Lỗi: Không tìm thấy file {csv_path}!")
        return

    # Sắp xếp các đơn hàng ưu tiên theo thời gian sẵn sàng (Từ sớm nhất đến muộn nhất)
    containers.sort(key=lambda c: c["ready_time"])

    # --- 3. KHỞI TẠO BIẾN ---
    # fleet: Danh sách các xe đang hoạt động.
    # Mỗi xe lưu trạng thái: {'id': ID xe, 'free_time': Phút xe rảnh, 'x': Tọa độ X hiện tại, 'y': Tọa độ Y hiện tại}
    fleet = []
    sla_violations = 0  # Đếm số ca bị trễ giờ

    print(f"Bắt đầu phân công {len(containers)} container...")
    print("-" * 50)

    # --- 4. THUẬT TOÁN THAM LAM (GREEDY ASSIGNMENT) ---
    for c in containers:
        best_vehicle = None
        min_idle_time = float("inf")

        # Bước 4.1: Tìm xe phù hợp nhất trong số những xe ĐANG CÓ
        for v in fleet:
            # Tính thời gian xe chạy rỗng từ vị trí hiện tại đến điểm bốc hàng (pickup)
            dist_empty = calculate_distance(
                v["x"], v["y"], c["pickup_x"], c["pickup_y"]
            )
            time_empty = dist_empty / SPEED_MPM

            # Thời điểm xe có mặt tại điểm bốc hàng
            arrive_time = max(v["free_time"], START_TIME) + time_empty

            # Logic Tham Lam: Chọn xe đến kịp giờ (arrive_time <= ready_time)
            # Ưu tiên xe có thời gian rảnh chờ (idle_time) ÍT NHẤT để tối ưu hóa nguồn lực
            if arrive_time <= c["ready_time"]:
                idle_time = c["ready_time"] - arrive_time
                if idle_time < min_idle_time:
                    min_idle_time = idle_time
                    best_vehicle = v

        # Bước 4.2: Nếu không có xe nào đang có sẵn mà đến kịp giờ -> BUỘC PHẢI THÊM XE MỚI
        if best_vehicle is None:
            new_vehicle_id = len(fleet) + 1
            best_vehicle = {
                "id": new_vehicle_id,
                "free_time": START_TIME,
                "x": DEPOT_X,  # Xe mới luôn xuất phát từ bãi Depot
                "y": DEPOT_Y,
            }
            fleet.append(best_vehicle)

            # Kiểm tra xem ngay cả xe mới chạy từ bãi ra có kịp không?
            dist_from_depot = calculate_distance(
                DEPOT_X, DEPOT_Y, c["pickup_x"], c["pickup_y"]
            )
            if START_TIME + (dist_from_depot / SPEED_MPM) > c["ready_time"]:
                sla_violations += 1

        # Bước 4.3: Giao việc & Cập nhật lại thời gian của xe
        # Tính khoảng cách và thời gian xe có mặt thực tế tại điểm Pickup
        dist_empty = calculate_distance(
            best_vehicle["x"], best_vehicle["y"], c["pickup_x"], c["pickup_y"]
        )
        arrive_pickup = max(best_vehicle["free_time"], START_TIME) + (
            dist_empty / SPEED_MPM
        )

        # Xe bắt đầu làm việc (nếu đến sớm thì chờ đến ready_time)
        start_service = max(arrive_pickup, c["ready_time"])

        # Xe di chuyển chở hàng từ Pickup đến Dropoff
        dist_laden = calculate_distance(
            c["pickup_x"], c["pickup_y"], c["dropoff_x"], c["dropoff_y"]
        )
        travel_time_laden = dist_laden / SPEED_MPM

        # Cập nhật thời gian rảnh mới: = Giờ bắt đầu + Chạy chở hàng + 2 lần cẩu hàng (bốc và hạ)
        finish_time = start_service + travel_time_laden + (2 * c["lift_time"])

        best_vehicle["free_time"] = finish_time
        best_vehicle["x"] = c["dropoff_x"]
        best_vehicle["y"] = c["dropoff_y"]

    # --- 5. TỔNG KẾT ---
    print(f" Hoàn tất tính toán!")
    print(f" SỐ LƯỢNG XE TỐI THIỂU (K) CẦN THIẾT: {len(fleet)} xe")

    if sla_violations > 0:
        print(
            f" Cảnh báo: Có {sla_violations} đơn hàng bị trễ SLA do thời gian 'ready_time_min' quá sát."
        )
        print(
            f"   (Lý do: Khoảng cách từ Depot đến điểm lấy hàng mất nhiều thời gian hơn mức cho phép)."
        )
    else:
        print(
            f" Tuyệt vời! {len(fleet)} xe là đủ để hoàn thành {len(containers)} đơn hàng đúng giờ 100%."
        )


def greedy_concurrent_k(csv_path):
    """
    Cách 5: Thuật toán Phân công Tham lam - Tính K theo độ chồng chéo (Concurrent).

    Điều kiện THỰC TẾ (cảng biển):
    - ready_time là thời điểm container SẴN SÀNG để bốc lên xe.
    - Xe được phép đến SAU ready_time → container chờ tại pickup.
    - Xe được phép đến TRƯỚC ready_time → xe chờ tại pickup.
    - Chỉ cần thêm xe mới khi TẤT CẢ xe hiện có đang CÒN BẬN
      (free_time > ready_time), tức là chưa giao xong chuyến trước.

    Tiêu chí chọn xe (trong số xe đã rảnh):
    - Ưu tiên xe có arrive_pickup gần ready_time nhất
      → giảm thời gian chờ (của xe hoặc container).
    """
    # --- ĐỌC DỮ LIỆU ---
    containers = []
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                containers.append(
                    {
                        "id": row["container_id"],
                        "ready_time": float(row["ready_time_min"]),
                        "pickup_x": float(row["pickup_x"]),
                        "pickup_y": float(row["pickup_y"]),
                        "dropoff_x": float(row["dropoff_x"]),
                        "dropoff_y": float(row["dropoff_y"]),
                        "lift_time": float(row["lift_time_min"]),
                    }
                )
    except FileNotFoundError:
        print(f"Lỗi: Không tìm thấy file {csv_path}!")
        return

    # Bước 1: Sắp xếp theo ready_time tăng dần
    containers.sort(key=lambda c: c["ready_time"])

    # Bước 2: Khởi tạo fleet rỗng
    # Mỗi xe: {'id', 'free_time': thời điểm xe rời dropoff (sẵn sàng), 'x', 'y'}
    fleet = []

    print(f"\n{'='*60}")
    print(f"  CÁCH 5 (THỰC TẾ): GREEDY CONCURRENT")
    print(f"  Điều kiện: container chờ xe, chỉ thêm xe khi tất cả đang bận")
    print(f"{'='*60}")
    print(f"  Bắt đầu phân công {len(containers)} container...")
    print(f"{'-'*60}")

    # Bước 3: Duyệt từng container theo thứ tự ready_time
    for c in containers:
        best_vehicle = None
        # Xe "rảnh" = xe đã hoàn thành chuyến trước trước (hoặc đúng lúc) ready_time
        # Tiêu chí chọn: arrive_pickup gần ready_time nhất (min |arrive - ready_time|)
        best_wait = float("inf")  # |arrive_pickup - ready_time|

        for v in fleet:
            # Điều kiện rảnh: xe hoàn thành chuyến trước TRƯỚC ready_time
            if v["free_time"] > c["ready_time"]:
                continue  # xe còn đang bận → bỏ qua

            # Tính thời gian xe đến pickup
            dist_empty = calculate_distance(
                v["x"], v["y"], c["pickup_x"], c["pickup_y"]
            )
            arrive_pickup = v["free_time"] + dist_empty / SPEED_MPM

            # Thời gian chờ: dương = xe đến trước (xe chờ), âm = container đã chờ sẵn
            wait = abs(arrive_pickup - c["ready_time"])

            if wait < best_wait:
                best_wait = wait
                best_vehicle = v

        # Bước 4: Tất cả xe còn bận → tạo xe mới
        if best_vehicle is None:
            new_id = len(fleet) + 1
            best_vehicle = {
                "id": new_id,
                "free_time": START_TIME,
                "x": DEPOT_X,
                "y": DEPOT_Y,
            }
            fleet.append(best_vehicle)

        # Bước 5: Giao việc và cập nhật trạng thái xe
        dist_empty = calculate_distance(
            best_vehicle["x"], best_vehicle["y"], c["pickup_x"], c["pickup_y"]
        )
        arrive_pickup = best_vehicle["free_time"] + dist_empty / SPEED_MPM

        # Bắt đầu bốc hàng: chờ nếu đến sớm, bắt đầu ngay nếu đến muộn/đúng giờ
        start_service = max(arrive_pickup, c["ready_time"])

        dist_laden = calculate_distance(
            c["pickup_x"], c["pickup_y"], c["dropoff_x"], c["dropoff_y"]
        )
        travel_laden = dist_laden / SPEED_MPM

        # depart_dropoff = thời điểm xe rời dropoff, sẵn sàng cho chuyến tiếp
        depart_dropoff = start_service + c["lift_time"] + travel_laden + c["lift_time"]

        best_vehicle["free_time"] = depart_dropoff
        best_vehicle["x"] = c["dropoff_x"]
        best_vehicle["y"] = c["dropoff_y"]

    # --- TỔNG KẾT ---
    k = len(fleet)
    print(f"  Hoàn tất phân công!")
    print(f"  KẾT QUẢ K (số xe tối thiểu) = {k} xe")
    print(f"{'='*55}")
    return k


def estimate_k_by_shift_duration(csv_path, max_makespan_mins):
    """
    Tính số lượng xe K tối thiểu sao cho toàn bộ 200 container được hoàn thành
    trước thời gian giới hạn ca làm việc (max_makespan_mins).
    
    Thuật toán:
    - Thử tăng dần K từ 1.
    - Với mỗi K, chạy mô phỏng phân công công việc: Mỗi container mới sẽ được
      giao cho xe có thể HOÀN THÀNH chuyến đó sớm nhất (tải trọng cân bằng tốt nhất).
    - Dừng lại khi tìm được K đầu tiên có Makespan <= max_makespan_mins.
    """
    # --- ĐỌC DỮ LIỆU ---
    containers = []
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                containers.append(
                    {
                        "id": row["container_id"],
                        "ready_time": float(row["ready_time_min"]),
                        "pickup_x": float(row["pickup_x"]),
                        "pickup_y": float(row["pickup_y"]),
                        "dropoff_x": float(row["dropoff_x"]),
                        "dropoff_y": float(row["dropoff_y"]),
                        "lift_time": float(row["lift_time_min"]),
                    }
                )
    except FileNotFoundError:
        print(f"Lỗi: Không tìm thấy file {csv_path}!")
        return None

    # Sắp xếp theo ready_time tăng dần
    containers.sort(key=lambda c: c["ready_time"])

    # Thử K chạy từ 1 xe tăng dần
    k = 1
    while True:
        # Khởi tạo k xe tại depot
        fleet = [{"x": DEPOT_X, "y": DEPOT_Y, "free_time": START_TIME} for _ in range(k)]
        
        for c in containers:
            best_vehicle = None
            best_finish = float("inf") # dương vô cực
            
            for v in fleet:
                # Thời gian xe chạy rỗng tới điểm lấy hàng
                dist_empty = calculate_distance(v["x"], v["y"], c["pickup_x"], c["pickup_y"])
                arrive_pickup = v["free_time"] + dist_empty / SPEED_MPM # t = s / v
                
                # Xe bắt đầu cẩu hàng
                start_service = max(arrive_pickup, c["ready_time"])
                
                # Chạy có tải
                dist_laden = calculate_distance(c["pickup_x"], c["pickup_y"], c["dropoff_x"], c["dropoff_y"])
                travel_laden = dist_laden / SPEED_MPM
                
                # Hoàn thành
                finish_time = start_service + c["lift_time"] + travel_laden + c["lift_time"] # +2 lift_time vì thời gian bốc + hạ như nhau (xem trong route_plan)
                
                if finish_time < best_finish:
                    best_finish = finish_time
                    best_vehicle = v
            
            # Update that specific truck's new physical location and its new available time.
            best_vehicle["free_time"] = best_finish
            best_vehicle["x"] = c["dropoff_x"]
            best_vehicle["y"] = c["dropoff_y"]
            
        # Tính makespan của phương án này
        makespan = max(v["free_time"] for v in fleet)
        
        if makespan <= max_makespan_mins:
            return k, makespan
        
        k += 1


if __name__ == "__main__":
    current_dir = os.path.dirname(os.path.abspath(__file__))
    csv_file_path = os.path.join(current_dir, "..", "containers.csv")

    print("\n>>> MÔ PHỎNG VÀ KIỂM TRA ĐIỀU KIỆN THỰC TẾ:")
    
    # 1. Thử nghiệm với ca 4 giờ (240 phút)
    k_4h, m_4h = estimate_k_by_shift_duration(csv_file_path, 240.0)
    print(f"\n  [Ca làm việc: 4 giờ (240 phút)]")
    print(f"  - Số xe tối thiểu (K) cần thiết: {k_4h} xe")
    print(f"  - Thời gian hoàn thành thực tế: {m_4h:.2f} phút (~{m_4h/60:.2f} giờ)")

    # 2. Thử nghiệm với ca 8 giờ (480 phút)
    k_8h, m_8h = estimate_k_by_shift_duration(csv_file_path, 480.0)
    print(f"\n  [Ca làm việc: 8 giờ (480 phút)]")
    print(f"  - Số xe tối thiểu (K) cần thiết: {k_8h} xe")
    print(f"  - Thời gian hoàn thành thực tế: {m_8h:.2f} phút (~{m_8h/60:.2f} giờ)")

    # 3. So sánh với ca 15.5 giờ trong global_summary.csv (927.55 phút)
    k_ref, m_ref = estimate_k_by_shift_duration(csv_file_path, 927.55)
    print(f"\n  [Ca làm việc: 15.46 giờ (927.55 phút) - Theo global_summary.csv]")
    print(f"  - Số xe tối thiểu (K) cần thiết: {k_ref} xe")
    print(f"  - Thời gian hoàn thành thực tế: {m_ref:.2f} phút (~{m_ref/60:.2f} giờ)")
    print("=" * 60)
